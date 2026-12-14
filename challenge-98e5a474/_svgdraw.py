import json
"""Render editable, evidence-linked SVG diagrams with measured labels."""

import math
import re
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from matplotlib.font_manager import FontProperties, findfont, fontManager
from matplotlib.ft2font import FT2Font
from PIL import ImageFont

from _common import SVG_NS
from _spec import KINDS, UNDIRECTED
from layers import place


RESOURCE_DIR = Path(__file__).resolve().parent / "resources"
TEXT_SIZE = 11
LINE_HEIGHT = 15
PAD = 10
MARGIN = 21
GAP = 24
CJK = ("Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei", "Microsoft YaHei")
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
from relations import MARKS, RULES
def font_for(labels, requested=None):
    east_asian = any(EAST_ASIAN.search(label) for label in labels)
    available = {font.name for font in fontManager.ttflist}
    choices = ([requested] if requested else []) + (list(CJK) if east_asian else []) + ["DejaVu Sans"]
    family = next((name for name in choices if name in available), "DejaVu Sans")
    warnings = []
    if requested and requested != family:
        warnings.append(f"Requested font {requested} unavailable; selected {family}")
    if east_asian and family not in CJK:
        cjk = next((name for name in CJK if name in available), None)
        if cjk:
            family = cjk
        else:
            warnings.append("No configured CJK font available; inspect substituted glyphs")
    path = findfont(FontProperties(family=family))
    if east_asian:
        glyphs = FT2Font(path).get_charmap()
        missing = sorted({c for label in labels for c in label if not c.isspace() and ord(c) not in glyphs})
        if missing:
            warnings.append(f"{family} lacks glyphs for {''.join(missing[:12])}; inspect final PDF")
    return ImageFont.truetype(path, TEXT_SIZE), family, warnings


def wrap_label(label, font, maximum):
    lines = []
    for paragraph in label.splitlines():
        line = ""
        for word in paragraph.split():
            prospective = f"{line} {word}" if line else word
            if font.getlength(prospective) <= maximum:
                line = prospective
                continue
            if line:
                lines.append(line)
            line = ""
            for character in word:
                if line and font.getlength(line + character) > maximum:
                    lines.append(line)
                    line = ""
                line += character
        lines.append(line)
    return lines or [""]


def xml(parent, tag, text=None, **attrs):
    child = ET.SubElement(parent, tag, {key.replace("_", "-"): str(val) for key, val in attrs.items()})
    child.text = text
    return child


def source_text(source):
    location = str(source["file"])
    if "page" in source:
        location += f" p.{source['page']}"
    if "record" in source:
        location += f" record {source['record']}, column {source['column']}"
    if "pointer" in source:
        location += f" {source['pointer']}"
    return f'{location}: "{source["quote"]}"'


def measure_nodes(spec, font, width):
    entities = spec["entities"]
    layout = spec["layout"]
    graph = {
        "nodes": [{"id": item["id"], "label": item["label"]} for item in entities],
        "edges": [{**edge, "feedback": bool(edge.get("feedback") or edge["type"] in UNDIRECTED)}
                  for edge in spec["relations"]],
    }
    if isinstance(layout, dict):
        positions = layout
    else:
        try:
            positions = {node["id"]: node["xy"] for node in place(graph)["nodes"]}
        except ValueError as error:
            raise ValueError("Direct relations contain a cycle. Identify sourced feedback or give explicit positions.") from error
    if graph.get("cycles"):
        spec["_cycles"] = graph["cycles"]
    columns = defaultdict(list)
    for entity in entities:
        columns[positions[entity["id"]][0]].append(entity)
    rows = layout == "rows"
    manual = isinstance(layout, dict)
    bands = sorted(columns.values(), key=lambda group: positions[group[0]["id"]][0])
    across = max(map(len, bands)) if rows else len(bands)
    if manual:
        across = min(3, len(entities))
    gap=GAP
    if across>1 and not manual and not rows:
        available=(width-2*MARGIN-across*42)/(across-1)
        gap=max(GAP,min(available,max([0]+[font.getlength(r.get("label") or "")+25 for r in spec["relations"]])))
    slot = (width - 2 * MARGIN - (across - 1) * gap) / across
    if slot < 41:
        raise ValueError("Figure width cannot fit the requested layout at readable type. Use rows, explicit positions, or a wider canvas.")
    labels = {}
    sizes = {}
    for entity in entities:
        identifier = entity["id"]
        lines = wrap_label(entity["label"], font, slot - PAD * 2)
        labels[identifier] = lines
        sizes[identifier] = (max(41, math.ceil(max(map(font.getlength, lines))) + PAD * 2),
                             len(lines) * max(LINE_HEIGHT, max(font.getbbox(t)[3]-font.getbbox(t)[1] for t in lines)) + PAD * 2)
    top = MARGIN + (28 if spec.get("title") else 0) + (20 if any(edge.get("feedback") for edge in spec["relations"]) else 0)
    boxes = {}
    if manual:
        height = max(210, len(entities) * 39, max(size[1] for size in sizes.values()) + 40)
        for name, (x, y) in positions.items():
            w, h = sizes[name]
            boxes[name] = (MARGIN + (width - 2 * MARGIN - w) * x, top + (height - h) * y, w, h)
    elif rows:
        for band in bands:
            ordered = sorted(band, key=lambda entity: -positions[entity["id"]][1])
            for index, entity in enumerate(ordered):
                name = entity["id"]
                w, h = sizes[name]
                x = width / 2 + (index - (len(ordered) - 1) / 2) * (slot + GAP) - w / 2
                boxes[name] = (x, top, w, h)
            top += max(sizes[entity["id"]][1] for entity in ordered) + GAP + 16
    else:
        height = max(sum(sizes[entity["id"]][1] + GAP for entity in band) - GAP for band in bands)
        for column, band in enumerate(bands):
            ordered = sorted(band, key=lambda entity: -positions[entity["id"]][1])
            y = top + (height - (sum(sizes[entity["id"]][1] + GAP for entity in band) - GAP)) / 2
            for entity in ordered:
                name = entity["id"]
                w, h = sizes[name]
                boxes[name] = (MARGIN + column * (slot + gap) + (slot - w) / 2, y, w, h)
                y += h + GAP
    return boxes, labels


def union(boxes, margin=0):
    x = min(box[0] for box in boxes) - margin
    y = min(box[1] for box in boxes) - margin
    return (x, y, max(a + c for a, _, c, _ in boxes) + margin - x,
            max(b + d for _, b, _, d in boxes) + margin - y)


def overlapping(a, b):
    x, y, w, h = a
    left, top, width, height = b
    return x < left + width and x + w > left and y < top + height and y + h > top


def group_boxes(groups, entities):
    groups = {group["id"]: group for group in groups}
    boxes = {}
    members = {}

    def expand(name, active):
        if name in entities:
            return entities[name], {name}
        if name in active:
            raise ValueError(f"Containment cycle at {name}")
        if name in boxes:
            return boxes[name], members[name]
        children = [expand(child, active | {name}) for child in groups[name]["members"]]
        x, y, w, h = union([box for box, _ in children], 10)
        boxes[name], members[name] = (x, y - 14, w, h + 14), set().union(*(ids for _, ids in children))
        for other, box in entities.items():
            if other not in members[name] and overlapping(box, boxes[name]):
                raise ValueError(f"Group {name} would enclose non-member {other}. Adjust layout positions or use rows.")
        return boxes[name], members[name]

    for name in groups:
        expand(name, set())
    return boxes


def crosses(a, b, box, margin=1.5):
    x, y, w, h = box
    lower, upper = 0, 1
    for start, end, left, right in ((a[0], b[0], x - margin, x + w + margin),
                                    (a[1], b[1], y - margin, y + h + margin)):
        delta = end - start
        if not delta:
            if not left < start < right:
                return False
            continue
        before, after = sorted(((left - start) / delta, (right - start) / delta))
        lower, upper = max(lower, before), min(upper, after)
        if upper - lower < 1e-9:
            return False
    return True


def make_routes(edges, boxes, width):
    sides, ports = defaultdict(list), {}
    for edge in edges:
        origin, target = edge["from"], edge["to"]
        a, b = boxes[origin], boxes[target]
        dx, dy = b[0] + b[2] / 2 - a[0] - a[2] / 2, b[1] + b[3] / 2 - a[1] - a[3] / 2
        if edge.get("feedback") or origin == target:
            sides[origin, 1, -1].append((b[0], edge["id"], 0))
            sides[target, 1, -1].append((a[0], edge["id"], 1))
        else:
            axis = int(abs(dy) > abs(dx))
            sign = 1 if (dy if axis else dx) > 0 else -1
            sides[origin, axis, sign].append((b[1 - axis], edge["id"], 0))
            sides[target, axis, -sign].append((a[1 - axis], edge["id"], 1))
    for (name, axis, sign), entries in sides.items():
        box = boxes[name]
        for rank, (_, identifier, end) in enumerate(sorted(entries), 1):
            other = 1 - axis
            point = [0, 0]
            point[axis] = box[axis] + (box[axis + 2] if sign > 0 else 0)
            point[other] = box[other] + box[other + 2] * (.20 + .60 * rank / (len(entries) + 1))
            stub = point.copy()
            stub[axis] += 8 * sign
            ports[identifier, end] = (tuple(point), tuple(stub))
    routes = {}
    for edge in edges:
        name = edge["id"]
        a, s = ports[name, 0]
        b, t = ports[name, 1]
        obstacles = [box for key, box in boxes.items() if key not in {edge["from"], edge["to"]}]
        # A feedback port uses the top side of both nodes.
        if edge.get("feedback") or edge["from"] == edge["to"]:
            lane = min(box[1] for box in boxes.values()) - 16 - 12 * sum(
                item.get("feedback") or item["from"] == item["to"] for item in edges if item["id"] in routes)
            possibilities = [[a, s, (s[0], lane), (t[0], lane), t, b]]
            if abs(s[0]-t[0])<12 and edge["from"]!=edge["to"]:
                # Parallel vertical ports would double back over an intervening node.
                side=max(x+w for x,y,w,h in boxes.values())+10
                possibilities=[[a,s,(side,s[1]),(side,t[1]),t,b]]
        else:
            blockers = list(boxes.values())
            xs = sorted({s[0], t[0], (s[0] + t[0]) / 2,
                         *(candidate for x, _, w, _ in blockers for candidate in (x - 11, x + w + 11))})
            ys = sorted({s[1], t[1], (s[1] + t[1]) / 2,
                         *(candidate for _, y, _, h in blockers for candidate in (y - 17, y + h + 17))})
            possibilities = [[a, s, t, b]]
            possibilities += [[a, s, (x, s[1]), (x, t[1]), t, b] for x in xs if 7 <= x <= width - 7]
            possibilities += [[a, s, (s[0], y), (t[0], y), t, b] for y in ys]
        valid = []
        for option in possibilities:
            points = [point for i, point in enumerate(option) if i == 0 or point != option[i - 1]]
            if len(points) < 2:
                continue
            segments = list(zip(points, points[1:]))
            own = [boxes[edge["from"]], boxes[edge["to"]]]
            if any(crosses(p, q, box) for p, q in segments for box in obstacles):
                continue
            if any(crosses(p, q, box, -1) for p, q in segments[1:-1] for box in own):
                continue
            valid.append((sum(math.dist(p, q) for p, q in segments) + 3 * len(segments), points))
        if not valid:
            raise ValueError(f"Could not route {name} past the placed nodes. Adjust the layout.")
        routes[name] = min(valid)[1]
    return routes


def draw_connector(parent, points, kind, color):
    line = "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in points)
    attrs = {"d": line, "stroke": color, "stroke_width": 1.6, "fill": "none", "class": "stem"}
    if RULES[kind].dash:
        attrs["stroke_dasharray"] = RULES[kind].dash
    if kind in UNDIRECTED:
        xml(parent, "path", **attrs)
        return
    origin, tip = points[-2:]
    distance = math.dist(origin, tip)
    dx, dy = (tip[0] - origin[0]) / distance, (tip[1] - origin[1]) / distance
    base = (tip[0] - dx * 8, tip[1] - dy * 8)
    left, right = (base[0] - dy * 4, base[1] + dx * 4), (base[0] + dy * 4, base[1] - dx * 4)
    if MARKS[kind]=="bar":
        tip=(tip[0]-3*dx,tip[1]-3*dy)
        attrs["d"]="M " + " L ".join(f"{x:.3f},{y:.3f}" for x,y in (*points[:-1],tip))
    if MARKS[kind] in {"triangle", "open"}:
        attrs["d"] = "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in (*points[:-1], base))
    xml(parent, "path", **attrs)
    if MARKS[kind] == "bar":
        head = [(tip[0] - dy * 5, tip[1] + dx * 5), (tip[0] + dy * 5, tip[1] - dx * 5)]
    else:
        head = [left, tip, right]
    closed = MARKS[kind] in {"triangle", "open"}
    xml(parent, "path", d="M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in head) + (" Z" if closed else ""),
        stroke=color, stroke_width=1.5, fill=("white" if MARKS[kind] == "open" else color) if closed else "none",
        **{"class": "head", "data_mark": MARKS[kind]})


def render(spec, target, palette):
    width = spec["export"].get("width_mm", 180) * 96 / 25.4
    labels = [item.get("label") or "" for field in ("entities", "relations", "groups") for item in spec[field]]
    font, family, warnings = font_for([*labels, spec.get("title", "")], spec.get("font"))
    boxes, lines = measure_nodes(spec, font, width)
    names = list(boxes)
    for i, name in enumerate(names):
        for other in names[i + 1:]:
            if overlapping(boxes[name], boxes[other]):
                raise ValueError(f"Placed entities {name} and {other} overlap. Adjust the positions.")
    panels = group_boxes(spec["groups"], boxes)
    routes = make_routes(spec["relations"], boxes, width)
    minimum_y = min([0, *(box[1] - 6 for box in panels.values()), *(p[1] - 12 for route in routes.values() for p in route)])
    shift = -minimum_y
    bottom = max([*(y + h for _, y, _, h in boxes.values()), *(y + h for _, y, _, h in panels.values()),
                  *(p[1] for route in routes.values() for p in route)])
    used = [kind for kind in KINDS if any(edge["type"] == kind for edge in spec["relations"])]
    legend_rows = [(kind, wrap_label(RULES[kind].legend, font, width - MARGIN * 2 - 36)) for kind in used]
    height = bottom + shift + MARGIN + sum(17 * len(rows) for _, rows in legend_rows)
    root = ET.Element("svg", {"xmlns": SVG_NS, "width": f"{width:.5f}", "height": f"{height:.5f}",
                              "viewBox": f"0 0 {width:.5f} {height:.5f}", "font-family": family,
                              "font-size": str(TEXT_SIZE), "fill": "#182933", "data-layout": "native"})
    xml(root, "rect", width=width, height=height, fill="white")
    body = xml(root, "g", transform=f"translate(0 {shift:.3f})")
    groups = {group["id"]: group for group in spec["groups"]}
    for group, (x, y, w, h) in sorted(panels.items(), key=lambda item: -item[1][2] * item[1][3]):
        layer = xml(body, "g", id=group, data_members=" ".join(groups[group]["members"]))
        xml(layer, "desc", source_text(groups[group]["source"]))
        xml(layer, "rect", x=x, y=y, width=w, height=h, rx=8, fill="#f0f5f8", stroke="#819ca9", stroke_width=1.1)
        xml(layer, "text", groups[group]["label"], id=f"{group}-label", x=x + 7, y=y + 14)
    occupied = list(boxes.values())
    for rel in spec["relations"]:
        if rel["type"] not in UNDIRECTED:
            tx,ty=routes[rel["id"]][-1]
            occupied.append((tx-9,ty-7,18,14))
    occupied.extend((x + 5, y + 3, font.getlength(groups[name]["label"]) + 6, 14)
                    for name, (x, y, _, _) in panels.items())
    if spec.get("title"):
        occupied.append((0, -shift, width, 29))
    for edge in spec["relations"]:
        name, kind = edge["id"], edge["type"]
        group = xml(body, "g", id=name, data_from=edge["from"], data_to=edge["to"], data_type=kind, data_conditions=json.dumps(edge.get("conditions", []), ensure_ascii=False))
        xml(group, "desc", source_text(edge["source"]))
        points = routes[name]
        color = RULES[kind].color
        draw_connector(group, points, kind, color)
        if edge.get("label"):
            label = edge["label"]
            label_width = font.getlength(label)
            segments = sorted(zip(points, points[1:]), key=lambda pair: -math.dist(*pair))
            options = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + offset)
                       for a, b in segments for offset in (-11, 19, -23, 30)]
            for x, y in options:
                area = (x - label_width / 2 - 2, y - TEXT_SIZE, label_width + 4, LINE_HEIGHT)
                if 1 < area[0] and area[0] + area[2] < width - 1 and y + shift > TEXT_SIZE and not any(crosses(u,v,area,0) for route in routes.values() for u,v in zip(route,route[1:])) and not any(
                        overlapping(area, box) for box in occupied):
                    occupied.append(area)
                    xml(group, "rect", x=area[0], y=area[1], width=area[2], height=area[3],
                        rx=2, fill="white", fill_opacity=.94)
                    xml(group, "text", label, id=f"{name}-label", x=x, y=y, text_anchor="middle")
                    break
            else:
                raise ValueError(f"No readable position for edge label {name}. Shorten the label or enlarge the canvas.")
    for entity in spec["entities"]:
        name = entity["id"]
        x, y, w, h = boxes[name]
        group = xml(body, "g", id=name)
        xml(group, "desc", source_text(entity["source"]))
        xml(group, "rect", x=x, y=y, width=w, height=h, rx=5, fill="#e8f1f5", stroke="#35566c", stroke_width=1.2)
        label = xml(group, "text", id=f"{name}-label", x=x + w / 2, y=y + PAD + TEXT_SIZE, text_anchor="middle")
        for index, line in enumerate(lines[name]):
            xml(label, "tspan", line, x=x + w / 2, dy=LINE_HEIGHT if index else 0)
    if spec.get("title"):
        xml(root, "text", spec["title"], id="title", x=width / 2, y=23, font_size=15,
            text_anchor="middle", font_weight="600")
    if legend_rows:
        legend = xml(root, "g", id="legend")
        y = bottom + shift + 18
        for kind, rows in legend_rows:
            group = xml(legend, "g", id=f"legend-{kind}")
            draw_connector(group, [(MARGIN, y - 4), (MARGIN + 24, y - 4)], kind, RULES[kind].color)
            label = xml(group, "text", id=f"legend-{kind}-label", x=MARGIN + 34, y=y)
            for index, line in enumerate(rows):
                xml(label, "tspan", line, x=MARGIN + 34, dy=17 if index else 0)
            y += 17 * len(rows)
    ET.ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)
    return {"svg": target, "font": family, "font_warnings": warnings, "boxes": boxes, "routes": routes,
            "label_widths": {name: round(max(font.getlength(line) for line in lines[name]), 3) for name in lines}}
