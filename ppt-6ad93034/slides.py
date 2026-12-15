"""Execute explicit presentation instructions. No content inference."""
import argparse
import sys
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from copy import deepcopy

from PIL import Image
import review
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches, Pt

U = 914400


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def bounds(shape, places):
    return [round((getattr(shape, k) or 0) / U, places)
            for k in ("left", "top", "width", "height")]


def chart_info(chart, result):
    result["categories"] = [c.label for c in chart.plots[0].categories]
    result["series"] = []
    for item in chart.series:
        result["series"].append(dict(name=item.name, values=list(item.values)))


def objects(shapes):
    for i, s in enumerate(shapes):
        obj = dict(index=i, name=s.name, type=str(s.shape_type), box=bounds(s, 3))
        if s.has_text_frame:
            obj.update(text=s.text, runs=[
                dict(text=r.text, font=r.font.name,
                     size=None if r.font.size is None else r.font.size.pt, bold=r.font.bold)
                for p in s.text_frame.paragraphs for r in p.runs])
        if s.has_table:
            obj["rows"] = [[c.text for c in row.cells] for row in s.table.rows]
        if s.has_chart:
            obj["chart_type"] = str(s.chart.chart_type)
            try:
                chart_info(s.chart, obj)
            except (AttributeError, IndexError, TypeError) as exc:
                obj["chart_data"] = f"unreadable: {exc}"
        if s.shape_type == MSO_SHAPE_TYPE.GROUP:
            obj["children"] = list(objects(s.shapes))
        yield obj


def inspect(source, report):
    doc = Presentation(source)
    layouts = [dict(index=i, name=l.name, placeholders=[
        dict(idx=p.placeholder_format.idx, name=p.name,
             type=str(p.placeholder_format.type), box=bounds(p, 2))
        for p in l.placeholders]) for i, l in enumerate(doc.slide_layouts)]
    pages = []
    for n, s in enumerate(doc.slides, 1):
        tf = s.notes_slide.notes_text_frame if s.has_notes_slide else None
        pages.append(dict(page=n, layout=s.slide_layout.name, notes=tf.text if tf else "",
                          shapes=list(objects(s.shapes))))
    write(report, dict(source_sha256=digest(source),
                       slide_size_inches=[doc.slide_width/U, doc.slide_height/U],
                       masters=len(doc.slide_masters), layouts=layouts, slides=pages))
    return dict(layouts=len(layouts), slides=len(pages))


def render(source, dest):
    source, dest = source.resolve(), dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    pdf = dest / (source.stem + ".pdf")
    original = digest(source)
    prior = pdf.stat() if pdf.exists() else None
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office:
        profile = (dest / ".lo-profile").as_uri()
        subprocess.run([office, "-env:UserInstallation=" + profile, "--headless",
                        "--convert-to", "pdf", "--outdir", str(dest), str(source)],
                       check=True, timeout=180)
    elif os.name == "nt":
        script = """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject PowerPoint.Application
$doc = $null
try {
    $doc = $app.Presentations.Open($env:SLIDE_SOURCE, $true, $false, $false)
    $doc.SaveAs($env:SLIDE_PDF, 32)
} finally {
    if ($doc) { $doc.Close() }
    if ($app.Presentations.Count -eq 0) { $app.Quit() }
}
"""
        subprocess.run(["powershell", "-NoProfile", "-Command", script],
                       env=dict(os.environ, SLIDE_SOURCE=str(source), SLIDE_PDF=str(pdf)),
                       check=True, timeout=180)
    else:
        raise RuntimeError("No local PDF renderer")
    if not pdf.is_file():
        raise FileNotFoundError(pdf)
    if prior and (prior.st_mtime_ns, prior.st_size, prior.st_ino) == (
            pdf.stat().st_mtime_ns, pdf.stat().st_size, pdf.stat().st_ino):
        raise RuntimeError("PDF unchanged from previous run. Use a fresh preview directory.")
    if original != digest(source):
        raise RuntimeError("Input changed during render")
    report = dict(deck_sha256=original, pdf_sha256=digest(pdf), pages=[], page_count_checked=False)
    try:
        import fitz
        with fitz.open(pdf) as pages:
            deck = Presentation(source)
            count = len(deck.slides)
            if len(pages) != count:
                raise ValueError(f"PDF pages {len(pages)} != PPTX slides {count}")
            for n, page in enumerate(pages, 1):
                png = dest / f"slide-{n:02}.png"
                page.get_pixmap(matrix=fitz.Matrix(1.4, 1.4), alpha=False).save(str(png))
                report["pages"].append(review.preview_page(deck.slides[n-1], page, png, deck))
            report["page_count_checked"] = True
    except ImportError:
        report["pages"] = []
    write(dest / "render-review.json", report)
    attention = [p["page"] for p in report["pages"] if p["layout"] or p["missing_count"] or p["possible_cover"]]
    if attention:
        print(f"Review pages {attention} in render-review.json", file=sys.stderr)
    return dict(status="rendered", pdf=str(pdf))


def choose(layouts, page):
    if "layout_index" in page:
        return layouts[int(page["layout_index"])]
    if page.get("role", "body").lower() in ("cover", "title"):
        words = ("title", "cover")
    elif page.get("visual"):
        words = ("two content", "picture")
    else:
        words = ("title and content", "content")
    for word in (*words, "blank"):
        for layout in layouts:
            if word in layout.name.lower():
                return layout
    return layouts[-1]


def slot(slide, *types):
    return max((s for s in slide.placeholders
                if any(t in str(s.placeholder_format.type) for t in types)),
               key=lambda s: (s.width or 0)*(s.height or 0), default=None)


def put(tf, text, size=None, bold=None):
    first = tf.paragraphs[0]
    props = deepcopy(first._p.pPr)
    style = deepcopy(first.runs[0]._r.rPr) if first.runs else None
    tf.clear()
    tf.word_wrap = True
    for i, line in enumerate(text.split("\n")):
        p = tf.add_paragraph() if i else tf.paragraphs[0]
        if i and props is not None:
            p._p.insert(0, deepcopy(props))
        run = p.add_run()
        if style is not None:
            run._r.insert(0, deepcopy(style))
        run.text = line
        if size is not None:
            run.font.size = Pt(size)
        if bold is not None:
            run.font.bold = bold


def rect(box):
    x, y, w, h = map(Inches, box)
    if min(x, y) < 0 or min(w, h) <= 0:
        raise ValueError(f"Invalid box {box}")
    return x, y, w, h


def dataset(spec):
    data = CategoryChartData()
    data.categories = spec["categories"]
    for item in spec["series"]:
        data.add_series(item["name"], item["values"])
    return data


def draw(shapes, kind, spec, box, base=None):
    x, y, w, h = rect(box)
    if kind == "image":
        image = base / spec["path"]
        with Image.open(image) as im:
            ratio = im.width / im.height
        if w / h > ratio:
            x += int((w - h * ratio) / 2)
            w = int(h * ratio)
        else:
            y += int((h - w / ratio) / 2)
            h = int(w / ratio)
        shapes.add_picture(str(image), x, y, w, h)
    elif kind == "table":
        rows = spec["rows"]
        table = shapes.add_table(len(rows), max(map(len, rows)), x, y, w, h).table
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                put(table.cell(i, j).text_frame, str(value), 13 if i else 15, i == 0)
    elif kind in ("bar", "line"):
        chart_type = XL_CHART_TYPE.COLUMN_CLUSTERED if kind == "bar" else XL_CHART_TYPE.LINE_MARKERS
        chart = shapes.add_chart(chart_type, x, y, w, h, dataset(spec)).chart
        chart.has_legend = len(spec["series"]) > 1
        if chart.has_legend:
            chart.legend.include_in_layout = False
        chart.value_axis.has_major_gridlines = True
    else:
        raise ValueError(f"Unsupported visual {kind}")


def fill(slide, spec, W, H, themed, base):
    shapes = slide.shapes
    title = spec["title"]
    header = slot(slide, "TITLE", "CENTER_TITLE")
    if header is not None and themed:
        put(header.text_frame, title)
    else:
        if header is None:
            header = shapes.add_textbox(*rect([.55, .3, W-1.1, .75]))
        put(header.text_frame, title, 26 if len(title) < 48 else 22, True)
    body = spec.get("body", "")
    if isinstance(body, list):
        body = "\n".join(map(str, body))
    visual = spec.get("visual")
    if body:
        cover = spec.get("role") in ("cover", "title")
        b = slot(slide, "SUBTITLE") if cover else slot(slide, "BODY", "OBJECT", "CONTENT", "TEXT")
        reused = b is not None and b._element is not header._element
        if not reused:
            b = shapes.add_textbox(*rect([.65, 1.45, (.42 if visual else .85)*W, H-2]))
        elif visual and b.width/U > .58*W:
            b.width = Inches(.42*W)
        area = (b.width or 0)/U * ((b.height or 0)/U)
        size = None if themed and reused else max(15, min(22, int(16 + area/7 - len(body)/95)))
        put(b.text_frame, body, size)
    if visual:
        box = visual.get("box") or ([.5*W, 1.45, .43*W, H-2.25] if body
                                    else [.85, 1.35, W-1.7, H-2.1])
        draw(shapes, visual["type"], visual, box, base)
        if visual.get("caption"):
            x, y, w, h = box
            cap = shapes.add_textbox(*rect([x, y+h+.04, w, .35]))
            put(cap.text_frame, visual["caption"], 10)
    notes, refs = spec.get("notes"), spec.get("evidence")
    if notes or refs:
        parts = [notes, "Sources: " + ", ".join(refs) if refs else None,
                 "Transition: " + spec["transition"] if spec.get("transition") else None]
        slide.notes_slide.notes_text_frame.text = "\n".join(filter(None, parts))


def save(doc, output, report, key):
    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output)
    report[key] = digest(output)
    write(Path(str(output) + ".report.json"), report)


def build(plan, output, template=None):
    job = read(plan)
    pages = job["slides"]
    if not pages or (job.get("required_slides") and job["required_slides"] != len(pages)):
        raise ValueError("Empty slides or slide count mismatch")
    doc = Presentation(template)
    if template:
        ids = doc.slides._sldIdLst
        for entry in list(ids):
            doc.part.drop_rel(entry.rId)
            ids.remove(entry)
    else:
        doc.slide_width, doc.slide_height = Inches(13.333), Inches(7.5)
    log, bindings, alerts = [], [], []
    for n, page in enumerate(pages, 1):
        visual = page.get("visual") or {}
        if "csv_check" in visual:
            bindings.append(review.bind(visual, plan.parent, n))
        layout = choose(doc.slide_layouts, page)
        slide = doc.slides.add_slide(layout)
        fill(slide, page, doc.slide_width/U, doc.slide_height/U, template is not None, plan.parent)
        for flag in review.layout_flags(slide):
            alerts.append(dict(page=n, **flag))
        log.append(dict(page=n, role=page.get("role"), title=page["title"],
                        layout=layout.name, evidence=page.get("evidence", []),
                        seconds=page.get("seconds"), visual_type=(page.get("visual") or {}).get("type")))
    if alerts:
        print(f"Check layout on pages {sorted({a['page'] for a in alerts})} in build report",
              file=sys.stderr)
    save(doc, output, dict(plan_sha256=digest(plan),
                           template_sha256=digest(template) if template else None,
                           pages=log, csv_checks=bindings, layout_review=alerts), "deck_sha256")
    return dict(status="built", slides=len(log), output=str(output))


def unique(items, label):
    if len(items) != 1:
        raise ValueError(f"Expected exactly one {label}, got {len(items)}")
    return items[0]


def patch(tf, old, new):
    if not old:
        raise ValueError("Empty before")
    hits = []
    for para in tf.paragraphs:
        text = "".join(r.text for r in para.runs)
        if old in text:
            hits.append((para, text))
    para, text = unique(hits, "matching paragraph")
    if text.count(old) != 1:
        raise ValueError("Repeated text within paragraph")
    left = text.index(old)
    right = left + len(old)
    pos = 0
    for run in para.runs:
        part = run.text
        end = pos + len(part)
        if part and pos < right and end > left:
            prefix = part[:left-pos] + new if pos <= left else ""
            run.text = prefix + part[right-pos:]
        pos = end


def edit(slide, action):
    kind = action["type"]
    if kind == "notes":
        frame = slide.notes_slide.notes_text_frame
        old = action.get("before")
        if old and old not in frame.text:
            raise ValueError("Stale notes")
        frame.text = frame.text.replace(old, action["after"]) if old else action["after"]
        return
    if kind in ("add_table", "add_bar"):
        draw(slide.shapes, kind[4:], action, action.get("box", [7, 1.6, 5, 4.5]))
        return
    targets = [s for i, s in enumerate(slide.shapes) if action.get("shape_index", i) == i]
    if kind == "replace_text":
        target = unique([s for s in targets if s.has_text_frame and action["before"] in s.text],
                        "text shape")
        patch(target.text_frame, action["before"], action["after"])
    elif kind == "table_cell":
        table = unique([s for s in targets if s.has_table], "table").table
        cell = table.cell(action["row"], action["column"])
        if cell.text != action["before"]:
            raise ValueError("Stale cell")
        patch(cell.text_frame, action["before"], action["after"])
    elif kind == "chart_data":
        chart = unique([s for s in targets if s.has_chart], "chart").chart
        snapshot = {}
        chart_info(chart, snapshot)
        if snapshot != dict(categories=action["before_categories"], series=action["before_series"]):
            raise ValueError("Stale chart snapshot")
        if len(action["series"]) != len(snapshot["series"]):
            raise ValueError("Cannot change series count")
        chart.replace_data(dataset(action))
    else:
        raise ValueError(f"Unsupported action {kind}")


def revise(source, edits, output):
    if source.resolve() == output.resolve() or (output.exists() and source.samefile(output)):
        raise ValueError("Start and destination must differ")
    doc = Presentation(source)
    actions = read(edits)
    if not isinstance(actions, list):
        raise TypeError("Expected an array of edits")
    changes, bindings = [], []
    for step, action in enumerate(actions, 1):
        page = action["page"]
        if not isinstance(page, int) or not 1 <= page <= len(doc.slides):
            raise ValueError(f"Invalid page {page}")
        try:
            if "csv_check" in action:
                bindings.append(dict(step=step, **review.bind(action, edits.parent, page)))
            edit(doc.slides[page-1], action)
        except Exception as error:
            raise ValueError(f"Edit {step}, page {page}: {error}") from error
        changes.append(dict(page=page, type=action["type"], evidence=action.get("evidence")))
    save(doc, output, dict(start_sha256=digest(source), edits_sha256=digest(edits),
                           changes=changes, slide_count=len(doc.slides),
                           **({"csv_checks": bindings} if bindings else {})), "updated_sha256")
    return dict(status="revised", changes=len(changes), output=str(output))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    commands = parser.add_subparsers(required=True)
    for name, fields in (("inspect", "source report"), ("build", "plan output"),
                         ("revise", "source edits output"), ("render", "source dest")):
        p = commands.add_parser(name, allow_abbrev=False)
        for field in fields.split():
            p.add_argument(field, type=Path)
        if name == "build":
            p.add_argument("--template", type=Path)
        p.set_defaults(operation=name)
    params = vars(parser.parse_args())
    action = globals()[params.pop("operation")]
    print(json.dumps(action(**params), ensure_ascii=False))


if __name__ == "__main__":
    main()
