"""Small source-bound observations, never causal or significance inference."""
import hashlib
import re
from decimal import Decimal, InvalidOperation, localcontext
from xml.etree import ElementTree as ET
from ga_common import rows_from, read_json, report, safe_id

def field(row,k):
    value=row[k]
    if value is None or not str(value).strip():
        raise ValueError("Missing "+k)
    return str(value).strip()

def calculate(c,path,cache):
    group,value,unit=c["group"],c["metric"],str(c["unit"]).strip()
    op=c["operation"]
    where=c.get("where",{})
    if not unit or group in where or value in where or op not in ("difference","ratio","percent_change","value"):
        raise ValueError("Declare metric, units, comparison axis and supported operation")
    key=(path,c.get("sheet"))
    if key not in cache:
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        cols,rows=rows_from(path,c.get("sheet"))
        if digest!=hashlib.sha256(path.read_bytes()).hexdigest() or len(set(cols))!=len(cols):
            raise ValueError("Changed source or duplicate columns")
        cache[key]=digest,cols,rows
    digest,cols,rows=cache[key]
    if c.get("sha256",digest)!=digest:
        raise ValueError("Claim source hash mismatch")
    uc=c.get("unit_column") or next((k for k in cols if k.lower() in ("unit","units")),None)
    dimensions=set(c.get("condition_cols",[]))|{k for k in cols if k.lower() in ("time","timepoint","dose","condition","treatment","group","timepoint_id","condition_id","treatment_id","group_id")}
    dimensions.discard(group)
    labels=[str(c["target"]).strip()]
    if op!="value":labels.append(str(c["reference"]).strip())
    if len(set(labels))!=len(labels) or not all(labels):
        raise ValueError("Two distinct comparison groups required")
    records=[]
    for label in labels:
        hits=[(i,r) for i,r in enumerate(rows,1) if str(r[group]).strip()==label and all(str(r[k]).strip()==str(v).strip() for k,v in where.items())]
        if len(hits)!=1:
            raise ValueError("Missing or ambiguous record for "+label)
        i,r=hits[0]
        if uc and field(r,uc)!=unit:
            raise ValueError("Incompatible units for "+label)
        raw=field(r,value)
        try:
            num=Decimal(raw)
        except InvalidOperation:
            raise ValueError("Invalid measurement")
        if not num.is_finite() or abs(num.adjusted())>100:
            raise ValueError("Unsupported measurement")
        records.append(dict(record_id=i,group=label,raw=raw,conditions={k:field(r,k) for k in sorted(dimensions|set(where))}))
    if records[0]["conditions"]!=records[-1]["conditions"]:
        raise ValueError("Different measurement conditions")
    a,b=Decimal(records[0]["raw"]),Decimal(records[-1]["raw"])
    if op in ("ratio","percent_change") and (b==0 or (op=="percent_change" and b<0)):
        raise ValueError("Undefined or ambiguous comparison baseline")
    with localcontext() as ctx:
        ctx.prec=40
        result={"difference":lambda:a-b,"ratio":lambda:a/b,"percent_change":lambda:(a-b)*100/b,"value":lambda:a}[op]()
        digits=c.get("decimals",max(0,-max(a.as_tuple().exponent,b.as_tuple().exponent)) if op in ("difference","value") else 3)
        if not isinstance(digits,int) or not 0<=digits<=15:raise ValueError("Invalid decimal precision")
        display=format(result,"."+str(digits)+"f")
        if result and not Decimal(display):raise ValueError("Increase precision to avoid false zero")
    unit_out={"ratio":"fold","percent_change":"%"}.get(op,unit)
    comparison={"difference":" - ","ratio":" / ","percent_change":" vs ","value":""}[op].join(labels)
    condition=", ".join(k+"="+v for k,v in records[0]["conditions"].items())
    text=comparison+": "+display+" "+unit_out+(" ("+condition+")" if condition else "")
    return dict(claim_id=c["id"],kind="observation",operation=op,metric=value,unit=unit,display_unit=unit_out,
                source_file=str(path),sha256=digest,sheet=c.get("sheet"),group_field=group,records=records,
                result=str(result),text=text,caption=text,unit_source=uc or "declared by author")

def prepare(job,base):
    if not job.get("claims"):
        return [],None
    if "input_svg" in job:
        raise ValueError("Keep original edits separate from generated observations")
    chart="data" in job
    path=(base/job["chart" if chart else "spec"]).resolve()
    spec=read_json(path)
    if chart and len(job["claims"])!=1:
        raise ValueError("Bind one chart title")
    bound=[]
    cache={}
    ids=set()
    targets=set()
    for c in job["claims"]:
        if not re.fullmatch(r"[\w-]+",c["id"]) or c["id"] in ids:raise ValueError("Duplicate or invalid claim id")
        ids.add(c["id"])
        src=(base/(job["data"] if chart else c["file"])).resolve()
        if chart:
            if (spec.get("y_col",spec.get("y"))!=c["metric"] or spec.get("y_unit")!=c["unit"]
                or spec.get("sheet")!=c.get("sheet") or c["group"] not in (spec.get("x_col",spec.get("x")),spec.get("group_col"))
                or any(str(c.get("where",{}).get(k))!=str(v) for k,v in spec.get("where",{}).items())):
                raise ValueError("Chart and claim measurement or filter mismatch")
            c={**c,"condition_cols":sorted(set(c.get("condition_cols",[])+spec.get("condition_cols",[]))),
               "unit_column":c.get("unit_column") or spec.get("unit_column")}
        rec=calculate(c,src,cache)
        if chart:
            spec["title"]=rec["text"]
            sid="claim-"+c["id"]
            spec["_bound_title"]=sid
            panel=job["name"]
        else:
            panel=c["panel"]
            node=next(n for n in spec["nodes"] if n["id"]==c["node"] and n.get("panel")==panel) if any(n["id"]==c["node"] and n.get("panel")==panel for n in spec["nodes"]) else None
            if node is None:raise ValueError("Claim node not in panel")
            sid="node-"+safe_id(c["node"])+"-label"
            node.update(label=rec["text"],source_ref=dict(file=str(src),location=[x["record_id"] for x in rec["records"]],evidence=rec["text"]))
        if sid in targets:raise ValueError("Repeated render target")
        targets.add(sid)
        rec.update(panel_id=panel,svg_id=sid,job_id=job.get("job_id",job["name"]),caption_id="caption-"+c["id"])
        bound.append(rec)
    for item in spec.get("encodings",[])+spec.get("embedded_bars",[]):
        if "table" in item:
            item["table"]["file"]=str((path.parent/item["table"]["file"]).resolve())
    return bound,spec

def temporary(spec,work):
    path=work/"_input"/"bound.json"
    report(spec,path)
    return path

def unbound_text(texts):
    return [t for t in texts if isinstance(t,str) and re.search(r"\d",t) and re.search(r"[a-zA-Z%\u4e00-\u9fff=<>±]",t)]

def verify(job,base,bound,svg):
    current,_=prepare(job,base)
    if current!=bound:raise ValueError("Source changed during rendering")
    root=ET.parse(svg).getroot()
    parent={c:p for p in root.iter() for c in p}
    matched=set()
    for rec in bound:
        targets=[e for e in root.iter() if e.get("id")==rec["svg_id"]]
        if len(targets)!=1:raise ValueError("Missing claim target")
        node=targets[0]
        text="".join("".join(node.itertext()).split())
        if text!="".join(rec["text"].split()):raise ValueError("Rendered claim differs from source")
        matched.update(node.iter())
        while node is not None:
            style=node.get("style","").replace(" ","")
            if node.get("visibility")=="hidden" or node.get("display")=="none" or node.get("opacity")=="0" or "display:none" in style or "visibility:hidden" in style:
                raise ValueError("Claim hidden")
            node=parent.get(node)
    other=[" ".join(e.itertext()).strip() for e in root.iter() if e.tag.endswith("}text") and e not in matched and not e.get("id","").startswith(("value-","key-"))]
    notes=unbound_text(other)
    suspicious=[s for s in notes if re.search(r"(?i)delta|difference|versus|\bvs\b|increas|decreas|higher|lower|Δ|差值|增加|减少|提高|下降|变化",s)]
    return dict(claims=bound,caption=" ".join(r["caption"] for r in bound),unbound=suspicious,
                review=["Verify remaining text and scientific interpretation manually."]+notes)
