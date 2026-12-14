"""Bounded search over defensible claims, not a generator of scientific facts."""
import math, re, sys
from pathlib import Path
from common import load, write_json
from editorial import validate_plan, collect_links

def choose(pool, profile, n, budget):
    cards = {c["claim_id"]: c for c in pool}
    if len(cards)!=len(pool) or not n or not all(cards):
        raise ValueError("duplicate/empty claim IDs or zero slides")
    for k in ("audience","knowledge","familiarity","purpose","understanding","action","explain","omit"):
        if k not in profile: raise ValueError("missing audience field "+k)
    closure={}
    def visit(k, trail=()):
        if k in trail or k not in cards: raise ValueError("cycle or missing prerequisite "+str(k))
        if k not in closure:
            closure[k]=frozenset({k}).union(*(visit(j,trail+(k,)) for j in cards[k]["prerequisites"]))
        return closure[k]
    for k,c in cards.items():
        visit(k)
        if not c["evidence_ids"] or not c["limitations"] or c["minimum_seconds"]<1:
            raise ValueError("missing source, boundary or minimum for "+k)
    required=frozenset().union(*(closure[k] for k,c in cards.items()
                                if c["mandatory"] or c.get("core") or c.get("critical")))
    def cost(s): return sum(cards[k]["cost"] for k in s)
    if len(required)>n or cost(required)>budget:
        raise ValueError(f"required closure {sorted(required)} needs {len(required)} pages and {cost(required)}s; available {n}/{budget}s")
    def terms(k,seen):
        c=cards[k]
        tags=set(c.get("concepts",[]))
        need=tags.intersection(profile["explain"]+profile["understanding"])
        known=tags.intersection(profile["knowledge"]+profile["omit"])
        relevance=c["audience_relevance"].get(profile["audience"],1)
        if c.get("background"):
            relevance+=int(bool(need))-int(bool(known))
        purpose=c.get("fit",{}).get(profile["purpose"],c["importance"])
        purpose+=int(profile["action"] in c.get("actions",[]))
        novelty=2 if not seen.intersection(c["evidence_ids"]) else int(bool(set(c["evidence_ids"])-seen))
        burden=max(0,c.get("difficulty",1)-profile["familiarity"])
        return [min(3,max(0,relevance)),c["support"],min(3,purpose),novelty,
                min(3,c["cost"]//45),burden]
    def order(s):
        result=[]
        while len(result)<len(s):
            result.append(next(k for k in sorted(cards,key=lambda x:cards[x].get("order",list(cards).index(x))) if k in s and k not in result and closure[k]-{k}<=set(result)))
        return result
    def rank(s):
        score=0; seen=set()
        for k in order(s):
            r,e,d,x,t,q=terms(k,seen)
            score+=3*r+2*e+2*d+x-t-q
            seen.update(cards[k]["evidence_ids"])
        return score,-cost(s),tuple(sorted(s))
    # Expand closed sets only. Keep alternatives separately for each filled page count.
    beam={len(required):{required}}
    for size in range(len(required),n):
        for s in sorted(beam.pop(size,set()),key=rank,reverse=True)[:32]:
            for k in cards:
                if k in s: continue
                u=s|closure[k]
                if len(u)<=n and cost(u)<=budget: beam.setdefault(len(u),set()).add(u)
    if not beam.get(n): raise ValueError("no feasible evidenced path in beam; review length, available claims or bounds")
    best=max(beam[n],key=rank)
    chosen=order(best)
    seen=set(); reasons={}
    for k in chosen+sorted(set(cards)-best):
        c=cards[k]
        values=terms(k,seen)
        if k in best:
            why="mandatory/core or prerequisite" if k in required else "chosen in highest scoring feasible path"
            dest="main";seen.update(c["evidence_ids"])
        else:
            dest="backup" if c["importance"]>=2 or c.get("detail") else "omitted"
            why="time limit" if cost(best|closure[k])>budget else "page cap / lower path value"
            why+="; useful for questions" if dest=="backup" else "; lower priority"
        c["destination"]=dest
        reasons[k]=f"{why}; audience={profile['audience']}; R/E/D/N/T/Q={values}; prerequisites={c['prerequisites']}; {c['cost']}s"
    return chosen,reasons

from speech import estimate
def compile_talk(data,ledger_doc,qa):
    from copy import deepcopy
    data=deepcopy(data)
    prof=data["audience"]; limits=data["constraints"]
    limits.update(audience=prof["audience"],goal=prof["purpose"])
    pool=data["candidate_claims"]; rates=data.get("rates",{})
    budget=limits["total_seconds"]; n=limits["slide_count"]
    ledger={e["evidence_id"]:e for e in ledger_doc["evidence"]}
    if not isinstance(budget,int) or budget<=0 or not isinstance(n,int) or n<=0:raise ValueError("use whole positive seconds and page count")
    if len(pool)>64 or n>64:raise ValueError("preselect up to 64 claims or use fixed plan")
    if len({c["claim_id"] for c in pool})!=len(pool):raise ValueError("duplicate claims")
    changes=[]; attempts=[]
    for c in pool:
        if not set(c["evidence_ids"])<=ledger.keys() or not c["spoken_script"].strip():
            raise ValueError("invalid evidence/script "+c["claim_id"])
        for f in ("support","importance","difficulty"):
            if c.get(f,1) not in range(4): raise ValueError(f+" must be 0..3")
        c["cost"]=max(c["minimum_seconds"],estimate(c,rates))
    # Only agent-labelled, dispensable speech is removable. Core script remains intact.
    for cut in (None,"repeat","background_extra","experiment_extra","duplicate_page"):
        if cut:
            for c in pool:
                if cut=="duplicate_page":
                    ref=c.get("merge_into")
                    if not ref or c["mandatory"] or c.get("core") or c.get("critical"): continue
                    other=next((x for x in pool if x["claim_id"]==ref),None)
                    if not other or not other["mandatory"] or not set(c["evidence_ids"])<=set(other["evidence_ids"]): continue
                    if any(c["claim_id"] in x["prerequisites"] for x in pool): continue
                    c["merged"]=True
                    changes.append([c["claim_id"],cut,ref])
                elif c.get(cut):
                    changes.append([c["claim_id"],cut,c[cut]])
                    if cut=="experiment_extra":c["backup_text"]=c[cut]
                    c[cut]=""
        active=[c for c in pool if not c.get("merged")]
        for c in active:
            c["speech"]=" ".join(filter(None,[c["spoken_script"],c.get("repeat"),c.get("background_extra"),c.get("experiment_extra")]))
            c["estimated_seconds"]=estimate(dict(c,spoken_script=c["speech"]),rates)
            c["cost"]=max(c["minimum_seconds"],c["estimated_seconds"])
        try:
            ids,reasons=choose(active,prof,n,budget)
            break
        except ValueError as ex:
            attempts.append(str(ex))
    else: raise ValueError(str(attempts[-1])+"; adjustments="+str(changes))
    cards={c["claim_id"]:c for c in pool}
    for k,c in cards.items():
        if c.get("merged"):
            c["destination"]="omitted"; reasons[k]="merged duplicate into "+c["merge_into"]
    slack=budget-sum(cards[k]["cost"] for k in ids)
    slides=[]
    for i,k in enumerate(ids):
        c=cards[k]; seconds=c["cost"]+slack//n+int(i<slack%n)
        title=c.get("title",c["claim"])
        body=c.get("visible_content") or [ledger[e]["proposition"] for e in c["evidence_ids"]]
        page=dict(c,slide_id=k,slide=i+1,claim_ids=[k],action_title=title,title=title,visible_content=body,
                  bullets=body,layout=c.get("layout"),spoken_script=c["speech"],speaker_notes=c["speech"],
                  uncertainty=c["limitations"],planned_seconds=seconds,allocated_seconds=seconds,
                  evidence_strength=c.get("evidence_strength","supported"),audience_reason=c.get("why",reasons[k]))
        slides.append(page)
    used={e for s in slides for e in s["evidence_ids"]}|collect_links(qa["questions"],ledger)|collect_links(qa["backup_slides"],ledger)
    decisions=[]
    for k,c in cards.items():
        for mode,group in [("included",used),("excluded",set(ledger)-used)]:
            part=sorted(group.intersection(c["evidence_ids"]))
            if part: decisions.append(dict(candidate="Claim "+k+" "+c["claim"],decision=mode,evidence_ids=part,
                                           rationale=reasons[k],disposition="route "+c["destination"]+"; evidence "+mode))
    unused=set(ledger)-used
    decisions.append(dict(candidate="Remaining source material",decision="excluded",evidence_ids=sorted(unused),
                          rationale="Outside this talk and its Q&A" if unused else "All source IDs used; no additional evidence excluded",
                          disposition="not used in this version" if unused else "none excluded"))
    data.update(slides=slides,selected_claims=ids,selection_reasons=reasons,qa=qa,decisions=decisions,
                purpose=prof["purpose"],backup_claims=[k for k,c in cards.items() if c["destination"]=="backup"],
                omitted_claims=[k for k,c in cards.items() if c["destination"]=="omitted"],
                validation=dict(estimated_total=sum(s["estimated_seconds"] for s in slides),allocated_total=budget,
                    includes_qa=limits.get("includes_qa",False),overruns=[],adjustments=changes,retries=attempts))
    errors,warnings,_=validate_plan(data,ledger_doc,qa)
    if errors: raise ValueError(errors)
    for slide in slides:
        if slide["estimated_seconds"]*2<slide["allocated_seconds"]:
            warnings.append(f"Rehearse underfilled {slide['slide_id']}: include explanation and measured pauses")
    data["validation"]["warnings"]=warnings
    return data

if __name__=="__main__":
    spec,ledger,qa,out=map(Path,sys.argv[1:])
    try: write_json(out,compile_talk(load(spec),load(ledger),load(qa)))
    except Exception as ex:
        write_json(out.with_suffix(".conflict.json"),dict(status="conflict",reason=str(ex)))
        raise
