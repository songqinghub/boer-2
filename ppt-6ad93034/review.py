"""Local evidence and preview observations. No authoring, scoring or external services."""
import csv
import hashlib
import io
import math
import unicodedata
from decimal import Decimal, InvalidOperation

from pptx.enum.shapes import MSO_SHAPE_TYPE


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bind(spec, base, page):
    """Compare an explicit chart/table to a rectangular UTF-8 CSV. Never transform its data."""
    ref = spec["csv_check"]
    kind = spec["type"]
    if kind not in {"line", "bar", "table", "chart_data", "add_bar", "add_table"}:
        raise ValueError(f"Page {page}: csv_check cannot verify {kind}")
    raw = (base / ref["path"]).read_bytes()
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True))
    if len(rows) < 2 or len(rows[0]) < 2 or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError(f"Page {page}: expected rectangular CSV with header")
    transposed = ref.get("transpose", False)
    if type(transposed) is not bool:
        raise ValueError("transpose must be boolean")
    if transposed:
        rows = list(map(list, zip(*rows)))
    labels, cols = [r[0] for r in rows[1:]], rows[0][1:]

    def compare(i, j, actual, numeric=False):
        value = rows[i][j]
        match = str(actual) == value
        if numeric:
            try:
                number = Decimal(value)
                match = (type(actual) in (int, float) and number.is_finite()
                         and number == Decimal(str(actual)))
            except InvalidOperation:
                match = False
        if not match:
            row, col = (j, i) if transposed else (i, j)
            raise ValueError(f"Page {page} CSV R{row+1}C{col+1} expected {value!r}, got {actual!r}")

    if kind in ("table", "add_table"):
        cells = spec["rows"]
        if len(cells) != len(rows) or any(len(r) != len(rows[0]) for r in cells):
            raise ValueError(f"Page {page}: CSV/table size differs")
        for i, row in enumerate(cells):
            for j, val in enumerate(row):
                compare(i, j, val)
    else:
        for group in [labels, cols]:
            if len(set(group)) != len(group) or not all(s.strip() for s in group):
                raise ValueError(f"Page {page}: blank or duplicate CSV labels")
        if len(spec["categories"]) != len(labels) or len(spec["series"]) != len(cols):
            raise ValueError(f"Page {page}: CSV/chart dimensions differ")
        for i, label in enumerate(spec["categories"], 1):
            compare(i, 0, label)
        for j, series in enumerate(spec["series"], 1):
            compare(0, j, series["name"])
            if len(series["values"]) != len(labels):
                raise ValueError(f"Page {page}: series {j} length differs")
            for i, value in enumerate(series["values"], 1):
                compare(i, j, value, True)
    return dict(page=page, file=ref["path"], sha256=sha(raw), transposed=transposed,
                data_rows=len(labels), data_columns=len(cols), kind=kind)


def regions(slide):
    """Top-level nonempty text and visual objects only. Extents in points."""
    for index, s in enumerate(slide.shapes):
        text = s.has_text_frame and s.text.strip()
        if not (text or s.has_table or s.has_chart or s.shape_type == MSO_SHAPE_TYPE.PICTURE):
            continue
        x, y, w, h = [(v or 0)/12700 for v in (s.left, s.top, s.width, s.height)]
        yield index, s, text, (x, y, w, h)


def layout_flags(slide):
    items = list(regions(slide))
    for idx, s, text, (x, y, w, h) in items:
        if not text:
            continue
        if min(w, h) <= 0:
            yield dict(index=idx, reason="empty_extent")
            continue
        frame = s.text_frame
        inside = w - ((frame.margin_left or 0)+(frame.margin_right or 0))/12700
        if inside > 0:
            height, span, known = 0, 0, True
            for p in frame.paragraphs:
                runs = [r for r in p.runs if r.text]
                if not runs or any(r._r.rPr is None or r.font.size is None for r in runs):
                    known = False
                    continue
                width = sum(r.font.size.pt * sum(1 if unicodedata.east_asian_width(c)
                            in ("W", "F") else .50 for c in r.text) for r in runs)
                span = max(span, width)
                height += math.ceil(width/inside)*max(r.font.size.pt for r in runs)
            if height > h*1.10:
                yield dict(index=idx, reason="text_capacity", estimated_pt=round(height, 1),
                           height_pt=round(h, 1))
            if known and not s.is_placeholder and all(
                    p._p.pPr is None or p._p.pPr.get("algn") is None for p in frame.paragraphs):
                w = min(w, span*1.12 + (frame.margin_left or 0)/12700)
                h = min(h, height*1.35 + (frame.margin_top or 0)/12700)
        for other, _, other_text, (a, b, c, d) in items:
            if other_text or other <= idx:
                continue
            overlap = max(0, min(x+w, a+c)-max(x, a))*max(0, min(y+h, b+d)-max(y, b))
            if overlap/(w*h) >= .08:
                yield dict(index=idx, reason="foreground_visual", other=other,
                           fraction=round(overlap/(w*h), 3))


def compact(text):
    return "".join(unicodedata.normalize("NFC", text).split())


def possible_cover(slide, page, deck_width, deck_height):
    # PDF may retain text behind a later picture, even when the pixels hide it.
    sx, sy = page.rect.width/deck_width, page.rect.height/deck_height
    items = list(regions(slide))
    images = [(k, (x*sx, y*sy, (x+w)*sx, (y+h)*sy))
              for k, s, _, (x,y,w,h) in items if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
    if not images:
        return []
    words = page.get_text("words")
    hits = []
    for index, shape, text, (x,y,w,h) in items:
        if not text:
            continue
        for k, (left,top,right,bottom) in images:
            if k <= index:
                continue
            for a,b,c,d,word,*_ in words:
                cx, cy = (a+c)/2, (b+d)/2
                if (left < cx < right and top < cy < bottom and x*sx <= cx <= (x+w)*sx
                        and word.strip() and word in text and y*sy <= cy):
                    hits.append(dict(index=index, picture=k, sample=word[:24]))
                    break
    return hits


def preview_page(slide, page, png, deck):
    """Check PDF text layer only. A hit does not prove pixel visibility."""
    layer = compact(page.get_text())
    missing = []
    for index, s, text, _ in regions(slide):
        if text:
            for paragraph in s.text_frame.paragraphs:
                key = compact(paragraph.text)
                if key and key not in layer:
                    missing.append(dict(index=index, tail=paragraph.text[-36:]))
                    break
        if s.has_table:
            for i, row in enumerate(s.table.rows):
                for j, cell in enumerate(row.cells):
                    key = compact(cell.text)
                    if key and key not in layer:
                        missing.append(dict(index=index, cell=[i, j], tail=cell.text[-36:]))
    return dict(page=page.number+1, png=png.name, png_sha256=sha(png.read_bytes()),
                layout=list(layout_flags(slide)), text_layer=bool(layer),
                possible_cover=possible_cover(slide, page, deck.slide_width/12700,
                                               deck.slide_height/12700),
                missing_count=len(missing), missing=missing[:6])
