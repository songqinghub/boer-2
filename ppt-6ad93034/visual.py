"""Inspect Office output. Heuristics identify review targets, not proof of occlusion."""
import re
import unicodedata
from pathlib import Path
from pptx import Presentation
from PIL import Image, ImageStat
import evidence as ev

def compact(s):
    return "".join(unicodedata.normalize("NFKC",str(s)).lower().split()).replace("−","-")

def inspect(deck,report):
    import pymupdf as mu
    doc=Presentation(str(deck))
    pdf=Path(report["pdf"])
    if report["presentation_sha256"]!=ev.sha(deck) or report["artifact_sha256"][pdf.name]!=ev.sha(pdf):
        raise ValueError("stale PDF")
    rows=[]
    with mu.open(pdf) as pages:
        if len(pages)!=len(doc.slides) or len(report["pngs"])!=len(pages): raise ValueError("preview count")
        for n,(slide,page,img) in enumerate(zip(doc.slides,pages,report["pngs"]),1):
            if ev.sha(img)!=report["artifact_sha256"][Path(img).name]:raise ValueError("stale image")
            findings=[]; risks=[]
            def add(code,text=""):
                findings.append(dict(code=code,detail=str(text)[:125]))
            try:
                lines=[line for b in page.get_text("dict",flags=mu.TEXTFLAGS_DICT & ~mu.TEXT_PRESERVE_IMAGES)["blocks"] for line in b.get("lines",[])]
                text=compact(page.get_text())
            except Exception:
                lines=[];text=""
            inv=ev.inventory(slide)
            body=[v for v in inv["narrative"] if v.strip()]
            body.extend(cell for t in inv["table"] for row in t for cell in row if cell.strip())
            expected_fonts=set();pictures=0;boxes=[]
            for shape in ev.walk_shapes(slide.shapes):
                if shape.shape_type==13:pictures+=1
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs:
                        expected_fonts.update(r.font.name for r in p.runs if r.font.name and not r.font.name.startswith("+"))
                    if shape.text.strip() and shape.left is not None: boxes.append(shape.left)
            if len(set(boxes))>=2:risks.append("multiple alignments")
            if pictures>1:risks.append("multiple figures")
            if inv["chart"]:risks.append("chart")
            if inv["table"]:risks.append("table")
            if len("".join(body))>440:risks.append("dense")
            if body and len(body[0])>55:risks.append("long title")
            if re.search(r"[\u3400-\u9fff]","".join(body)) and re.search("[a-zA-Z]","".join(body)):risks.append("mixed scripts")
            if re.search(r"[⁰-₉²³^∑∫]","".join(body)):risks.append("formula")
            if len(text)<4 or "\ufffd" in text:add("manual_text_layer")
            else:
                for s in body:
                    v=compact(s)
                    if len(v)>3 and v not in text:
                        add("missing_tail" if v[-min(14,len(v)):] not in text else "text_difference",s[-85:])
                    for token in re.findall(r"(?<!\w)[−+-]?\d+(?:\.\d+)?\s*(?:[a-zA-Zµμ%°]+)?",s):
                        if compact(token) not in text:add("number_or_unit",token)
                areas=[]
                for shape in ev.walk_shapes(slide.shapes):
                    if not shape.has_chart:continue
                    try:
                        sx=page.rect.width/doc.slide_width
                        sy=page.rect.height/doc.slide_height
                        rect=mu.Rect(shape.left*sx,shape.top*sy,(shape.left+shape.width)*sx,(shape.top+shape.height)*sy)
                        areas.append(compact(page.get_text("text",clip=rect+(-3,-3,3,3))))
                    except Exception:areas.append("")
                for ch,local in zip(inv["chart"],areas):
                    if not local:
                        add("manual_chart_layer")
                        continue
                    series=ch.get("values",{})
                    if len(series)>2 or sum(map(len,series.values()))>8:risks.append("many labels")
                    labels=set(k for pts in series.values() for k in pts)
                    if len(series)>1:labels.update(series)
                    if ch.get("axis"):labels.add(ch["axis"])
                    for k in sorted(labels):
                        if compact(k) not in local:add("chart_label",k)
            fonts=[];families=set()
            try:
                for f in page.get_fonts(full=True):
                    name=f[3].split("+")[-1];families.add(compact(name))
                    embedded=bool(f[0] and f[1] not in ("","n/a"))
                    fonts.append([name,embedded])
                    if not embedded:add("font_embedding_unknown",name)
                for name in expected_fonts:
                    if not any(compact(name) in f for f in families):add("possible_font_substitution",name)
            except Exception:add("font_inventory_unavailable")
            rects=[];small=0
            for line in lines:
                r=mu.Rect(line["bbox"]);spans=line["spans"]
                if not spans or not "".join(s["text"] for s in spans).strip():continue
                if not (page.rect+(-2,-2,2,2)).contains(r):add("edge",r)
                if min(s["size"] for s in spans)<10:small+=1
                for prev in rects[-24:]:
                    overlap=(r & prev).get_area()/max(1,min(r.get_area(),prev.get_area()))
                    if overlap>.48:add("possible_overlap",r)
                    elif overlap>.24 and abs(prev.y0-r.y0)>1:add("tight_spacing",r)
                rects.append(r)
            if small>=4:add("small_text_lines",small)
            with Image.open(img) as im:
                size=im.size
                gray=im.convert("L");gray.thumbnail((300,200))
                if ImageStat.Stat(gray).stddev[0]<3:add("low_contrast_or_blank")
                if abs(size[0]/size[1]-page.rect.width/page.rect.height)>.02:add("aspect_ratio")
            rows.append(dict(page=n,png_sha256=ev.sha(img),size_pt=list(page.rect),png_size=size,fonts=fonts,line_count=len(rects),
                             risks=risks,findings=findings,priority=len(findings)*10+len(risks)))
    return dict(deck_sha256=ev.sha(deck),pdf_sha256=ev.sha(pdf),pages=rows,
                inspect_first=[p["page"] for p in sorted(rows,key=lambda p:-p["priority"])])
