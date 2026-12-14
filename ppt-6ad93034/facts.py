"""Source-first fact register. All inference beyond literal tests stays with the reviewer."""
import argparse
import json
import re
from pathlib import Path
import evidence as ev
from pptx import Presentation

TOPICS = {
    "background":r"background|prior work|背景|现状",
    "question":r"question|whether|问题|能否|[?？]",
    "objective":r"objective|aim|purpose|目的|目标",
    "method":r"method|propos|procedure|方法|提出|采用",
    "population":r"dataset|sample|specimen|subjects?|样本|数据集|对象",
    "group":r"control|treated|cohort|分组|对照|实验组",
    "condition":r"under|during|after|before|条件|温度|时间",
    "result":r"result|achiev|score|improv|结果|达到|提升|[\d.]\s*(?:mg|kg|%|mL|BLEU)",
    "comparison":r"compared|versus|higher|lower|than|比较|高于|低于",
    "statistics":r"confidence|significan|p\s*[<=>]|±|置信|显著",
    "figure":r"(?:fig(?:ure)?\.?|table|图|表)\s*\d",
    "conclusion":r"conclu|we show|demonstrate|结论|表明",
    "limit":r"limit|uncertain|not measured|only one|局限|尚未|仅一次|限制",
    "future":r"future|further work|未来|后续",
}
def load(p):
    return json.loads(Path(p).read_text("utf-8-sig"))

def seed(index, case, path):
    """Candidates are prompts for extraction, never a claim that sampling is exhaustive."""
    sources=load(index)["sources"]
    pools={k:[] for k in TOPICS}
    gaps=[]
    for sid,src in sources.items():
        if src.get("error"): gaps.append([sid,src["error"]])
        for row in src["records"]:
            loc={k:row[k] for k in ("page","row","line") if k in row}
            if row.get("state") in ("image_only","ocr","fallback"): gaps.append([sid,loc,row["state"]])
            for sent in ev.SENTENCE.split(ev.norm(row["text"])):
                if len(sent)<6: continue
                for name,pattern in TOPICS.items():
                    if re.search(pattern,sent,re.I):
                        pools[name].append(dict(source=sid,**loc,quote=sent.strip()))
    task=load(case)
    report=dict(index_sha256=ev.sha(index),case_sha256=ev.sha(case),case_id=task["case_id"],
                scope="",facts=[],requirements=[],required_roles=[],gaps=gaps,
                candidates={k:v[:5] for k,v in pools.items()},counts={k:len(v) for k,v in pools.items()})
    ev.write(path,report)

def contains(text,word):
    return ev.literal(text.casefold(),str(word).casefold())

def statements(page,slide):
    if slide is None:
        body=page.get("body",[])
        lines=[page.get("title",""),*(body if isinstance(body,list) else [body]),page.get("notes","")]
        visuals=page.get("visuals",[]) or ([page['visual']] if page.get('visual') else [])
        tables=[v["rows"] for v in visuals if v["type"]=="table"]
        charts=[{s["name"]:dict(zip(v["categories"],s["values"])) for s in v["series"]}
                for v in visuals if v["type"] in ("line","bar")]
    else:
        inv=ev.inventory(slide)
        lines=inv["narrative"]
        if slide.has_notes_slide:
            tf=slide.notes_slide.notes_text_frame
            if tf: lines.append(tf.text.split("\nSources:")[0])
        tables=inv["table"]
        charts=[c.get("values",{}) for c in inv["chart"]]
    parts=[ev.norm(c) for line in lines for c in re.split(r"[;；。\n]|(?<=\.)\s+",str(line)) if c]
    cells=[]
    for table in tables:
        for row in table[1:]:
            for head,value in zip(table[0][1:],row[1:]):
                cells.append((str(row[0]),str(head),str(value)))
    for chart in charts:
        for head,pts in chart.items():
            for group,value in pts.items():cells.append((str(group),head,str(value)))
    return parts,cells

def quantities(text,f):
    for key in ("condition","group","metric"):
        if f.get(key):text=text.replace(f[key],"")
    return ev.numbers(text)

def assess(f,parts,cells):
    g,m,v,u=[str(f.get(k,"")) for k in ("group","metric","value","unit")]
    text=" ".join(parts+[" ".join(x) for x in cells])
    detail=[f.get("condition"),f.get("comparator"),*f.get("qualifiers",[])]
    lost=[k for k in detail if k and not contains(text,k)]
    if not v:
        exact=ev.span_present(ev.statement(f["quote"]),ev.norm(text))
        return ("supported" if exact and not lost else "review"),lost
    structured=[(h,x) for cat,h,x in cells if ev.norm(cat).casefold()==g.casefold() and (not m or contains(h,m))]
    if structured:
        valid=[x for h,x in structured if ev.header_unit(h,x,u) and
               [ev.decimal(y) for y in ev.numbers(x)]==[ev.decimal(v)]]
        if not valid:return "mismatch" if len(structured)==1 else "review",lost
        if len(valid)!=len(structured):return "review",lost
    else:
        rows=[p for p in parts if (not g or contains(p,g)) and (not m or contains(p,m))]
        pat=r"(?<![\d.+−-])"+re.escape(v)+r"(?!\d|\.\d)\s*"+re.escape(u)+r"(?![A-Za-z/])"
        def pair(p):
            if re.search(pat,p):return True
            return ev.span_present(f["quote"],p) and ev.literal(p,u) and v in ev.numbers(p)
        if not any(pair(p) for p in rows):
            conflict=any(len(ev.numbers(p))==1 and ev.literal(p,u) and v not in ev.numbers(p) for p in rows)
            return "mismatch" if conflict and g and m else "review",lost
        if any(len(quantities(p,f))>1 and not ev.span_present(f["quote"],p) for p in rows):return "review",lost
    return ("review" if lost or not g or not m else "supported"),lost

def verify(index,case,register,plan,deck=None,template=None):
    import delivery
    reg=load(register); spec=load(plan); pages=spec["slides"]; task=load(case)
    sources=load(index)["sources"]
    issues=[]; matrix={}; checks=[]
    def flag(level,msg,page=None):
        issues.append(dict(level=level,message=msg,page=page))
    def block(msg):flag("blocking",msg)
    def warn(msg,n=None):flag("warning",msg,n)
    if reg["index_sha256"]!=ev.sha(index) or reg["case_sha256"]!=ev.sha(case):block("stale source register")
    if not reg.get("requirements"):warn("no explicit mandatory IDs: confirm scope")
    if not reg.get("scope") or not reg["facts"]:block("review the task and material before planning")
    for key,src in sources.items():
        if not src.get("sha256") or not Path(src["path"]).is_file() or ev.sha(src["path"])!=src["sha256"]:block("changed input "+key)
    if reg.get("gaps"):warn("inspect unreadable or OCR sources")
    errors=[]
    delivery.expected_pages(task,len(pages),errors)
    delivery.planned_timing(plan,task,len(pages),{},errors)
    for msg in errors:block(msg)
    if spec.get("required_slides",len(pages))!=len(pages):block("wrong plan length")
    if any(not isinstance(p.get("seconds"),(int,float)) or p["seconds"]<=0 for p in pages):warn("check speaking time")
    elif spec.get("duration_seconds") and sum(p["seconds"] for p in pages)>spec["duration_seconds"]:block("over plan time")
    for role in set(reg.get("required_roles",[])+task.get("required_roles",[])):
        if not any(role==p.get("role") or role in p.get("roles",[]) for p in pages):block("missing role "+role)
    facts={}; seen={}; comps={}
    for f in reg["facts"]:
        fid=f["id"]; imp=f["importance"];q=ev.norm(f["quote"])
        if not fid or fid in facts or imp not in ("required","optional","conditionally_omitted"):block("invalid or repeated id "+fid)
        facts[fid]=f;matrix[fid]=[]
        if not f.get("category") or not q or not f.get("reason"):block(fid+" needs category, quotation and scope rationale")
        if imp=="conditionally_omitted" and not f.get("allowed_omission"):block(fid+" omission reason required")
        if f.get("comparison"):comps.setdefault(f["comparison"],[]).append(fid)
        s=sources[f["source"]];key={"pdf":"page","text":"line","csv":"row"}[s["kind"]]
        pos=ev.target_number(f[key])
        if pos>len(s["records"]) or not ev.span_present(q,s["records"][pos-1]["text"]):block(fid+" invalid quotation")
        for term in [f.get(k) for k in ("group","metric","condition","comparator")]+f.get("qualifiers",[]):
            if term and not contains(q,term):block(fid+" unsupported anchor "+str(term))
        val=str(f.get("value",""))
        if val:
            if f.get("group") and f.get("metric") and len(quantities(q,f))==1:
                clauses=[c for c in ev.CLAUSE.split(q) if contains(c,f["group"]) and val in ev.numbers(c)]
                if not clauses:warn(fid+" group and value not together in source clause")
            if val not in ev.numbers(q) or not f.get("unit") or not ev.literal(q,f["unit"]):block(fid+" value/unit not sourced")
            if not f.get("group") or not f.get("metric") or len(quantities(q,f))!=1:warn(fid+" inspect group/metric or multiple quantities")
        sig=tuple(f.get(k) for k in ("source","group","metric","condition","unit")) if val and f.get("group") else (f["source"],q)
        if sig in seen:
            if seen[sig]==val:warn(fid+" duplicate evidence")
            else:warn(fid+" conflicting readings; verify context")
        seen[sig]=val
    required=set(reg.get("requirements",[]))|{k for k,f in facts.items() if f["importance"]=="required"}
    for fid in required:
        if fid not in facts or facts[fid]["importance"]!="required":block("required item downgraded "+fid)
    actual=Presentation(str(deck)) if deck else None
    if actual and len(actual.slides)!=len(pages):block("deck length changed")
    if template:
        import slides
        tpl=Presentation(str(template))
    for n,page in enumerate(pages,1):
        ids=page.get("required_fact_ids",[])
        if not ids:warn("no facts assigned",n)
        if not page.get("citations"):warn("no locatable evidence on page",n)
        for c in page.get("citations",[]):
            src=sources.get(c.get("source"))
            if not src: block("unknown citation source");continue
            loc={"pdf":"page","text":"line","csv":"row"}.get(src["kind"])
            pos=c.get(loc)
            if not loc or type(pos)!=int or not 1<=pos<=len(src["records"]):block("invalid citation position");continue
            rec=src["records"][pos-1]
            if rec.get("state")=="image_only":warn("review scanned image",n)
            elif not c.get("quote") or not ev.span_present(c["quote"],rec["text"]):block("invalid page quotation")
        if template:
            ix,layout=slides.choose_layout(tpl,page)
            need=bool(page.get("body"))+len(slides._visual_list(page))
            if need>sum(slides.is_content(x) and bool(slides.usable(x)) for x in layout.placeholders):
                warn("content slots require subdivision; check rendered page",n)
        if actual and n>len(actual.slides):continue
        parts,cells=statements(page,actual.slides[n-1] if actual else None)
        shown=" ".join(parts)
        if not page.get("notes"):warn("check notes in actual deck",n)
        quotes=" ".join(facts[i]["quote"] for i in ids if i in facts)
        for regex in (r"显著(?:高|低|差异|提高|降低)|statistically significant|significantly (?:higher|lower|greater)",r"导致|证明了|causes?\b|proves?\b|causal effect"):
            if re.search(regex,shown,re.I) and not re.search(regex,quotes,re.I):warn("unsupported inference or statistical claim",n)
        for fid in dict.fromkeys(ids):
            if fid not in facts:block("unknown fact "+fid);continue
            f=facts[fid];matrix[fid].append(n)
            loc=next(k for k in ("page","line","row") if k in f)
            if not any(c.get("source")==f["source"] and c.get(loc)==f[loc] and
                (ev.span_present(f["quote"],c.get("quote","")) or (c.get("quote") and ev.span_present(c["quote"],f["quote"]))) for c in page.get("citations",[])):
                warn(fid+" missing matching page evidence",n)
            status,lost=assess(f,parts,cells)
            checks.append(dict(id=fid,page=n,state=status,missing_context=lost))
            if status=="mismatch":flag("blocking",fid+" contradicts group/value/unit",n)
            elif status=="review":warn(fid+" check paraphrase, group, condition or qualifier "+str(lost),n)
        for name,group in comps.items():
            members=[facts[i] for i in group if i in ids and facts[i].get("value") and facts[i].get("group")]
            for left in members:
                for right in members:
                    if left==right or left.get("unit")!=right.get("unit") or left.get("metric")!=right.get("metric"):continue
                    a,b=ev.decimal(left["value"]),ev.decimal(right["value"])
                    if a is None or b is None:continue
                    for clause in parts:
                        if not (contains(clause,left["group"]) and contains(clause,right["group"])):continue
                        first,last=clause.casefold().find(left["group"].casefold()),clause.casefold().find(right["group"].casefold())
                        if first>=last:continue
                        middle=clause[first:last].lower()
                        if ((a<=b and re.search("higher than|greater than|高于|超过",middle)) or
                            (a>=b and re.search("lower than|less than|低于|小于",middle))):
                            warn(name+" review comparison direction",n)
    for fid,owners in matrix.items():
        if fid in required and not owners:block("unassigned "+fid)
        if len(owners)>1:flag("informational","repeated "+fid)
    for name,group in comps.items():
        if len(group)<2 or not set.intersection(*(set(matrix[i]) for i in group)):warn("verify comparison across pages: "+name)
    return dict(matrix=matrix,checks=checks,issues=issues,ok=not any(x["level"]=="blocking" for x in issues),
                hashes={k:ev.sha(p) for k,p in dict(index=index,case=case,register=register,plan=plan,deck=deck,template=template).items() if p})

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest="cmd",required=True)
    for cmd,keys in [("seed","index case path"),("gate","index case register plan output")]:
        sp=sub.add_parser(cmd)
        for key in keys.split():sp.add_argument(key)
    sp.add_argument("--deck");sp.add_argument("--template")
    a=vars(ap.parse_args())
    if a.pop("cmd")=="seed":seed(**a)
    else:
        output=a.pop("output");result=verify(**a);ev.write(output,result)
        print(json.dumps(result["issues"][:15],ensure_ascii=False))
        raise SystemExit(0 if result["ok"] else 2)
