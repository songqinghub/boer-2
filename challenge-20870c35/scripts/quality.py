"""Evidence and delivery checks. Semantic interpretation still needs a reader."""
import re, csv, unicodedata
from pathlib import Path
from common import sha256,load
from speech import estimate

def issue(stage,rule,expected,actual,slide=None,evidence=None,severity="error",repairable=True):
    return dict(issue_id=f"{stage}.{rule}.{slide}.{evidence}",stage=stage,rule_id=rule,severity=severity,
                slide_id=slide,evidence_id=evidence,expected=expected,actual=actual,
                message=f"{rule}: expected {expected}, observed {actual}",repairable=repairable)

def norm(s):
    return re.sub(r"\s+"," ",unicodedata.normalize("NFKC",str(s)).replace("\u00ad","")).strip()

def matches(value,text):
    return bool(re.search(r"(?<![\w.])"+re.escape(norm(value))+r"(?![\w])",norm(text))) if str(value).isascii() else norm(value) in norm(text)

def read_text(path,record):
    if path.suffix.lower()==".pdf":
        import fitz
        with fitz.open(path) as pdf:
            page=record.get("page")
            if not page or not 1<=page<=len(pdf): raise ValueError("supply one-based page")
            return pdf[page-1].get_text()
    text=path.read_text("utf-8-sig")
    if record.get("line"):return text.splitlines()[record["line"]-1]
    return text

def inspect(plan,ledger,inventory,native,output):
    problems=[]; sources={s["source_id"]:s for s in inventory.get("sources",[]) if isinstance(s,dict) and s.get("source_id")}
    verified={}; seen=set(); total=0; overruns=[]
    for i,page in enumerate(plan["slides"]):
        sid=page.get("slide_id",i+1)
        def flag(stage,rule,want,got,e=None,level="error"):
            problems.append(issue(stage,rule,want,got,sid,e,level))
        if sid in seen:flag("planning","unique_slide_id","distinct",sid)
        seen.add(sid)
        view=native[i] if i<len(native) else dict(text="",notes="")
        body=view["text"]
        speech=page.get("spoken_script",page.get("speaker_notes",""))
        if speech:
            seconds=estimate(page,plan.get("rates",{}))
            total+=seconds
            if seconds>float(page["planned_seconds"]):
                overruns.append(dict(slide_id=sid,estimate=seconds,budget=page["planned_seconds"],reason="spoken text, transition or actions exceed allocation"))
                flag("duration","speech_budget",page["planned_seconds"],seconds)
            if "estimated_seconds" in page and page["estimated_seconds"]!=seconds:flag("duration","stale_estimate",seconds,page["estimated_seconds"])
            if "spoken_script" in page and norm(speech) not in norm(view["notes"]):flag("content","spoken_notes",speech,view["notes"])
        if "allocated_seconds" in page and page["allocated_seconds"]!=page["planned_seconds"]:
            flag("duration","allocation",page["planned_seconds"],page["allocated_seconds"])
        for eid in page.get("evidence_ids",[]):
            if eid not in ledger:
                flag("evidence","unknown_id","known evidence",eid,eid);continue
            row=ledger[eid]; source=sources.get(row.get("source_id"),{})
            path=Path(source.get("path",""))
            if not path.is_absolute():path=output/path
            fact=row.get("fact")
            strict=bool(fact or row.get("verify") or plan.get("candidate_claims"))
            if path.is_file() and strict:
                if path not in verified:verified[path]=sha256(path)
                if verified[path]!=source.get("sha256"):
                    flag("evidence","source_hash",source.get("sha256"),verified[path],eid,"error" if strict else "warning")
                try:
                    raw=read_text(path,row)
                    if norm(row["excerpt"]) not in norm(raw):
                        pdf=path.suffix.lower()==".pdf"
                        approved=row.get("manual_review",{})
                        confirmed=pdf and approved.get("sha256")==verified[path] and approved.get("locator")==row["locator"] and approved.get("observation")
                        flag("evidence","excerpt",row["locator"],approved if confirmed else row["excerpt"],eid,
                             "warning" if confirmed or not strict else "review" if pdf else "error")
                    if fact:
                        # Bind row, column and all metadata to the same actual source record.
                        table=list(csv.DictReader(raw.splitlines(),delimiter=fact.get("delimiter",",")))
                        lines=[x for x in table if x.get(fact["row_key"])==fact["row"]]
                        if len(lines)!=1:flag("evidence","table_row",fact["row"],len(lines),eid)
                        else:
                            line=lines[0]
                            for field in ("metric","unit","group","control","scope"):
                                actual=line.get(field)
                                if actual!=fact.get(field) or not actual:flag("evidence","source_"+field,actual,fact.get(field),eid)
                            if fact["column"]!=line.get("metric") or line.get(fact["column"])!=str(fact["value"]):
                                flag("evidence","table_column_value",[line.get("metric"),line.get(line.get("metric"))],[fact["column"],fact["value"]],eid)
                except Exception as ex:
                    flag("evidence","manual_source_review",row.get("locator"),str(ex),eid,"review" if strict else "warning")
            elif strict:flag("evidence","missing_material",str(path),"unavailable",eid)
            for num in row.get("key_numbers",[]):
                if num.get("display") not in body:flag("content","visible_number",num.get("display"),body,eid)
            if fact:
                for field in ("metric","group","control","scope"):
                    if not matches(fact[field],body):flag("content","visible_"+field,fact[field],body,eid)
                if not matches(str(fact["value"])+fact["unit"],body.replace(str(fact["value"])+" ",str(fact["value"]))):
                    flag("content","value_unit",str(fact["value"])+fact["unit"],body,eid)
            if row.get("limited") or fact:
                for channel,content in [("slide",body),("speech",speech+" "+view["notes"])]:
                    if re.search(r"\b(always|universally|all populations|guarantees?|proves causality)\b|普遍适用|必然|所有人群|证明因果",content,re.I):
                        flag("content","overreach_"+channel,row["uncertainty"],content,eid,"review")
    if plan.get("candidate_claims"):
        ids=[p["slide_id"] for p in plan["slides"]]
        if ids!=plan["selected_claims"]:problems.append(issue("planning","order",plan["selected_claims"],ids))
        pool={c["claim_id"]:c for c in plan["candidate_claims"]}
        for i,p in enumerate(plan["slides"]):
            k=ids[i];c=pool[k]
            if p["claim"]!=c["claim"] or p["spoken_script"]!=c["speech"]:
                problems.append(issue("planning","claim_sync",k,"recompile after changing speech/claim",k))
            if set(c["prerequisites"])-set(ids[:i]) or p["evidence_ids"]!=c["evidence_ids"] or p["claim_ids"]!=[k]:
                problems.append(issue("planning","dependencies_and_binding",c["prerequisites"],ids[:i],k))
    report=output/"edit_report.json"
    if plan.get("mode")=="revise" or report.exists():
        if not report.exists():problems.append(issue("presentation_edit","edit_report","present","missing"))
        else:
            edits=load(report)
            if edits["output_sha256"]!=sha256(output/"presentation.pptx"):problems.append(issue("presentation_edit","package_integrity",edits["output_sha256"],"changed"))
            for action in edits["actions"]:
                if action["status"]!="applied":problems.append(issue("presentation_edit","blocked_action",action["action_id"],action.get("reason"),action.get("slide_id"),repairable=False))
    return problems,dict(estimated_total=total,overruns=overruns,includes_qa=plan["constraints"].get("includes_qa",False))
