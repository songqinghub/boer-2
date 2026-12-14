"""One visual grammar for the native renderer, legend and semantic checks."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Rule:
    end: str
    polarity: str
    dash: str
    color: str
    evidence: str
    legend: str
    start: str = "none"

    @property
    def direction(self):
        return "nested" if self.end == "region" else "none" if self.end == "plain" else "forward"

    @property
    def mpl(self):
        return {"bar":"-[","plain":"-","chevron":"->","triangle":"-|>","open":"->"}[self.end]

RULES = {
    "activation": Rule('triangle', 'positive', '', '#0072B2', 'direct positive effect', 'Activation'),
    "inhibition": Rule('bar', 'negative', '', '#D55E00', 'direct negative effect', 'Inhibition'),
    "conversion": Rule('open', 'neutral', '', '#009E73', 'change of identity', 'Conversion'),
    "transport": Rule('chevron', 'neutral', '', '#CC79A7', 'movement between locations', 'Transport'),
    "binding": Rule('plain', 'neutral', '', '#252525', 'physical binding', 'Binding'),
    "association": Rule('plain', 'neutral', '4 3', '#38678C', 'noncausal association', 'Association'),
    "indirect": Rule('triangle', 'neutral', '4 3', '#946112', 'mediated direction', 'Indirect'),
    "sequence": Rule('chevron', 'neutral', '', '#21577C', 'order only', 'Sequence'),
    "flow": Rule('triangle', 'neutral', '', '#31685A', 'material flow', 'Flow'),
    "dependency": Rule('chevron', 'neutral', '6 3', '#713789', 'requires upstream input', 'Dependency'),
    "input": Rule('open', 'neutral', '', '#156451', 'enters process', 'Input'),
    "output": Rule('triangle', 'neutral', '', '#116780', 'leaves process', 'Output'),
    "feedback": Rule('triangle', 'neutral', '8 3 2 3', '#8A4C18', 'documented return only', 'Feedback'),
    "contrast": Rule('plain', 'neutral', '2 3', '#5D556C', 'comparison only', 'Contrast'),
    "inferred": Rule('plain', 'neutral', '1 4', '#766464', 'hypothesis only', 'Inferred'),
    "containment": Rule('region', 'neutral', '', '#819ca9', 'spatial membership only', 'Containment'),
}
KINDS = tuple(k for k in RULES if k != "containment")
UNDIRECTED = {k for k in KINDS if RULES[k].direction == "none"}
MARKS = {k: r.end for k, r in RULES.items()}

import argparse
from pathlib import Path

from _common import elements_by_id, local_name, parse_svg, read_json, write_json


def examine(index, topology):
    report = {"elements": [], "issues": []}
    rows, issues = report["elements"], report["issues"]
    declared = {obj["id"] for obj in topology["objects"]}
    for obj in topology["objects"]:
        identifier = obj["id"]
        if identifier not in index:
            issues.append([identifier, "object absent"])
            continue
        block = index[identifier]
        label = index.get(obj.get("label_id", identifier + "-label"), block)
        visible = " ".join(value.strip() for value in label.itertext() if value.strip())
        expected = obj.get("label")
        if not obj["source"] or (expected is not None and expected not in visible):
            issues.append([identifier, "check source or grouped label"])
        rows.append({**obj, "svg_tag": local_name(block), "observed": visible})
    for edge in topology["edges"]:
        identifier = edge["id"]
        ends_available = edge["from"] in declared and edge["to"] in declared
        if not ends_available or identifier not in index or not edge["source"]:
            issues.append([identifier, "missing endpoint, edge or evidence"])
            continue
        markers = []
        for element in index[identifier].iter():
            for name in ("marker-start", "marker-end", "style"):
                value = element.get(name, "")
                if "url(" in value:
                    markers.append(value)
        rows.append({
            **edge, "observed_markers": markers,
            "check_visually": "Compare actual endpoints, direction and figure legend with the source.",
        })
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("svg", type=Path)
    cli.add_argument("topology", type=Path)
    cli.add_argument("report", type=Path)
    args = cli.parse_args()
    index = elements_by_id(parse_svg(args.svg).getroot())
    report = examine(index, read_json(args.topology))
    write_json(args.report, report)
    if report["issues"]:
        raise SystemExit("Some declared objects or connections could not be verified")


if __name__ == "__main__":
    main()

def check_graphics(index,row,art,fact,issue):
    """Read path geometry, not the self-reported marker name."""
    import re, math
    from _svgdraw import MARGIN
    errors=[]
    name,kind=row["id"],row["type"]
    rule=RULES[kind]
    def bad(code,n,expected,actual):
        errors.append(issue(code,fact,n,expected,actual))
    def points(node):
        text=node.get("d","")
        if re.search("[^MLZ0-9., +\\-]",text):
            return []
        return [tuple(map(float,p)) for p in re.findall(r"(-?[0-9.]+),(-?[0-9.]+)",text)]
    def close(a,b):
        return math.dist(a,b)<.008
    def paths(n,route):
        group=index.get(n)
        if group is None:
            bad("MISSING_GROUP",n,kind,None)
            return
        stems=[i for i in group if i.get("class")=="stem"]
        heads=[i for i in group if i.get("class")=="head"]
        if len(stems)!=1 or len(heads)!=int(rule.direction=="forward") or any(i.get("transform") for i in [group,*stems,*heads]):
            bad("ENDPOINT_STYLE",n,rule.end,len(heads))
            return
        stem=stems[0]
        if stem.get("stroke")!=rule.color or stem.get("stroke-dasharray","")!=rule.dash or stem.get("stroke-width")!="1.6":
            bad("STROKE",n,[rule.color,rule.dash],dict(stem.attrib))
        line=points(stem)
        closed=rule.end in {"open","triangle"}
        if len(line)!=len(route) or not all(close(p,q) for p,q in zip(line,route)) and not closed and rule.end!="bar":
            bad("ROUTE",n,route,line)
            return
        if not heads:
            return
        head=heads[0]
        tip=route[-1]
        d=math.dist(tip,route[-2])
        ux,uy=[(x-y)/d for x,y in zip(tip,route[-2])]
        if rule.end=="bar":
            tip=(tip[0]-3*ux,tip[1]-3*uy)
        base=(tip[0]-8*ux,tip[1]-8*uy)
        if not all(close(p,q) for p,q in zip(line,[*route[:-1],base if closed else tip])):
            bad("DIRECTION",n,route,line)
        pts=points(head)
        axis=[((x-tip[0])*ux+(y-tip[1])*uy,(y-tip[1])*ux-(x-tip[0])*uy) for x,y in pts]
        expected=[(0,5),(0,-5)] if rule.end=="bar" else [(-8,4),(0,0),(-8,-4)]
        fill={"triangle":rule.color,"open":"white"}.get(rule.end,"none")
        if (len(pts)!=len(expected) or not all(close(a,b) for a,b in zip(axis,expected))
            or head.get("d","").endswith("Z")!=closed or head.get("fill")!=fill or head.get("stroke")!=rule.color):
            bad("ARROW_SHAPE",n,rule.end,dict(head.attrib))
    route=art["routes"][name]
    paths(name,route)
    for endpoint,p in (("from",route[0]),("to",route[-1])):
        box=next(child for child in index[row[endpoint]] if local_name(child)=="rect")
        x,y,w,h=[float(box.get(k)) for k in ("x","y","width","height")]
        if not (x-.01<=p[0]<=x+w+.01 and y-.01<=p[1]<=y+h+.01 and min(abs(p[0]-x),abs(p[0]-x-w),abs(p[1]-y),abs(p[1]-y-h))<.01):
            bad("PORT",name,row[endpoint],p)
    legend="legend-"+kind
    label=index.get(legend+"-label")
    if label is None or "".join(label.itertext())!=rule.legend:
        bad("LEGEND",legend,rule.legend,None)
    else:
        y=float(label.get("y"))-4
        paths(legend,[(MARGIN,y),(MARGIN+24,y)])
    return errors
