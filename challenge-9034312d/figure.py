"""Render an evidence-located route, leaving scientific review to the operator."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import textwrap

import matplotlib as mpl
mpl.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

FAMILIES = ("Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei",
            "SimHei", "WenQuanYi Zen Hei")
PALETTE = ("#e6f1ee", "#edf1f6", "#f7eee1", "#eee9f4", "#f1f1e8")
INK = "#263238"
COLORS = dict(activation="#25745c", inhibition="#ad454b", transport="#257ba3",
              physical="#555f6a", signal="#8d5d23", dependency="#586971",
              sequence="#586971", association="#747b82", hypothesis="#555f6a")


def configure():
    known = {f.name for f in font_manager.fontManager.ttflist}
    for face in FAMILIES:
        if face in known:
            mpl.rcParams["font.family"] = face
            break
    mpl.rcParams.update({"axes.unicode_minus": False, "svg.fonttype": "none"})


def validate(nodes, edges):
    if not 1 <= len(nodes) <= 36:
        raise ValueError("Expected 1 to 36 nodes. Split large routes into panels.")
    names = [item.get("id") for item in nodes]
    ids = set(names)
    if len(ids) != len(nodes) or not all(names):
        raise ValueError("Expected unique nonempty IDs")
    for item in nodes:
        if not item.get("label") or not item.get("source"):
            raise ValueError(f"Missing label or source for node {item['id']}")
    for i, link in enumerate(edges, 1):
        if link.get("from") not in ids or link.get("to") not in ids:
            raise ValueError(f"Unknown node in edge {i}")
        if not link.get("source") or not link.get("kind"):
            raise ValueError(f"Missing source or kind for edge {i}")


def columns(nodes, edges):
    graph = {v["id"]: [] for v in nodes}
    for e in edges:
        graph[e["from"]].append(e["to"])
    # Tarjan: a component leaves the active stack only at its root.
    number, low, component, stack = {}, {}, {}, []

    def visit(v):
        number[v] = low[v] = len(number)
        stack.append(v)
        for w in graph[v]:
            if w not in number:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w not in component:
                low[v] = min(low[v], number[w])
        if low[v] == number[v]:
            while True:
                member = stack.pop()
                component[member] = v
                if member == v:
                    break

    for v in graph:
        if v not in number:
            visit(v)
    parents = {c: set() for c in component.values()}
    for v, targets in graph.items():
        for w in targets:
            if component[v] != component[w]:
                parents[component[w]].add(component[v])
    ranks = {}

    def depth(c):
        if c not in ranks:
            ranks[c] = 1 + max((depth(p) for p in parents[c]), default=-1)
        return ranks[c]

    buckets = {}
    for item in nodes:
        buckets.setdefault(depth(component[item["id"]]), []).append(item)
    for bucket in buckets.values():
        bucket.sort(key=lambda v: (str(v.get("group", "")), str(v.get("order", "")), v["id"]))
    return buckets


def wrap(value, width):
    return textwrap.fill(str(value), width=width, break_long_words=True, break_on_hyphens=False)


def box(ax, v, x, y):
    group = str(v.get("group", ""))
    tint = PALETTE[sha256(group.encode()).digest()[0] % 5 if group else 0]
    style = "square,pad=0.04" if v.get("shape") == "square" else "round,pad=0.04,rounding_size=0.12"
    ax.add_patch(FancyBboxPatch((x, y), 2.35, .90, boxstyle=style,
                               facecolor=tint, edgecolor="#7d8b91", lw=1.2, zorder=3))
    label = str(v["label"])
    ax.text(x+1.175, y+.45, wrap(label, 22), ha="center", va="center",
            fontsize=12 if len(label)<38 else 10, color=INK, zorder=4)
    if group:
        ax.text(x+1.175, y-.12, group, ha="center", va="top", fontsize=8, color="#57636a")


def geometry(start, end, n):
    x, y = start
    u, v = end
    if u == x:
        center = x+1.175+.12*((n % 4)-1.5)
        a, b = (center, y+(.9 if v>y else 0)), (center, v+(0 if v>y else .9))
    else:
        a, b = (x+(2.35 if u>x else 0), y+.45), (u+(0 if u>x else 2.35), v+.45)
    return a, b, 0 if abs(y-v)<.3 else (.13 if n%2 else -.13)


def connect(ax, positions, link, n):
    a, b, rad = geometry(positions[link["from"]], positions[link["to"]], n)
    kind = link["kind"]
    color = COLORS.get(kind, "#555f6a")
    tip = {"physical":"-", "association":"-", "inhibition":"-["}.get(kind, "-|>")
    stroke = "--" if kind in ("association", "hypothesis") else "-"
    ax.add_patch(FancyArrowPatch(a, b, connectionstyle=f"arc3,rad={rad}",
                                 arrowstyle=tip, mutation_scale=15, linewidth=1.6,
                                 linestyle=stroke, color=color, zorder=2))
    ax.text((a[0]+b[0])/2, (a[1]+b[1])/2+.13, str(n), ha="center", va="bottom",
            fontsize=8, color=color, bbox=dict(facecolor="white", edgecolor="none", pad=.3),
            zorder=5)
    return f"{n}. {kind}" + (f" ({link['label']})" if link.get("label") else "")



def inspect_route(ax, nodes, edges, positions):
    """Attach stable SVG targets and flag risks in display coordinates, before saving."""
    renderer = ax.figure.canvas.get_renderer()
    order = {v["id"]: i for i, v in enumerate(nodes, 1)}
    bounds = {}
    issues = []
    labels = iter(ax.texts)
    for key, patch in zip(positions, ax.patches):
        n = order[key]
        patch.set_gid(f"node-{n}")
        label = next(labels)
        label.set_gid(f"label-{n}")
        if str(nodes[n-1].get("group", "")):
            next(labels).set_gid(f"group-{n}")
        rect = patch.get_window_extent(renderer)
        bounds[key] = rect
        text = label.get_window_extent(renderer)
        if not (rect.contains(text.x0, text.y0) and rect.contains(text.x1, text.y1)):
            issues.append(f"label-{n} exceeds node-{n} ({key})")
    seen = {}
    for n, (edge, arrow) in enumerate(zip(edges, ax.patches[len(nodes):]), 1):
        arrow.set_gid(f"edge-{n}")
        tag = next(labels)
        tag.set_gid(f"number-{n}")
        a, b = edge["from"], edge["to"]
        if a == b:
            issues.append(f"edge-{n} self-loop inside node-{order[a]}")
        mid = tag.get_position()
        if mid in seen:
            issues.append(f"number-{n} shares position with number-{seen[mid]}")
        seen[mid] = n
        path = arrow.get_transform().transform_path(arrow.get_path())
        # Inspect only the connector shaft. A closed arrowhead can carry a
        # dummy (0,0) CLOSEPOLY vertex that is not a segment of the route.
        if path.codes is not None:
            stop = next((j for j, code in enumerate(path.codes) if j and code == path.MOVETO), len(path.codes))
            path = type(path)(path.vertices[:stop], path.codes[:stop])
        extent = path.get_extents()
        for key, rect in bounds.items():
            if key != a and key != b and rect.overlaps(extent) and path.intersects_bbox(rect, filled=False):
                issues.append(f"edge-{n} hidden by node-{order[key]} ({key})")
    next(labels).set_gid("route-title")
    if edges:
        next(labels).set_gid("relation-key")
    if issues:
        print(json.dumps({"review": issues[:12], "total": len(issues)}), file=sys.stderr)


def render(model, dest):
    data = json.loads(model.read_text(encoding="utf-8"))
    nodes, edges = data.get("nodes", []), data.get("edges", [])
    validate(nodes, edges)
    buckets = columns(nodes, edges)
    configure()
    width = max(10, 3.4*(max(buckets)+1)+1.6)
    height = max(4.2, 1.55*max(map(len, buckets.values()))+2.3)
    fig, ax = plt.subplots(figsize=(width, height), dpi=180, facecolor="white")
    ax.set(xlim=(0,width), ylim=(0,height))
    ax.set_axis_off()
    positions = {}
    for r, bucket in buckets.items():
        for j, v in enumerate(bucket):
            point = (.80+3.4*r, height-1.85-1.55*j)
            positions[v["id"]] = point
            box(ax, v, *point)
    key = "; ".join(connect(ax, positions, e, i) for i, e in enumerate(edges, 1))
    ax.text(.70, height-.45, data.get("title", "Scientific figure"), ha="left",
            va="top", fontsize=17, fontweight="bold", color=INK)
    if key:
        ax.text(.70, .35, wrap(key, max(72,int(width*11))), ha="left", va="bottom",
                fontsize=8.5, color="#525c61")
    inspect_route(ax, nodes, edges, positions)
    dest.mkdir(parents=True, exist_ok=True)
    for fmt in ("svg", "pdf", "png"):
        fig.savefig(dest / ("figure."+fmt), bbox_inches="tight", pad_inches=.12,
                    **({"dpi":240} if fmt=="png" else {}))
    plt.close(fig)
    copy = dest / "figure-model.json"
    if model.resolve() != copy.resolve():
        shutil.copy2(model, copy)
    audit = dict(nodes=len(nodes), edges=len(edges), positions=positions, legend=key,
                 model_sha256=sha256(model.read_bytes()).hexdigest(),
                 source_locators={v["id"]: v["source"] for v in nodes})
    (dest/"figure-audit.json").write_bytes(json.dumps(audit, ensure_ascii=False, indent=2).encode())
    print(json.dumps(dict(status="rendered", output=str(dest), nodes=len(nodes), edges=len(edges))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    render(args.model, args.destination)
