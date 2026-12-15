"""Small local checks for SVG work. Never infer science or edit the input."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from xml.parsers import expat
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def document(raw):
    raw.decode("utf-8-sig")
    require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, "DTD requires a native editor")
    root = ET.fromstring(raw)
    require(root.tag == "{http://www.w3.org/2000/svg}svg", "expected namespaced SVG")
    ids = {}
    for e in root.iter():
        if "id" in e.attrib:
            key = e.get("id")
            require(key and key not in ids, f"empty or duplicate id {key}")
            ids[key] = e
    return root, ids


def spans(raw):
    # Offsets in original bytes preserve every non-target byte, including shared defs.
    parser = expat.ParserCreate(namespace_separator="|")
    stack, offsets = [], []
    def start(name, attrs):
        idx = None
        if name == "http://www.w3.org/2000/svg|text":
            idx = len(offsets)
            offsets.append([parser.CurrentByteIndex, None])
        stack.append(idx)
    def end(name):
        idx = stack.pop()
        if idx is not None:
            offsets[idx][1] = parser.CurrentByteIndex
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.Parse(raw, True)
    return offsets


def read_cell(ref, base):
    path = base / ref["file"]
    raw = path.read_bytes()
    import io
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, [])
    require(header and len(set(header)) == len(header), "ambiguous headers")
    col = header.index(ref["column"])
    if ref.get("header") is True:
        value, index = header[col], 1
    else:
        key = header.index(ref["key"])
        matches = []
        for i, row in enumerate(reader, 2):
            require(len(row) == len(header), f"ragged CSV record {i}")
            if row[key] == ref["row"]:
                matches.append((row[col], i))
        require(len(matches) == 1, "row key must match exactly once")
        value, index = matches[0]
    return value, dict(record=index, column=col+1, file=ref["file"], sha256=digest(raw))


def revise(raw, plan, base, dest):
    root, ids = document(raw)
    texts = list(root.iter("{http://www.w3.org/2000/svg}text"))
    offsets = spans(raw)
    require(len(texts) == len(offsets), "ambiguous text offsets")
    work, changes = {}, []
    for op in plan["edits"]:
        require(op.get("source") and bool("id" in op) != bool("ordinal" in op), "need source and one target")
        if "id" in op:
            i = texts.index(ids[op["id"]])
        else:
            i = op["ordinal"] - 1
        require(type(i) is int and 0 <= i < len(texts) and i not in work, "invalid or repeated target")
        target = texts[i]
        require(not len(target) and target.text and target.text == op["before"], "expected simple original text")
        start, end = offsets[i]
        lo = raw.rfind(b">", start, end) + 1
        require(lo > start and b"<" not in raw[start+1:end] and raw[end:end+2] == b"</", "complex text")
        require(("cell" in op) != ("after" in op), "give after or cell")
        value, binding = read_cell(op["cell"], base) if "cell" in op else (op["after"], None)
        require(isinstance(value, str) and value.strip() and value != target.text, "missing or unchanged replacement")
        work[i] = (lo, end, escape(value).encode())
        changes.append(dict(ordinal=i+1, before=target.text, after=value, source=op["source"], cell=binding))
        target.text = value
    require(work, "empty edit")
    result = raw
    for lo, end, value in sorted(work.values(), reverse=True):
        result = result[:lo] + value + result[end:]
    parsed, _ = document(result)
    require(ET.tostring(parsed) == ET.tostring(root), "unexpected object changes")
    with dest.open("xb") as stream:
        stream.write(result)
    require(dest.read_bytes() == result, "write mismatch")
    return dict(changes=changes, output=str(dest), output_sha256=digest(result),
                limitation="Only declared text spans written. Inspect shared uses, glyphs and spacing.")


def point(value):
    require(isinstance(value, list) and len(value) == 2 and
            all(type(n) in (float, int) and math.isfinite(n) for n in value), "expected finite [x,y]")
    return tuple(value)


def verify_links(raw, plan):
    root, ids = document(raw)
    parent = {c: e for e in root.iter() for c in e}
    def get(key):
        e = ids[key]
        for ancestor in ancestors(e):
            require(ancestor.tag.split("}")[-1] in ("svg", "g", "line", "polyline", "circle", "polygon")
                    and (ancestor is root or not ancestor.tag.endswith("}svg"))
                    and not any(k in ancestor.attrib for k in ("transform", "style", "class")),
                    f"{key}: use manual review for transforms, styles or instances")
        return e
    def ancestors(e):
        while e is not None:
            yield e
            e = parent.get(e)
    def port(name, role):
        spec = plan["ports"][name]
        require(spec["source"] and (spec["role"] in ("in", "out", "both", "unknown") if role == "both" else spec["role"] in (role, "both", "unknown")), f"{name}: invalid {role} port")
        e = get(name)
        require(e.tag.endswith("}circle"), f"{name}: visible port circle needed")
        center = point([float(e.get(k)) for k in ("cx", "cy")])
        require(center == point(spec["xy"]), f"{name}: port moved")
        return center, spec["role"]
    checks = []
    require(plan["links"], "empty links")
    used = set()
    for link in plan["links"]:
        name = link["id"]
        require(name not in used, f"{name}: repeated connector")
        used.add(name)
        require(link["source"], f"{name}: missing locator")
        directed = link["kind"] in ("signal", "transport", "activation", "dependency", "sequence")
        require(directed or link["kind"] in ("physical", "association"), "unsupported relation")
        a, ar = port(link["from"], "out" if directed else "both")
        b, br = port(link["to"], "in" if directed else "both")
        require(a != b, f"{name}: coincident ports")
        e = get(name)
        if e.tag.endswith("}line"):
            values = [float(e.get(k)) for k in ("x1", "y1", "x2", "y2")]
        else:
            require(e.tag.endswith("}polyline"), "expected line or polyline")
            values = [float(s) for s in re.split(r"[\s,]+", e.get("points", "").strip())]
        require(len(values) >= 4 and not len(values)%2 and all(map(math.isfinite, values)), "bad points")
        ends = point(values[:2]), point(values[-2:])
        require(ends == (a,b) or (not directed and ends == (b,a)), f"{name}: reversed or detached endpoints")
        marker = e.get("marker-end", "none")
        require(e.get("marker-start", "none") == "none", f"{name}: unexpected start marker")
        if directed and "tip" in link:
            require(marker == "none" and "marker" not in link, "choose a single arrow")
            tip = get(link["tip"])
            require(tip.tag.endswith("}polygon"), f"{name}: expected a triangular polygon")
            pts = [float(s) for s in re.split(r"[\s,]+", tip.get("points", "").strip())]
            require(len(pts) == 6 and point(pts[:2]) == b, f"{name}: tip not at target")
            dx, dy = b[0]-values[-4], b[1]-values[-3]
            sides = []
            for q in (2, 4):
                vx, vy = pts[q]-b[0], pts[q+1]-b[1]
                require(vx*dx+vy*dy < 0, f"{name}: backward tip")
                sides.append(dx*vy-dy*vx)
            require(sides[0]*sides[1] < 0, f"{name}: tip off axis")
        elif directed:
            require(marker == "url(#" + link["marker"] + ")" and ids[link["marker"]].tag.endswith("}marker"),
                    f"{name}: end marker reference mismatch")
        else:
            require(marker == "none" and "tip" not in link and "marker" not in link, f"{name}: unexpected direction")
        checks.append(dict(id=name, ends=ends, roles=[ar,br], source=link["source"]))
    return dict(checked=checks, limitation="Only declared geometry, triangle direction or marker references. Check actual tip shape, visibility, crossings, unknown roles and source direction.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", type=Path)
    ap.add_argument("plan", type=Path)
    ap.add_argument("new_svg", nargs="?", type=Path)
    args = ap.parse_args()
    raw = args.svg.read_bytes()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    require(("edits" in plan) != ("links" in plan), "choose one action")
    require(("edits" in plan) == bool(args.new_svg), "new output path only for edits")
    report = (revise(raw, plan, args.plan.parent, args.new_svg) if args.new_svg
              else verify_links(raw, plan))
    print(json.dumps(dict(input_sha256=digest(raw), **report), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, csv.Error, ET.ParseError, expat.ExpatError) as exc:
        print(f"Review required: {exc}", file=sys.stderr)
        sys.exit(1)
