"""Conservative geometry and object audit, independent of SVG serialization."""
from collections import Counter
from pathlib import Path
import re,math
from xml.etree import ElementTree as ET
from PIL import Image
import fitz
from ga_common import svg_length

def own(node):
    # Stop at the next independently editable object, including for ancestors.
    return (node.tag,tuple(sorted(node.attrib.items())),(node.text or "").strip(),
            tuple((own(c),(c.tail or "").strip()) for c in node if not c.get("id")))

def changes(before,after,allowed):
    def indexed(tree):
        return {n.get("id"):own(n) for n in tree.iter() if n.get("id")}
    a,b=indexed(before),indexed(after)
    return sorted(k for k in (set(a)|set(b))-set(allowed) if a.get(k)!=b.get(k))

def canvas(root):
    if root.get("viewBox"):
        return tuple(map(float,re.split(r"[\s,]+",root.get("viewBox").strip())))
    return 0,0,svg_length(root.get("width","")) or 300,svg_length(root.get("height","")) or 150

def geometry(root):
    errors=[]
    review=set()
    ids=Counter(n.get("id") for n in root.iter() if n.get("id"))
    errors.extend("Duplicate ID "+k for k,count in ids.items() if count>1)
    x,y,w,h=canvas(root)
    if w<=0 or h<=0 or not all(map(math.isfinite,(x,y,w,h))):raise ValueError("Invalid viewBox")
    parents={c:n for n in root.iter() for c in n}
    fonts=set()
    for node in root.iter():
        tag=node.tag.split("}")[-1]
        if node.get("font-family"):fonts.add(node.get("font-family"))
        if tag not in ("line","rect","ellipse","circle","text","path","polyline"):continue
        current=node
        while current is not None:
            if current.tag.endswith(("}defs","}marker","}clipPath","}symbol")):break
            if current.get("transform"):
                review.add("Inspect transformed text/objects in the exported preview.")
                break
            current=parents.get(current)
        if current is not None:continue
        def num(k,d=0):return float(node.get(k,d))
        key=node.get("id",tag)
        try:
            if tag=="line":points=[(num("x1"),num("y1")),(num("x2"),num("y2"))]
            elif tag=="rect":
                a,b=num("x"),num("y")
                if min(num("width"),num("height"))<0:errors.append("Invalid rectangle "+key)
                points=[(a,b),(a+num("width"),b+num("height"))]
            elif tag in ("ellipse","circle"):
                rx,ry=num("rx",num("r")),num("ry",num("r"))
                if min(rx,ry)<0:errors.append("Invalid radius "+key)
                points=[(num("cx")+s*rx,num("cy")+s*ry) for s in (-1,1)]
            elif tag=="text":
                a,b=num("x"),num("y")
                points=[(a,b)]
                size=num("font-size",12)
                lines=[node.text or ""]+[n.text or "" for n in node]
                wide=max(sum(1 if ord(c)>255 else .54 for c in t) for t in lines)*size
                start=a-wide*{"middle":.5,"end":1}.get(node.get("text-anchor"),0)
                if start<x-1 or start+wide>x+w+1 or b-size*.8<y or b+size*.2>y+h:
                    review.add("Possible text clipping: "+key)
            else:
                d=node.get("d") or node.get("points","")
                if tag=="path" and (not d.startswith("M") or re.search(r"[a-df-zZ]",d)):
                    review.add("Check curved, closed or relative paths visually.")
                    continue
                coords=list(map(float,re.findall(r"[-+]?(?:\d*\.)?\d+(?:[eE][-+]?\d+)?",d)))
                if len(coords)<4 or len(coords)%2:continue
                points=[coords[:2],coords[-2:]]
            if any(not (x-1<=a<=x+w+1 and y-1<=b<=y+h+1) for a,b in points):
                errors.append("Outside viewBox: "+key)
        except ValueError:
            review.add("Review non-numeric SVG units manually.")
    if not fonts:review.add("Confirm font availability from CSS or inherited styles.")
    return errors,sorted(review),sorted(fonts)

def inspect(svg,original=None,ops=None):
    root=ET.parse(svg).getroot()
    errors,review,fonts=geometry(root)
    protected=None
    if original:
        items=ops if isinstance(ops,list) else ops["operations"]
        allowed=set(ops.get("allowed_ids",[])) if isinstance(ops,dict) else set()
        allowed.update(op.get("target_id") or op.get("id") for op in items)
        protected=changes(ET.parse(original).getroot(),root,allowed)
        if protected:
            if all(op.get("target_id") for op in items) or isinstance(ops,dict) and "allowed_ids" in ops:
                errors.append("Unexpected edits: "+str(protected))
            else:review.append("Declare allowed_ids to resolve edits: "+str(protected))
    dims={}
    for ext in ("svg","pdf","png"):
        p=svg.with_suffix("."+ext)
        if not p.exists() or p.stat().st_size<40:errors.append("Missing/truncated "+ext)
    _,_,w,h=canvas(root)
    expected=[svg_length(root.get(k,"")) for k in ("width","height")]
    ratio=expected[0]/expected[1] if all(expected) else w/h
    try:
        with Image.open(svg.with_suffix(".png")) as im:
            im.load()
            dims["png"]=list(im.size)
        with fitz.open(svg.with_suffix(".pdf")) as doc:
            if len(doc)!=1:errors.append("Expected one PDF page")
            page=doc[0]
            dims["pdf"]=[page.rect.width,page.rect.height]
            for block in page.get_text("blocks"):
                if block[0]<-1 or block[1]<-1 or block[2]>page.rect.width+1 or block[3]>page.rect.height+1:
                    review.append("PDF text reaches outside page")
        for ext,(a,b) in dims.items():
            if not math.isclose(a/b,ratio,rel_tol=.02):errors.append("Aspect mismatch "+ext)
    except Exception as exc:
        errors.append("Cannot inspect export: "+str(exc))
    return dict(errors=errors,review=review,non_target_changes=protected,dimensions=dims,font_families=fonts)
