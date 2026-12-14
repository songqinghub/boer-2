"""Read-only inspection and strict edits of individual OOXML runs."""
import sys, tempfile, zipfile, shutil, json, subprocess
from pathlib import Path
from lxml import etree as ET
from pptx import Presentation
from common import load, write_json, publish, sha256
from audit_talk import pptx_notes_and_text, NS
from editorial import validate_plan, number_index, select_numbers, title_of, build_matrix, VISUAL_FIELDS
from build_talk import cover_docs

def inspect_presentation(path, mode=None):
    slides=[]
    for i,s in enumerate(Presentation(str(path)).slides,1):
        objects=[]
        for obj in s.shapes:
            kind="table" if obj.has_table else "text" if obj.has_text_frame else "unsupported"
            objects.append(dict(object_id=obj.shape_id,name=obj.name,kind=kind,
                                text=obj.text if obj.has_text_frame else None))
        slides.append(dict(slide_id=s.slide_id,position=i,part=str(s.part.partname)[1:],
                           layout=str(s.slide_layout.part.partname),objects=objects))
    if mode not in (None,"build","revise"): raise ValueError("specify build or revise")
    return dict(mode=mode or ("revise" if slides else "build"),slides=slides,sha256=sha256(path))

def node(root,a):
    if type(a["object_id"])!=int: raise ValueError("unique numeric object ID required")
    items=root.xpath("./p:cSld/p:spTree/*[*/p:cNvPr/@id=$id]",namespaces=NS,id=str(a["object_id"]))
    if len(items)!=1: raise ValueError("missing or ambiguous object")
    shape=items[0]
    if shape.xpath(".//*[local-name()='oMath' or local-name()='fld' or local-name()='AlternateContent']",namespaces=NS):
        raise ValueError("complex object requires native review")
    if a["operation"]=="text" and shape.tag=="{"+NS["p"]+"}sp":
        body=shape.find("p:txBody",NS)
    elif a["operation"]=="cell":
        row,col=a["cell"]
        if min(row,col)<0: raise ValueError("invalid cell")
        cell=shape.findall(".//a:tbl/a:tr",NS)[row].findall("a:tc",NS)[col]
        if any(k in cell.attrib for k in ("rowSpan","gridSpan","vMerge","hMerge")): raise ValueError("merged cell")
        body=cell.find("a:txBody",NS)
    else: raise ValueError("unsupported operation or object")
    if body is None or len(body.findall("a:p",NS))!=1: raise ValueError("complex text body")
    runs=body.findall("a:p/a:r/a:t",NS)
    if len(runs)!=1 or body.findall(".//a:br",NS): raise ValueError("ambiguous or split text")
    return runs[0]

def check_delta(source,updated,actions):
    with zipfile.ZipFile(source) as z, zipfile.ZipFile(updated) as new:
        if set(z.namelist())!=set(new.namelist()) or len(set(z.namelist()))!=len(z.namelist()) or len(z.namelist())!=len(new.namelist()) or new.testzip():
            raise ValueError("package inventory/CRC changed")
        for name in z.namelist():
            edits=[a for a in actions if a["part"]==name]
            if not edits:
                if z.read(name)!=new.read(name): raise ValueError("unauthorized change "+name)
            else:
                original=ET.fromstring(z.read(name)); actual=ET.fromstring(new.read(name))
                for a in edits:
                    target=node(actual,a)
                    if target.text!=a["new_value"] or node(original,a).text!=a["old_value"]: raise ValueError("edit verification failed")
                    target.text=a["old_value"]
                if ET.tostring(original)!=ET.tostring(actual): raise ValueError("non-target XML changed")
    if len(Presentation(str(updated)).slides)!=len(Presentation(str(source)).slides): raise ValueError("page loss")

def revise(source,actions,plan,ledger_doc,qa,out,render=True):
    out.mkdir(parents=True,exist_ok=True)
    if source.resolve().is_relative_to(out.resolve()): raise ValueError("read original outside output")
    inventory=inspect_presentation(source,"revise")
    pages={x["slide_id"]:x for x in inventory["slides"]}
    errors,_,ledger=validate_plan(plan,ledger_doc,qa,final=True)
    if errors or len(pages)!=len(plan["slides"]): raise ValueError(errors or "fixed page count differs")
    if [x.get("slide_id") for x in plan["slides"]]!=list(pages): raise ValueError("plan must use native slide IDs in original order")
    records=[]; roots={}; touched=set()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp); copy=stage/"input.pptx";shutil.copyfile(source,copy)
        ppt=stage/"presentation.pptx"
        with zipfile.ZipFile(copy) as z:
            if any(f.startswith("_xmlsignatures/") for f in z.namelist()): raise ValueError("signed presentation")
            for a in actions:
                rec=dict(a,status="blocked");records.append(rec)
                try:
                    page=pages[a["slide_id"]];name=page["part"]
                    key=(name,a["object_id"],tuple(a.get("cell",[])) if a["operation"]=="cell" else ())
                    if key in touched or not a["action_id"] or sum(b["action_id"]==a["action_id"] for b in actions)!=1:
                        raise ValueError("duplicate target/action")
                    if not a["evidence_ids"] or not set(a["evidence_ids"])<=set(plan["slides"][page["position"]-1]["evidence_ids"]):
                        raise ValueError("unbound edit")
                    root=roots.setdefault(name,ET.fromstring(z.read(name)))
                    target=node(root,a)
                    if not a["old_value"] or target.text!=a["old_value"] or not a["new_value"].strip() or any(x in a["new_value"] for x in "\r\n"):
                        raise ValueError("old value mismatch or invalid replacement")
                    target.text=a["new_value"];touched.add(key)
                    rec.update(status="applied",part=name)
                except (KeyError,IndexError,ValueError,TypeError,AttributeError) as ex:
                    rec["reason"]=str(ex)
            applied=[a for a in records if a["status"]=="applied"]
            report=dict(actions=records,input_sha256=inventory["sha256"],status="pass" if len(applied)==len(actions) else "partial",
                        scope="Single-run text and simple cells only. Other parts byte-checked, complex visual fidelity needs inspection.")
            if not applied:
                report["status"]="blocked";write_json(out/"blocked_edits.json",report);return report
            with zipfile.ZipFile(ppt,"w") as new:
                for f in z.infolist():
                    new.writestr(f,ET.tostring(roots[f.filename],encoding="UTF-8",xml_declaration=True) if any(a["part"]==f.filename for a in applied) else z.read(f))
        copy.unlink()
        check_delta(source,ppt,applied)
        if sha256(source)!=inventory["sha256"]:raise ValueError("source changed")
        report.update(output_sha256=sha256(ppt),unchanged_parts_verified=True)
        mapped=[];numbers=number_index(ledger,[])
        for s,native in zip(plan["slides"],pptx_notes_and_text(ppt)["slides"]):
            ids=s["evidence_ids"]
            row={k:s.get(k) for k in ("slide","slide_id","claim","evidence_strength","story_role","planned_seconds")}
            row.update(action_title=title_of(s),kind=s.get("kind","evidence"),speaker_notes=native["notes"],
                       uncertainty=s.get("uncertainty") or " ".join(ledger[k]["uncertainty"] for k in ids),
                       evidence=[dict(evidence_id=k,source_id=ledger[k]["source_id"],locator=ledger[k]["locator"],supports=ledger[k]["proposition"]) for k in ids],
                       key_numbers=[numbers[k] for k in select_numbers(s,numbers)[1]],
                       visual={k:v for k,v in (s.get("visual") or {}).items() if k in VISUAL_FIELDS} or None)
            mapped.append(row)
        if any(not row["speaker_notes"] for row in mapped):
            report["status"]="partial"; report["missing_notes"]=True
        write_json(stage/"evidence_map.json",dict(slides=mapped))
        write_json(stage/"evidence_matrix.json",build_matrix(plan,ledger,qa,mapped))
        write_json(stage/"edit_report.json",report)
        cover_docs(stage,plan,qa,mapped)
        log=Path("versions/change_log.jsonl"); (stage/log).parent.mkdir()
        prev=(out/log).read_text("utf8") if (out/log).exists() else ""
        (stage/log).write_text(prev+json.dumps(dict(version="revise",change="Targeted edits",reason="case instructions",files=[ppt.name,"edit_report.json"],affected_slides=sorted({pages[a["slide_id"]]["position"] for a in applied}),status=report["status"]))+"\n",encoding="utf8")
        publish([(f,out/f.relative_to(stage)) for f in stage.rglob("*") if f.is_file()])
    if render:
        subprocess.run([sys.executable,str(Path(__file__).with_name("render_talk.py")),"--pptx",str(out/ppt.name),"--output-dir",str(out),"--expected-slides",str(len(pages))],check=True)
    return report

if __name__=="__main__":
    mode,path,file,*args=sys.argv[1:]
    if mode=="inspect":write_json(Path(file),inspect_presentation(Path(path)))
    elif mode=="revise":
        out=Path(args[0])
        result=revise(Path(path),load(Path(file)),load(out/"talk_plan.json"),load(out/"evidence_ledger.json"),load(out/"qa.json"),out)
        sys.exit(0 if result["status"]=="pass" else 1)
    else:raise ValueError(mode)
