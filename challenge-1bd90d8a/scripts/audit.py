"""Compare verified editions. Authority is the supplied instruction, never the new SVG."""
from pathlib import Path
from collections import defaultdict
import re
import chart_tool as c
from chart_tool import require
import edit_chart as edit
import series_chart as charts


def digest(obj):
    return c.sha256_bytes(c.json_bytes(obj))


def inventory(raw):
    paths = edit.index(raw)
    items, dependents = {}, defaultdict(set)
    for path,node in paths.items():
        key = node["id"] or "@"+path
        require(key not in items,"ambiguous locator")
        attrs = node["attrs"]
        refs = set()
        for k,v in attrs.items():
            if k.split("|")[-1]=="href" and v.startswith("#"):
                refs.add(v[1:])
            refs.update(re.findall(r"url\(\s*['\"]?#([^\s)'\";]+)",v))
        parent = paths.get(path.rpartition("/")[0])
        ancestor = (parent["id"] or "@"+parent["path"]) if parent else None
        if ancestor:
            dependents[ancestor].add(key)
        for ref in refs:
            dependents[ref].add(key)
        items[key]=dict(tag=node["tag"],position=path,parent=ancestor,refs=sorted(refs),
                        attributes=attrs,text=node["text"])
    return items,dependents


def diff(before,after):
    left,a=inventory(before)
    right,b=inventory(after)
    rows=[]
    for key in sorted(left.keys()|right.keys()):
        x,y=left.get(key,{}),right.get(key,{})
        if x==y:
            continue
        fields=[k for k in sorted(x.keys()|y.keys()) if x.get(k)!=y.get(k)]
        attrs=[k for k in sorted(x.get("attributes",{}).keys()|y.get("attributes",{}).keys())
               if x.get("attributes",{}).get(k)!=y.get("attributes",{}).get(k)]
        kind="STRUCTURE" if any(k in fields for k in ("tag","parent","refs","position")) else (
             "LAYOUT" if set(attrs)&set("x y x1 y1 x2 y2 cx cy d width height transform points viewBox".split()) else
             "DATA" if "text" in fields else "STYLE")
        impacted,stack=set(),[key]
        while stack:
            u=stack.pop()
            if u not in impacted:
                impacted.add(u)
                stack.extend(a[u]|b[u])
                for items,deps in ((left,a),(right,b)):
                    parent=items.get(u,{}).get("parent")
                    while parent:
                        stack.extend(v for v in deps[parent] if parent in items.get(v,{}).get("refs",[]))
                        parent=items[parent]["parent"]
        rows.append(dict(target_id=key,change_type=kind,fields=fields,attributes=attrs,
                         operation="add" if not x else "delete" if not y else "modify",
                         before_hash=digest(x),after_hash=digest(y),affected_objects=sorted(impacted)))
    return rows


def report(before,after,approved,refs,reason,extra=()):
    changes=list(extra)+diff(before,after)
    ok=after==approved
    for i,row in enumerate(changes,1):
        row.update(change_id="D"+str(i),authorization_status="authorized" if ok else "unverified",
                   validation_status="pass" if ok else "fail",source_refs=refs,reason=reason)
    return dict(status="pass" if ok else "fail",before_hash=c.sha256_bytes(before),
                after_hash=c.sha256_bytes(after),changes=changes,source_refs=refs,reason=reason)


def edited(source,request,out,verify=False):
    before=source.read_bytes()
    obj=c.load_json(request)
    approved,log=edit.patch(before,obj)
    if not verify:
        edit.run(source,request,out)
    changes=report(before,(out/"figure.svg").read_bytes(),approved,
                   [str(source),*[e["source"] for e in obj["edits"]]],
                   [e["reason"] for e in obj["edits"]])
    if changes["status"]!="pass":
        raise c.ToolError("unauthorized object(s): "+str([x["target_id"] for x in changes["changes"]]))
    if verify:
        edit.run(source,request,out,True)
    return changes


def logical(target,kind,before,after,affected):
    return dict(target_id=target,change_type=kind,before_hash=digest(before),
                after_hash=digest(after),affected_objects=sorted(affected))


def revision(previous,spec,out,scope,preflight=False):
    old=c.load_json(previous/"spec.json")
    charts.check(old,previous)
    if not preflight:
        charts.check(spec,out)
    before=(previous/"figure.svg").read_bytes()
    after=None if preflight else (out/"figure.svg").read_bytes()
    require(scope["before_hash"]==c.sha256_bytes(before) and scope["reason"] and scope["source"],
            "wrong revision base or missing evidence")
    rows=[]
    prior=c.load_json(previous/"mapping.json")
    current=charts.make(spec)["mapping"] if preflight else c.load_json(out/"mapping.json")
    def cells(m):
        return {r["row_id"]+"."+name:cell for r in m["tables"][0]["rows"] for name,cell in r["cells"].items()}
    x,y=cells(prior),cells(current)
    require(x.keys()==y.keys(),"row/field set changed; use a new chart")
    changed={k:y[k]["raw"] for k in x if x[k]!=y[k]}
    require(changed==scope.get("cells",{}),"unauthorized data changes "+str(sorted(changed)))
    for k in changed:
        rid=k.split(".")[0]
        targets={m["svg_id"] for m in current["marks"] if m["row_id"]==rid}
        targets.update("mark-M"+e["start"]+"-segment" for e in current.get("sampling",{}).get("edges",[])
                       if rid in (e["start"],e["end"]) and e["allowed"])
        rows.append(logical(k,"DATA",x[k],y[k],targets))
    delta={k:spec.get(k) for k in old.keys()|spec.keys() if old.get(k)!=spec.get(k)}
    require(delta==scope.get("fields",{}),"configuration differs from approved fields: "+str(sorted(delta)))
    for k in delta:
        kind="SCALE" if k=="domains" else "LAYOUT" if k in ("width","height") else (
             "STYLE" if k in ("colors","font_size","font_family","title","x_label","y_label") else "STRUCTURE")
        rows.append(logical(k,kind,old.get(k),spec.get(k),["layer-data","axis-x","axis-y"]))
    for a,b in zip(prior["scales"],current["scales"]):
        if a["domain"]!=b["domain"]:
            rows.append(logical("scale-"+b["axis"],"SCALE",a["domain"],b["domain"],
                                [v["svg_id"] for v in current["marks"]]))
    if preflight:
        return
    return report(before,after,c.render_svg(c.load_json(out/"chart_data.json"),current,
                  c.load_json(out/"style.json")),[scope["source"],old["source"],spec["source"]],scope["reason"],rows)
