"""One decision at the staging boundary. Keep evidence on failure."""
from _common import read_json, write_json, file_hash, parse_svg, elements_by_id
from ledger import audit, issue
import time


def final_verify(spec, art, exports, checks, result, missing, protection, started):
    report=art["inventory_report"] if art.get("validated_svg")==file_hash(art["svg"]) else audit(spec,art)
    errors=report["issues"]
    for path,h in spec.get("_source_hashes",{}).items():
        if file_hash(path)!=h:
            errors.append(issue("SOURCE_CHANGED",actual=path.name))
    root=parse_svg(art["svg"]).getroot()
    index=elements_by_id(root)
    for cycle in spec.get("_cycles",[]):
        errors.append(issue("ORDER_CYCLE",actual=cycle,status="unresolved",note="Preserved all arcs. Confirm order with source."))
    if missing:
        errors.append(issue("CONTRACT_GAPS",actual=missing,status="unresolved"))
    for item in checks:
        if item["pass"] is False or item["check"]=="font_fallback":
            errors.append(issue(item["check"],expected=item["expected"],actual=item["observed"],status="unresolved"))
    if spec["mode"]=="edit":
        from source_edit import impact
        svg=art["svg"]
        auth=read_json(svg.with_suffix(".authorization.json"))
        log=read_json(svg.with_suffix(".edit-log.json"))
        diff=impact(auth,spec["original"],svg,log)
        region=protection.get("region",{"status":"unresolved"})
        if region["status"]=="fail":
            diff["protected_region_changes"].append(region)
            diff["pass"]=False
        if not diff["pass"]:
            errors.append(issue("EDIT_IMPACT",actual=diff))
        elif region["status"]=="unresolved":
            errors.append(issue("INVISIBLE_PROTECTION",actual=region,status="unresolved"))
        report["edit_impact"]=diff
        if "table_hash" in art:
            table=read_json(svg.parent/"table-sync.json")
            if file_hash(spec["inputs"]/spec["table_sync"]["csv"])!=art["table_hash"]:
                errors.append(issue("TABLE_CHANGED"))
            for op in table["edits"]:
                node=index[op["id"]]
                actual=node.text if op["field"]=="text" else node.get(op["field"])
                if actual!=op["new"]:
                    errors.append(issue("TABLE_MISMATCH",element=op["id"],expected=op["new"],actual=actual))
            report["table_bindings"]=table["records"]
    if "routes" in art:
        from _svgdraw import crosses
        samples=export_arrow_check(root,art,exports["png"],spec["relations"])
        report["pdf_preview_arrows"]=samples
        for sample in samples:
            if not all(sample["wing_ink"]):
                errors.append(issue("CHECK_PDF_TIP",element=sample["id"],actual=sample,status="unresolved"))
        routes=art["routes"]
        segments=[]
        for edge in spec["relations"]:
            route=routes[edge["id"]]
            for a,b in zip(route,route[1:]):
                for name,box in art["boxes"].items():
                    if name not in (edge["from"],edge["to"]) and crosses(a,b,box,0):
                        errors.append(issue("ROUTE_OVER_NODE",element=edge["id"],actual=name))
                segments.append((edge["id"],a,b))
        def orient(a,b,c):
            return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        cross=set()
        for i,(e,a,b) in enumerate(segments):
            for k,c,d in segments[:i]:
                if e!=k and orient(a,b,c)*orient(a,b,d)<0 and orient(c,d,a)*orient(c,d,b)<0:
                    cross.add((e,k))
        if cross:
            errors.append(issue("EDGE_CROSSING",actual=sorted(cross),status="warning"))
    if report["independent"] and any(e["status"]=="fail" for e in errors):
        for fact in report["facts"]:
            if any(e["status"]=="fail" and (e["fact_id"]==fact["fact_id"] or e["element_id"] in fact["rendered_element_ids"]) for e in errors):
                fact["verification"]="fail"
    report.update(files={file.name:file_hash(file) for file in exports.values()},
                  script_model_requests=0,agent_requests=spec.get("agent_requests"),
                  ledger_sha256=spec.get("_ledger_hash"),elapsed_s=round(time.perf_counter()-started,4))
    report["status"]=next((s for s in ("fail","unresolved","warning") if any(e["status"]==s for e in errors)),"pass")
    if report["status"]=="unresolved":
        result["status"]="partial"
    write_json(art["svg"].parent/"fact-audit.json",report)
    if report["status"]=="fail":
        raise ValueError("Fact or edit check failed: "+str([i["error_code"] for i in errors][:8]))
    return report

def export_arrow_check(root,art,preview,relations):
    """Check expected arrow wing ink in the actual rasterized PDF."""
    from PIL import Image
    from relations import RULES
    import math
    index=elements_by_id(root)
    _,_,w,h=map(float,root.get("viewBox").split())
    body=next(g for g in root if g.get("transform"))
    shift=float(body.get("transform").removeprefix("translate(0 ").removesuffix(")"))
    samples=[]
    with Image.open(preview) as png:
        im=png.convert("RGB")
    sx,sy=im.width/w,im.height/h
    for edge in relations:
        name=edge["id"]
        rule=RULES[edge["type"]]
        if rule.direction!="forward":
            continue
        p,q=art["routes"][name][-2:]
        distance=math.dist(p,q)
        ux,uy=[(x-y)/distance for x,y in zip(q,p)]
        # Probe wings, offset from the centreline. Endpoint shape was checked separately in SVG.
        hits=[]
        for lateral in (-3.35,3.35):
            along=-3 if rule.end=="bar" else -6.7
            x=round((q[0]+ux*along-uy*lateral)*sx)
            y=round((q[1]+shift+uy*along+ux*lateral)*sy)
            radius=max(1,round(sx*.8))
            target=tuple(bytes.fromhex(rule.color[1:]))
            crop=im.crop((max(0,x-radius),max(0,y-radius),min(im.width,x+radius+1),min(im.height,y+radius+1)))
            hits.append(any(math.dist(pixel,target)<95 for pixel in crop.getdata()))
        samples.append({"id":name,"wing_ink":hits})
    return samples
