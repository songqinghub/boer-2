"""Compose checked native charts by translation only. No CSS or raster flattening."""
from pathlib import Path
import re
from xml.etree import ElementTree as ET
import chart_tool as c
from chart_tool import require
import series_chart as a
from validate_artifacts import check_report

ET.register_namespace("",c.SVG_NS)
SVG="{"+c.SVG_NS+"}"


def overlay(base,patch):
    result=dict(base)
    for k,v in patch.items():
        result[k]=overlay(base[k],v) if isinstance(v,dict) and isinstance(base.get(k),dict) else v
    return result


def chart(obj,folder):
    cfg=dict(obj.get("data_mapping",{}))
    if obj.get("source_files"):
        require(len(obj["source_files"])==1,"one measurement source per panel")
        cfg["source"]=obj["source_files"][0]
    cfg.update(case_id=obj["case_id"],kind=obj.get("chart_type",cfg.get("kind")))
    if obj.get("filters"):
        cfg["where"]=obj["filters"]
    if obj.get("sampling_plan"):
        cfg["sampling_plan"]=dict(obj["sampling_plan"])
        plan=cfg["sampling_plan"]
        plan["source"]=str((folder/plan["source"]).resolve())
    for axis in ("x","y"):
        axis_cfg=obj.get(axis+"_axis",{})
        require(set(axis_cfg)<={"unit","domain","label"},"unsupported axis option")
        if "domain" in axis_cfg:
            cfg["domains"]={**cfg.get("domains",{}),axis:axis_cfg["domain"]}
        if "label" in axis_cfg:
            cfg[axis+"_label"]=axis_cfg["label"]
        if "unit" in axis_cfg:
            cfg["unit" if axis=="y" else "x_unit"]=axis_cfg["unit"]
    legend=obj.get("legend_config",{})
    require(set(legend)<={"colors"},"use independent legend labels from source")
    cfg.update(legend)
    style=obj.get("style_overrides",{})
    require(set(style)<={"font_family","font_size","title","width","height"},"unsupported style")
    cfg.update(style)
    cfg["source"]=str((folder/cfg["source"]).resolve())
    return cfg


def layout(task,folder):
    panel=task["panel_config"]
    items=panel["panels"]
    cols=panel.get("cols",2)
    gap=panel.get("gap",24)
    require(2<=len(items)<=6 and type(cols)==int and 1<=cols<=len(items)
            and type(gap)==int and 0<=gap<=500,"check panel count, columns and gap")
    rows=[]
    names=set()
    for item in items:
        pid=item["panel_id"]
        require(re.fullmatch("[a-zA-Z][a-zA-Z0-9-]{0,31}",pid) and pid.lower() not in names,
                "unsafe or duplicated panel_id")
        names.add(pid.lower())
        cfg=chart(overlay(task,item),folder)
        require(cfg["case_id"]==task["case_id"],"case mismatch")
        rows.append((pid,cfg))
    cw=max(cfg.get("width",760) for _,cfg in rows)
    ch=max(cfg.get("height",445) for _,cfg in rows)
    height=(len(rows)+cols-1)//cols
    canvas=[cols*(cw+gap)-gap,height*(ch+gap)-gap]
    require(all(type(n)==int and n>0 for n in canvas) and canvas[0]*canvas[1]<=32000000,"oversize")
    slots=[(pid,cfg,(i%cols)*(cw+gap),(i//cols)*(ch+gap)) for i,(pid,cfg) in enumerate(rows)]
    return canvas,slots


def compose(task,folder,out,verify=False):
    (width,height),slots=layout(task,folder)
    top=ET.Element(SVG+"svg",dict(width=str(width),height=str(height),viewBox=f"0 0 {width} {height}"))
    ET.SubElement(top,SVG+"rect",dict(width=str(width),height=str(height),fill="#FFFFFF"))
    ledger=[]
    for pid,cfg,x,y in slots:
        directory=out/"panels"/pid
        spec=directory.parent/(pid+".json")
        if not verify:
            spec.parent.mkdir(parents=True,exist_ok=True)
            c.atomic_json(spec,cfg)
            a.run(spec,directory)
        else:
            require(c.load_json(spec)==cfg,"panel input changed")
            a.check(cfg,directory)
        child=ET.fromstring((directory/"figure.svg").read_bytes())
        group=ET.SubElement(top,SVG+"g",dict(id=pid,transform=f"translate({x} {y})"))
        for e in child.iter():
            if "id" in e.attrib:
                e.set("id",pid+"__"+e.get("id"))
            for key,v in list(e.attrib.items()):
                if "url(#" in v:
                    e.set(key,v.replace("url(#","url(#"+pid+"__"))
        group.extend(child)
        src=c.load_json(directory/"source_map.json")
        for mark in src["marks"]:
            mark["final_id"]=pid+"__"+mark["svg_id"]
        ledger.append(dict(panel_id=pid,box=[x,y,int(child.get("width")),int(child.get("height"))],
                           source_mapping=src,panel_output="panels/"+pid,config=cfg,
                           mapping_sha256=c.sha256_file(directory/"mapping.json")))
    data=ET.tostring(top,encoding="utf-8",xml_declaration=True)
    svg=out/"figure.svg"
    if not verify:
        c.atomic_bytes(svg,data)
        c.atomic_json(out/"source_map.json",ledger)
    require(c.load_json(out/"source_map.json")==ledger,"panel source mapping mismatch")
    summary=inspect(svg.read_bytes(),ledger,width,height)
    require(data==svg.read_bytes(),"panel content or ordering differs from verified singles")
    if not verify:
        c.export_svg(svg,"png,pdf","auto",out,out/"export_checks.json")
        c.atomic_json(out/"canvas_audit.json",summary)
    require(c.load_json(out/"canvas_audit.json")==summary,"canvas report mismatch")
    paths={k:out/("figure."+k) for k in ("png","pdf")}
    errors=check_report(out/"export_checks.json",svg,ET.fromstring(data),paths,
                        dict(png=c.png_audit(paths["png"]),pdf=c.pdf_audit(paths["pdf"])))
    require(not errors,str(errors))
    return summary


def inspect(data,ledger,width,height):
    root=ET.fromstring(data)
    ids={}
    for e in root.iter():
        if "id" in e.attrib:
            require(e.get("id") not in ids,"duplicate final ID")
            ids[e.get("id")]=e
    require(root.get("viewBox")==f"0 0 {width} {height}" and len(root)==len(ledger)+1,"canvas bounds/count")
    boxes=[]
    texts=[]
    fonts=set()
    for record in ledger:
        pid=record["panel_id"]
        x,y,w,h=record["box"]
        g=ids[pid]
        require(g.get("transform")==f"translate({x} {y})" and x+w<=width and y+h<=height,"panel position")
        box=(x,y,x+w,y+h)
        require(not any(c.overlap_area(box,r)>0 for r in boxes),"overlapping panels")
        boxes.append(box)
        cfg=record["config"]
        for e in g.iter():
            require("clip-path" not in e.attrib,"unexpected clip")
            if e.tag==SVG+"text":
                label=c.exact_text(e)
                require(not any(ch in label for ch in ("\ufffd","\u25a1")),"unresolved glyph")
                fonts.add(e.get("font-family","default"))
                a1,b1,a2,b2=c.text_bounds(e)
                require(a1>=-.5 and b1>=-.5 and a2<=w+.5 and b2<=h+.5,"clipped label "+label)
                rect=(x+a1,y+b1,x+a2,y+b2)
                require(not any(c.overlap_area(rect,r)>1 for r in texts),"text collision "+label)
                texts.append(rect)
        for axis,key in (("x","x_unit"),("y","unit")):
            unit=cfg.get(key,"unitless")
            label=c.exact_text(ids[pid+"__axis-"+axis])
            require(unit=="unitless" or unit in label,"wrong axis unit")
        for mark in record["source_mapping"]["marks"]:
            sid=mark["series"]
            require(ids[mark["final_id"]].get("data-series-id")==sid and
                    c.exact_text(ids[pid+"__legend-"+sid])==mark["group"],"wrong panel legend")
    return dict(panels=len(boxes),boxes=list(map(list,boxes)),unique_ids=len(ids),labels=len(texts),
                fonts=sorted(fonts),sha256=c.sha256_bytes(data),
                review="Check actual glyph coverage, text bounds and font substitutions in rendered PNG and PDF.")
