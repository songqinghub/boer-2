"""Read-only presentation geometry and typography checks."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER


def check(path, dest):
    dest.mkdir(parents=True, exist_ok=True)
    doc = Presentation(path)
    width, height = doc.slide_width, doc.slide_height
    hard, warnings, pages = [], [], []
    numbered = 0
    count = len(doc.slides)
    if not count:
        hard.append("No slides")
    for n, slide in enumerate(doc.slides, 1):
        overflow, pictures, sizes = [], [], []
        title = number = False
        texts = 0
        for s in slide.shapes:
            x, y, w, h = s.left or 0, s.top or 0, s.width or 0, s.height or 0
            if max(-x, -y, x+w-width, y+h-height) > 9525:
                overflow.append(s.name)
            if s.is_placeholder:
                try:
                    if s.placeholder_format.type in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
                        title = True
                except (KeyError, ValueError):
                    pass
            if s.has_text_frame and (text := s.text.strip()):
                texts += 1
                number |= text.isdigit() and len(text) <= 3
                sizes.extend((r.font.size.pt, s.name) for p in s.text_frame.paragraphs
                             for r in p.runs if r.font.size is not None)
            if s.shape_type == MSO_SHAPE_TYPE.PICTURE and h:
                try:
                    px, py = s.image.size
                    if not px or not py:
                        continue
                    ratio = px / py
                    delta = abs(w / h - ratio) / ratio
                except (AttributeError, ValueError):
                    continue
                pictures.append(dict(name=s.name, distortion=round(delta, 4)))
                if delta > .05:
                    hard.append(f"Page {n}: {s.name} distortion {delta:.1%}")
        minimum, name = min(sizes, default=(None, None))
        if overflow:
            hard.append(f"Page {n}: overflow {len(overflow)}: {', '.join(overflow[:4])}")
        if minimum is not None and minimum < 8:
            hard.append(f"Page {n}: {name} small type {minimum} pt")
        if not title:
            warnings.append(f"Page {n}: missing title placeholder")
        numbered += number
        pages.append(dict(page=n, shapes=len(slide.shapes), text_runs=texts,
                          min_pt=minimum, title_slot=title, overflow=overflow, pictures=pictures))
    if count >= 3 and numbered < count - 1:
        warnings.append(f"Possible missing page numbers: {numbered}/{count}")
    return dict(deck=str(path), checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                slides=count, size_inch=[round(v/914400, 2) for v in (width, height)],
                masters=len(doc.slide_masters), layout_count=sum(len(m.slide_layouts) for m in doc.slide_masters),
                page_number_slides=numbered, hard_defects=hard, warnings=warnings, ok=not hard, pages=pages)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("deck", type=Path)
    parser.add_argument("report_dir", type=Path)
    args = parser.parse_args()
    result = check(args.deck, args.report_dir)
    (args.report_dir / "deck-audit.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: len(result[k]) if isinstance(result[k], list) else result[k]
                      for k in ("ok", "slides", "hard_defects", "warnings")}))
    raise SystemExit(0 if result["ok"] else 1)
