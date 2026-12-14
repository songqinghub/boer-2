"""Compare a source-first inventory to an independently authored drawing."""
import json
from pathlib import Path
from _common import read_json, file_hash, parse_svg, elements_by_id
from relations import RULES, check_graphics
import _spec
import evidence


def issue(code, fact=None, element=None, expected=None, actual=None, status="fail", note=""):
    f = fact or {}
    return dict(status=status, severity={"fail":"error","warning":"warning","unresolved":"review","pass":"info"}[status],
                error_code=code, fact_id=f.get("fact_id"), element_id=element,
                source_refs=f.get("source_refs", []), expected=expected, actual=actual,
                explanation=note or code.replace("_"," ").lower())


def signature(kind, row):
    predicate = row.get("type") if kind=="relation" else ("containment" if kind=="group" else kind)
    rule = RULES.get(predicate)
    return dict(fact_type=kind, subject=row.get("from",row["id"]), predicate=predicate,
                object=row.get("to",row.get("members",row.get("label",row.get("new")))),
                direction=rule.direction if rule else "none", polarity=rule.polarity if rule else "neutral",
                conditions=row.get("conditions",[]))


def prepare(spec, folder):
    if "_inventory_path" in spec:
        spec["_ledger_hash"]=file_hash(spec["_inventory_path"])
    evidence.clear_run_cache()
    if "facts" not in spec:
        return
    if not isinstance(spec["facts"],list) or not spec["facts"]:
        raise ValueError("Need a nonempty independent fact inventory")
    ids=set()
    for f in spec["facts"]:
        key=f["fact_id"]
        if not _spec.valid_id(key) or key in ids:
            raise ValueError("Duplicate or invalid fact ID")
        ids.add(key)
        if f["requirement"] not in {"required","optional","prohibited","unresolved"} or f["certainty"] not in {"explicit","contextual","inferred","unresolved"}:
            raise ValueError("Invalid fact status: "+key)
        if not isinstance(f.get("conditions"),list) or not isinstance(f.get("source_refs"),list):
            raise ValueError("Need conditions and source_refs: "+key)
        if f["fact_type"]=="relation" and f["predicate"] not in RULES:
            raise ValueError("Unknown predicate: "+key)
    for r in spec["relations"]:
        if r["type"]=="feedback":
            r["feedback"]=True
    spec["_source_hashes"]={}
    for f in spec["facts"]:
        for ref in f["source_refs"]:
            path=_spec.input_file(spec["inputs"],ref["file"])
            if path.is_file() and path not in spec["_source_hashes"]:
                spec["_source_hashes"][path]=file_hash(path)


def audit(spec, art):
    root=parse_svg(art["svg"]).getroot()
    index=elements_by_id(root)
    facts=spec.get("facts",[])
    strict="facts" in spec
    issues=[]
    if not strict:
        issues.append(issue("DECLARED_ONLY",status="warning",note="Legacy specification. Independent omissions cannot be excluded."))
    by_id={f["fact_id"]:f for f in facts}
    reverse={}
    for f in facts:
        f.update(rendered_element_ids=[],render_status="absent",verification="pass")
        if not f["source_refs"]:
            issues.append(issue("SOURCE_MISSING",f,status="unresolved" if f["requirement"]=="unresolved" else "fail"))
        for ref in f["source_refs"]:
            try:
                path=_spec.input_file(spec["inputs"],ref["file"])
                evidence.confirm(path,ref)
                if ref.get("sha256",spec["_source_hashes"][path])!=spec["_source_hashes"][path]:
                    raise ValueError("Source digest differs")
            except (*evidence.READ_ERRORS, RuntimeError) as exc:
                issues.append(issue("SOURCE_MISSING",f,actual=str(exc)))
        if f["certainty"]=="unresolved" or f["requirement"]=="unresolved":
            issues.append(issue("UNRESOLVED",f,status="unresolved"))
    for key,kind,row in _spec.items(spec):
        name=row["id"]
        fid=row.get("fact_id",name)
        f=by_id.get(fid)
        actual=signature(kind,row)
        if not strict:
            f=dict(actual,fact_id=fid,certainty="unresolved",requirement="required",source_refs=[row["source"]],
                   rendered_element_ids=[],verification="unresolved")
            facts.append(f)
        if not f:
            issues.append(issue("UNSUPPORTED_ELEMENT",{"fact_id":fid},name,actual=actual))
            continue
        if name not in index:
            issues.append(issue("MISSING_ELEMENT",f,name))
            continue
        reverse.setdefault(name,[]).append(fid)
        f["rendered_element_ids"].append(name)
        f["render_status"]="rendered"
        if strict:
            if f["requirement"] in {"prohibited","unresolved"} or f["certainty"]=="unresolved":
                issues.append(issue("FORBIDDEN_ASSERTION",f,name))
            if not any(all(ref.get(k)==v for k,v in row["source"].items()) for ref in f["source_refs"]):
                issues.append(issue("SOURCE_BINDING",f,name,actual=row["source"]))
            if f["fact_type"]=="attribute" and kind in {"entity","edit"}:
                actual.update(fact_type="attribute",predicate=row.get("attribute",row.get("field")),subject=row.get("subject",name))
            for field,value in actual.items():
                if field not in f or f[field]!=value:
                    issues.append(issue("MISMATCH_"+field.upper(),f,name,f.get(field),value))
            if kind=="relation":
                if actual["polarity"]!="neutral" and (not f.get("basis") or f["certainty"] not in ("explicit","contextual")):
                    issues.append(issue("UNSUPPORTED_EFFECT",f,name,expected="Cited explanation of sign and direction"))
                if f["certainty"]=="inferred" and row["type"]!="inferred":
                    issues.append(issue("UNMARKED_INFERENCE",f,name))
                if f["conditions"] and not all(str(c) in (row.get("label") or "") for c in f["conditions"]):
                    issues.append(issue("CONDITION_LABEL",f,name,f["conditions"],row.get("label")))
            if kind=="edit" and "bar" in row and f.get("bar")!=row["bar"]:
                issues.append(issue("CALIBRATION_AUTHORIZATION",f,name))
            if kind=="edit" and (f.get("field")!=row.get("field","bar") or f.get("old")!=row.get("old")):
                issues.append(issue("EDIT_AUTHORIZATION",f,name))
            if kind=="series":
                sel=art["series"][name]
                if any(f.get(k)!=sel[k] for k in ("file","x","y","records","where")) or not f.get("unit") or f["unit"] not in spec["ylabel"]:
                    issues.append(issue("DATA_MAPPING",f,name,actual=sel))
        if kind=="entity":
            label=index.get(name+"-label")
            if label is not None and "".join("".join(label.itertext()).split())!="".join(row["label"].split()):
                issues.append(issue("ENTITY_LABEL",f,name,row["label"],"".join(label.itertext())))
        if kind=="group":
            seen=index[name].get("data-members")
            if seen is not None:
                members=seen.split()
            else:
                members=[node.get("id") for node in index[name] if node.tag.endswith("}g")]
            if set(members)!=set(row["members"]):
                issues.append(issue("MEMBERSHIP",f,name,row["members"],members))
        if kind=="relation" and root.get("data-layout")=="native":
            g=index[name]
            for attr in ("from","to","type"):
                if g.get("data-"+attr)!=row[attr]:
                    issues.append(issue("SVG_"+attr.upper(),f,name,row[attr],g.get("data-"+attr)))
            if row.get("label") and (name+"-label" not in index or "".join(index[name+"-label"].itertext())!=row["label"]):
                issues.append(issue("EDGE_LABEL",f,name,row["label"],None))
            issues.extend(check_graphics(index,row,art,f,issue))
    if spec.get("table_sync"):
        table=read_json(art["svg"].parent/"table-sync.json")
        assignment=spec["table_sync"]
        bands={b["code"]:b for b in assignment["mapping"]["bands"]}
        for rec in table["records"]:
            fid="table:"+rec["key"]
            targets=[v for pair in rec["targets"] for v in pair]
            ref=dict(file=assignment["csv"],column=rec["column"],record=rec["record"],unit=rec["unit"],quote=rec["value"])
            f=by_id.get(fid)
            if f is None:
                if strict:
                    issues.append(issue("TABLE_FACT_MISSING",dict(fact_id=fid,source_refs=[ref]),targets[0]))
                    continue
                f=dict(fact_id=fid,fact_type="attribute",predicate=rec["column"],subject=rec["key"],
                       object=rec["value"],direction="none",polarity="neutral",certainty="explicit",requirement="required",
                       conditions=[],source_refs=[ref],verification="unresolved")
                facts.append(f)
            if (f["object"]!=rec["value"] or f["subject"]!=rec["key"] or f["predicate"]!=rec["column"]
                or f["requirement"] in ("prohibited","unresolved") or not any(all(loc.get(k)==v for k,v in ref.items()) for loc in f["source_refs"])):
                issues.append(issue("TABLE_SOURCE",f,targets[0],ref))
            f.update(render_status="rendered",rendered_element_ids=targets)
            for n in targets:
                reverse.setdefault(n,[]).append(fid)
            for fill,label in rec["targets"]:
                if not evidence.has_phrase(rec["value"],"".join(index[label].itertext())):
                    issues.append(issue("TABLE_LABEL",f,label,rec["value"]))
                for obj in (fill,bands[rec["code"]]["legend"][0]):
                    node=index[obj]
                    color=node.get("fill","")
                    for decl in node.get("style","").split(";"):
                        if decl.partition(":")[0].strip()=="fill":
                            color=decl.partition(":")[2].strip()
                    if color.lower()!=bands[rec["code"]]["color"].lower():
                        issues.append(issue("TABLE_COLOR",f,obj,bands[rec["code"]]["color"],color))
    for f in facts:
        if f["requirement"]=="prohibited" and f["fact_type"]=="relation":
            for edge in spec["relations"]:
                if (edge["from"],edge["type"],edge["to"])==(f["subject"],f["predicate"],f["object"]):
                    issues.append(issue("PROHIBITED_RELATION",f,edge["id"]))
        if f["requirement"]=="required" and not f["rendered_element_ids"]:
            issues.append(issue("REQUIRED_MISSING",f))
        for x in issues:
            if x["fact_id"]==f["fact_id"] and f["verification"]!="fail":
                f["verification"]=x["status"]
    if root.get("data-layout")=="native":
        expected_ids=set(reverse)|{"title","legend"}|{n+"-label" for n in reverse}
        for r in spec["relations"]:
            expected_ids.update(["legend-"+r["type"],"legend-"+r["type"]+"-label"])
        for n,g in index.items():
            if n not in expected_ids:
                issues.append(issue("UNBOUND_GRAPHIC",element=n))
        for node in root.iter():
            if node.tag.endswith("}style") or any(node.get(k) for k in ("marker-end","marker-start","style","visibility","display")):
                issues.append(issue("UNEXPECTED_OVERRIDE",element=node.get("id")))

    if spec.get("original"):
        for f in facts:
            if f["fact_type"]=="edit":
                f["original"]={"file":spec["original"].name,"element_id":f["subject"],"sha256":file_hash(spec["original"])}
    return dict(facts=facts,element_facts=reverse,issues=issues,independent=strict,
                source_hashes={str(k.relative_to(spec["inputs"])):v for k,v in spec.get("_source_hashes",{}).items()})
