"""Independent checks for editable Matplotlib categorical bars."""
import json, math, re
from collections import defaultdict, Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr

def columns(spec):
    return (spec.get("x_col") or spec.get("x"),spec.get("group_col") or spec.get("group") or spec.get("hue"),spec.get("y_col") or spec.get("y"))

def val(row,k):
    return str(row[k]).strip()

def selected(spec,row):
    return all(val(row,k)==str(v).strip() for k,v in spec.get("where",{}).items())

def dimensions(spec,row):
    auto=[k for k in row if k.lower() in ("time","timepoint","condition","treatment","dose","group","group_id","treatment_id","timepoint_id","condition_id")]
    return sorted(set(spec.get("condition_cols",[])+auto)-set(columns(spec)[:2]))

def label(spec,row):
    x=columns(spec)[0]
    return " | ".join([val(row,x)]+[k+"="+val(row,k) for k in dimensions(spec,row) if k not in spec.get("where",{})])

def expected(spec,records):
    x,g,y=columns(spec)
    groups,cats={},{}
    points={}
    excluded=[]
    for i,row in enumerate(records,1):
        if not selected(spec,row):
            excluded.append(dict(record_id=i,filter_id="where",reason=spec.get("exclude_reason") or "Does not match "+str(spec.get("where"))))
            continue
        name=val(row,g) if g else str(spec.get("series_label") or y)
        if not name or not val(row,x) or any(not val(row,k) for k in dimensions(spec,row)):
            raise ValueError("Missing entity dimension at record "+str(i))
        if spec.get("unit_column") and val(row,spec["unit_column"])!=spec.get("y_unit"):
            raise ValueError("Measurement unit mismatch at record "+str(i))
        cat=label(spec,row)
        a=groups.setdefault(name,len(groups))
        b=cats.setdefault(cat,len(cats))
        key=json.dumps([name,val(row,x),{k:val(row,k) for k in dimensions(spec,row)}],ensure_ascii=False,sort_keys=True)
        ident="measure-%d-%d"%(a,b)
        pt=points.setdefault(ident,dict(key=key,category=cat,series=name,rows=[],values=[],i=a,j=b))
        if pt["key"]!=key:
            raise ValueError("Ambiguous entity label")
        pt["rows"].append(i)
        value=float(row[y])
        if not math.isfinite(value):
            raise ValueError("Nonfinite observation")
        pt["values"].append(value)
    return points,excluded

def stamp(svg,spec,records,calibration):
    points,_=expected(spec,records)
    text=svg.read_text(encoding="utf8")
    text=text.replace("<svg ",'<svg data-axis='+quoteattr(json.dumps(calibration))+' ',1)
    for name,pt in points.items():
        key='id="'+name+'"'
        text=text.replace(key,key+" data-entity="+quoteattr(pt["key"])+" data-unit="+quoteattr(str(spec.get("y_unit") or "")),1)
    svg.write_text(text,encoding="utf8")

def style(n,k,default=""):
    styles=dict(t.strip().split(":",1) for t in n.get("style","").split(";") if ":" in t)
    return styles.get(k,n.get(k,default)).strip().lower()

def inspect_chart(svg,spec,records):
    from matplotlib.colors import to_hex
    from render_data_chart import COLORS
    root=ET.parse(svg).getroot()
    _,_,width,height=map(float,root.get("viewBox").split())
    parent={c:p for p in root.iter() for c in p}
    index={n.get("id"):n for n in root.iter() if n.get("id")}
    points,excluded=expected(spec,records)
    base,unit,origin,step,ymin,ymax=json.loads(root.get("data-axis"))
    expected_keys={p["key"] for p in points.values()}
    visible=set()
    legend=set()
    issues={k:[] for k in ("condition_mismatch","unknown","encoding_mismatch","numeric_mismatch","duplicates","extra_legend","extra_visual")}
    review=["Inspect occlusion, stylesheet effects and text clipping in the rendered preview."]
    for k,count in Counter(n.get("id") for n in root.iter() if n.get("id")).items():
        if count>1:issues["duplicates"].append(k)
    def shown(n):
        while n is not None:
            if style(n,"display")=="none" or style(n,"visibility") in ("hidden","collapse") or any(float(style(n,k,"1"))<=0 for k in ("opacity","fill-opacity")):
                return False
            if n.tag.endswith(("}defs","}clipPath","}mask","}symbol")):return False
            n=parent.get(n)
        return True
    def item(id_,kind):
        node=index.get(id_)
        if node is None:return None
        all_nodes=[e for e in node.iter() if e.tag.endswith("}"+kind)]
        return all_nodes[0] if len(all_nodes)==1 and shown(all_nodes[0]) else None
    def title(id_):
        t=item(id_,"text")
        return "".join(t.itertext()).strip() if t is not None else ""
    def rectangle(id_):
        n=item(id_,"path")
        if n is None:return None
        a=n
        while a is not None:
            if a.get("transform") or style(a,"transform"):
                issues["unknown"].append(id_+" transformed")
                return None
            a=parent.get(a)
        d=n.get("d","")
        nums=re.findall(r"[-+]?(?:\d*\.)?\d+(?:[Ee][-+]?\d+)?",d)
        if len(nums)!=8 or not re.fullmatch(r"M\s*[-+0-9eE. \n\r\t]+(?:L\s*[-+0-9eE. \n\r\t]+){3}[zZ]\s*",d.strip()):
            issues["unknown"].append(id_)
            return None
        u,b,v,b2,v2,t,u2,t2=map(float,nums)
        if not (0<=u<v<=width and 0<=min(t,b)<=max(t,b)<=height and (u,b,v,t)==(u2,b2,v2,t2)):return None
        fill=style(n,"fill")
        if fill in ("none","","transparent"):return None
        return b,t,fill,(u+v)/2
    ids=set(points)
    series={p["i"] for p in points.values()}
    keys={prefix+str(i) for i in series for prefix in ("series-key-","series-name-")}
    ticks={"category-"+str(p["j"]) for p in points.values()}
    for k in index:
        if k.startswith("measure-") and k not in ids:issues["extra_visual"].append(k)
        if k.startswith(("series-key-","series-name-","category-")) and k not in keys|ticks:issues["extra_legend"].append(k)
    for k,p in points.items():
        i,j,key=p["i"],p["j"],p["key"]
        color=to_hex((spec.get("color_map") or {}).get(p["series"],COLORS[i%len(COLORS)]))
        swatch=rectangle("series-key-"+str(i))
        good_tick=title("category-"+str(j))==p["category"]
        if good_tick and ((swatch and swatch[0]!=swatch[1] and swatch[2]==color and title("series-name-"+str(i))==p["series"]) or (len(series)==1 and spec.get("show_legend",True)==False)):
            legend.add(key)
        elif swatch and swatch[2]!=color:
            issues["encoding_mismatch"].append("key "+str(i))
        geom=rectangle(k)
        if not geom:continue
        obj=index[k]
        if obj.get("data-entity")!=key or obj.get("data-unit")!=str(spec.get("y_unit") or ""):
            issues["condition_mismatch"].append(k)
            continue
        b,t,fill,x=geom
        value=math.fsum(p["values"])/len(p["rows"])
        if fill!=color:issues["encoding_mismatch"].append(k)
        center=origin+(j+(i-(len(series)-1)/2)*min(.36,.75/len(series)))*step
        if abs(x-center)>.08:issues["condition_mismatch"].append(k)
        if not math.isclose(b-t,value*unit,abs_tol=0.00001,rel_tol=1e-7) or abs(b-base)>.00001:
            issues["numeric_mismatch"].append(k)
        if min(b,t)<ymin-.001 or max(b,t)>ymax+.001:continue
        if b==t:
            if value!=0:continue
            review.append(k+" is a true zero at the baseline; confirm its label.")
        visible.add(key)
    issues.update(missing_visual=sorted(expected_keys-visible),missing_legend=sorted(expected_keys-legend))
    return dict(verified=not any(issues.values()),entities=points,excluded_records=excluded,review=review,**issues)


def inspect_embedded(path,svg):
    """Compare direct category labels or declared series legends against table-selected bars."""
    from ga_common import read_json,safe_id
    from ga_measurements import prepare
    from render_ga import Drawing,select_font
    spec=prepare(read_json(path),path)
    page=Drawing(spec,select_font(spec,""))
    page.compile()
    root=ET.parse(svg).getroot()
    parents={c:p for p in root.iter() for c in p}
    def shown(n):
        if n is None:return False
        while n is not None:
            if style(n,"visibility") in ("hidden","collapse") or style(n,"display")=="none" or style(n,"opacity")=="0" or style(n,"fill-opacity")=="0":
                return False
            n=parents.get(n)
        return True
    def text(n):return "".join("".join(n.itertext()).split()) if shown(n) else ""
    def compact(s):return "".join(str(s).split())
    idx={n.get("id"):n for n in root.iter() if n.get("id")}
    ref={n.get("id"):n for n in page.root.iter() if n.get("id")}
    errors={k:[] for k in ("missing_visual","extra_visual","missing_legend","extra_legend","condition_mismatch","numeric_mismatch","encoding_mismatch","unknown")}
    palette={}
    for j,item in enumerate(spec.get("legend",[]),1):
        if item.get("kind") in ("series","category","bar"):
            palette[item.get("data_category") or item.get("label")]=(item["label"],"legend-item-"+str(j))
    expected={}
    excluded=[]
    labels=set()
    for i,g in enumerate(spec["embedded_bars"],1):
        if not g.get("table"):continue
        source=g["source_ref"]
        for r in source["location"]["excluded_records"]:
            excluded.append(dict(record_id=r,file=source["file"],reason="Excluded by where",where=source["location"]["where"]))
        prefix="data-"+safe_id(g.get("id") or "bars_"+str(i))+"-bar-"
        for j,row in enumerate(g["items"],1):
            sid=prefix+str(j)
            name=row["label"]
            labels.add(name)
            expected[sid]=dict(label=name,source=row["source_ref"],where=g["table"].get("where",{}))
            node=idx.get(sid)
            category=idx.get(sid+"-category")
            if not shown(node) or style(node,"fill") in ("none","transparent","") or float(node.get("height",0))<=0 or (float(node.get("width",0))<=0 and row["value"]!=0):
                errors["missing_visual"].append(sid)
            elif sid not in ref:
                errors["unknown"].append(sid)
            else:
                baseline=ref[sid]
                if any(node.get(k)!=baseline.get(k) for k in ("x","y","width","height","data-value","transform")) or text(idx.get(sid+"-value"))!=compact("".join(ref[sid+"-value"].itertext())):
                    errors["numeric_mismatch"].append(sid)
                if node.get("data-source-ref")!=baseline.get("data-source-ref") or text(category)!=compact(name):
                    errors["condition_mismatch"].append(sid)
                if style(node,"fill")!=style(baseline,"fill"):
                    errors["encoding_mismatch"].append(sid)
            if name in palette:
                legend_label,lid=palette[name]
                key=idx.get(lid)
                swatch=key.find("{*}rect") if key is not None else None
                if not shown(swatch) or text(key)!=compact(legend_label):
                    errors["missing_legend"].append(sid)
                elif node is not None and style(swatch,"fill")!=style(node,"fill"):
                    errors["encoding_mismatch"].append(lid)
            elif palette or text(category)!=compact(name):
                errors["missing_legend"].append(sid)
        errors["extra_visual"].extend(k for k in idx if k.startswith(prefix) and k[len(prefix):].isdigit() and k not in expected)
    errors["extra_legend"].extend(sorted(set(palette)-labels))
    errors["extra_legend"].extend(k for k in idx if k.startswith("legend-item-") and k not in ref)
    return dict(verified=not any(errors.values()),entities=expected,excluded_records=excluded,
                review=["Check occlusion and grouping in the rendered preview."],**errors)

if __name__=="__main__":
    import argparse
    from ga_common import read_json,report
    from render_data_chart import chart_rows
    ap=argparse.ArgumentParser()
    for key in ("data","chart","svg","out"):ap.add_argument("--"+key,required=True)
    a=ap.parse_args()
    spec=read_json(a.chart)
    result=inspect_chart(a.svg,spec,chart_rows(a.data,spec.get("sheet"))[1])
    report(result,a.out)
    raise SystemExit(int(not result["verified"]))
