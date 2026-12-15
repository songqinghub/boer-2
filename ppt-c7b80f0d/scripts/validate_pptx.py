#!/usr/bin/env python3
"""Check slide count, slide contents, small type and notes against the case and result."""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def load_json(path: str | None) -> dict | None:
    if not path:
        return None
    source = Path(path)
    if not source.exists():
        print(f"[FAIL] 文件不存在: {path}")
        sys.exit(2)
    try:
        return json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as problem:
        print(f"[FAIL] JSON 解析失败: {path}: {problem}")
        sys.exit(2)


def _slide_record(slide, number):
    contents = []
    smallest = None
    picture = table = False
    for shape in slide.shapes:
        if shape.shape_type == 13:
            picture = True
        if shape.has_table:
            table = True
        if not shape.has_text_frame:
            continue
        body = shape.text_frame.text.strip()
        if body:
            contents.append(body)
        for paragraph in shape.text_frame.paragraphs:
            for run in paragraph.runs:
                if run.font.size is not None:
                    size = round(run.font.size.pt, 1)
                    if smallest is None or size < smallest:
                        smallest = size
    notes = bool(slide.has_notes_slide and slide.notes_slide.notes_text_frame
                 and slide.notes_slide.notes_text_frame.text.strip())
    return dict(index=number, full_text="\n".join(contents), char_count=sum(map(len, contents)),
                min_font_pt=smallest, has_picture=picture, has_table=table, has_notes=notes)


def _text_items(root):
    return [element.text for element in root.iterfind(".//" + _A + "t") if element.text and element.text.strip()]


def _part_number(path):
    digits = "".join(c for c in Path(path).stem if c.isdigit())
    return int(digits or "0")


def _read_archive(pptx_path):
    pages = []
    with zipfile.ZipFile(pptx_path) as package:
        members = package.namelist()
        parts = (path for path in members if path.startswith("ppt/slides/slide") and path.endswith(".xml"))
        for number, path in enumerate(sorted(parts, key=_part_number), start=1):
            root = ET.fromstring(package.read(path))
            text = "\n".join(_text_items(root))
            notes_path = f"ppt/notesSlides/notesSlide{number}.xml"
            notes = bool(_text_items(ET.fromstring(package.read(notes_path)))) if notes_path in members else False
            pages.append(dict(index=number, full_text=text, char_count=len(text), min_font_pt=None,
                              has_picture=root.find(".//" + _P + "pic") is not None,
                              has_table=root.find(".//" + _A + "tbl") is not None, has_notes=notes))
    return pages


def inspect_pptx_slides(pptx_path: Path) -> list[dict]:
    try:
        from pptx import Presentation

        deck = Presentation(str(pptx_path))
        return [_slide_record(slide, number) for number, slide in enumerate(deck.slides, start=1)]
    except ImportError:
        return _read_archive(pptx_path)


def _check(pages, result, case):
    problems, advisories = [], []
    count = len(pages)
    if not count:
        problems.append("deck.pptx 不包含任何幻灯片")
    payload = result.get("result") if isinstance(result, dict) else None
    maximum = case.get("max_slides") if isinstance(case, dict) else None
    if not isinstance(maximum, int) and isinstance(payload, dict):
        maximum = payload.get("max_slides")
    if isinstance(maximum, int) and count > maximum:
        problems.append(f"deck.pptx 实际页数 ({count}) 超出 max_slides={maximum}")
    declared = payload.get("slides") if isinstance(payload, dict) else None
    if isinstance(declared, list) and len(declared) != count:
        problems.append(f"deck.pptx 实际页数 ({count}) 与 result.json.slides ({len(declared)}) 不一致")
    for page in pages:
        label = f"第 {page['index']} 页"
        length = page["char_count"]
        if length == 0 and not page["has_picture"] and not page["has_table"]:
            problems.append(label + "为空白页（无文本、图片或表格）")
        if length > 420:
            advisories.append(label + f"字符数高达 {length}，存在文本密集/溢出风险")
        size = page["min_font_pt"]
        if size is not None and size < 10.0:
            advisories.append(label + f"检测到过小字号 ({size} pt)，可能影响可读性")
        if not page["has_notes"]:
            advisories.append(label + "未检测到演讲备注 (notes_slide)")
    for level, messages in (("FAIL", problems), ("WARN", advisories)):
        for message in messages:
            print(f"[{level}] {message}")
    if problems:
        print(f"\n校验失败: {len(problems)} 个错误, {len(advisories)} 个警告")
        return 1
    print(f"[PASS] deck.pptx 校验通过：共 {count} 页（{len(advisories)} 个警告）")
    return 0


def audit(path,doc,case,root,md):
    from pptx import Presentation
    from deck_ir import unique,fresh,markdown,need,inside
    from build_deck import inventory,record,diff
    from template_geometry import box
    prs=Presentation(str(path))
    pages=doc['result']['slides']
    issues=[]
    need(len(prs.slides)==len(pages),'page count')
    need(md.read_text(encoding='utf8')==markdown(pages),'changed script')
    prev=Presentation(str(inside(root,doc['starter']))) if doc.get('starter') else None
    ev=unique(doc['evidence'],'evidence_id')
    for p,sl in zip(pages,prs.slides):
        sid=p['slide_id']
        fresh(p,ev)
        if prev:
            original=prev.slides[p['sequence']-1]
            need(original.slide_id==sl.slide_id==p['original_id'],'page identity')
            diff(inventory(original),inventory(sl),[] if p.get('locked') else p.get('allow',[]))
        shapes={sid+'/'+str(s.shape_id):record(s) for s in sl.shapes}
        need(shapes==p['object_map'],'object map '+sid)
        notes=inventory(sl)['notes']
        need(notes==p['speaker_notes'],'notes '+sid)
        texts=[s.text for s in sl.shapes if s.has_text_frame]
        need(p['title'] in texts and p['claim']==p['title'],'title '+sid)
        for text in p['key_points']:need(any(text in t for t in texts),'body '+sid)
        for a in p['assets']:
            if a['kind'] in ('image','crop'):
                need(any(x.get('image')==a['sha256'] for x in shapes.values()),'picture '+sid)
            elif a['kind']=='table':
                need(any(x.get('cells')==[[str(v) for v in row] for row in a['rows']] for x in shapes.values()),'table '+sid)
            else:
                need(any([list(series.values) for series in s.chart.series]==[list(map(float,col)) for col in list(zip(*a['rows'][1:]))[1:]] for s in sl.shapes if s.has_chart),'chart '+sid)
        for s in sl.shapes:
            b=box(s)
            if not b:continue
            if min(b)<-0.5 or b[2]>prs.slide_width.pt+.5 or b[3]>prs.slide_height.pt+.5:issues.append([sid,s.name,'outside',b])
            if not s.has_text_frame:continue
            height=0
            for para in s.text_frame.paragraphs:
                size=max([r.font.size.pt for r in para.runs if r.font.size] or [16])
                if size<14 and s.name.endswith('/body'):issues.append([sid,s.name,'small',b])
                width=size*sum(1 if ord(c)>255 else .52 for c in para.text)
                import math
                height+=size*1.12*max(1,math.ceil(width/max(1,b[2]-b[0]-4)))
            if s.text and height>b[3]-b[1]+1:issues.append([sid,s.name,'capacity',b])
    need(_check(inspect_pptx_slides(path),doc,case)==0,'structural validation')
    return issues

def main() -> int:
    parser = argparse.ArgumentParser(description="校验 deck.pptx 实体文件完整性、同步性与排版风险")
    parser.add_argument("pptx", help="deck.pptx 路径")
    parser.add_argument("--result", help="result.json 路径（可选）")
    parser.add_argument("--case", help="case.json 路径（可选）")
    options = parser.parse_args()
    source = Path(options.pptx)
    if not source.exists():
        print(f"[FAIL] PPTX 文件不存在: {source}")
        return 2
    if source.stat().st_size == 0:
        print(f"[FAIL] PPTX 文件为空 (0 bytes): {source}")
        return 1
    result, case = load_json(options.result), load_json(options.case)
    try:
        pages = inspect_pptx_slides(source)
    except Exception as problem:
        print(f"[FAIL] 读取 PPTX 结构失败（文件可能损坏）: {problem}")
        return 1
    return _check(pages, result, case)


if __name__ == "__main__":
    sys.exit(main())
