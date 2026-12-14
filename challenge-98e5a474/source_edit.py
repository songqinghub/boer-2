"""Apply a provenance-bearing edit plan without overwriting the input SVG."""

import argparse
import hashlib
import math
import re
from pathlib import Path

from lxml import etree

from _common import elements_by_id, file_hash, local_name, read_json, write_json

EDITABLE_ATTRIBUTES = frozenset({
    "fill", "stroke", "stroke-dasharray", "stroke-width", "style", "d", "points",
    "marker-start", "marker-end", "transform", "x", "y", "cx", "cy",
    "x1", "y1", "x2", "y2", "width", "height",
})


def fingerprint(element):
    canonical = etree.tostring(element, method="c14n", with_comments=True)
    return hashlib.sha256(canonical).hexdigest()


def change_attribute(element, name, previous, replacement, index):
    if name == "text":
        if len(element) or element.text != previous:
            raise ValueError("Select the original leaf text or its tspan")
        element.text = replacement
        return
    if name not in EDITABLE_ATTRIBUTES:
        raise ValueError(f"Unsupported SVG field {name!r}")
    if element.get(name) != previous:
        raise ValueError(f"Old value differs for {name!r}")
    if name in ("marker-start", "marker-end") and replacement != "none":
        marker = re.fullmatch(r"url\(#([^)]+)\)", replacement)
        target = index.get(marker.group(1)) if marker else None
        if target is None or local_name(target) != "marker":
            raise ValueError(f"Unresolved SVG marker {replacement!r}")
    element.set(name, replacement)


def bar_dimensions(calibration):
    (value_a, y_a), (value_b, y_b) = calibration["ticks"]
    value = float(calibration["value"])
    baseline = float(calibration["baseline"])
    if value_a == value_b or y_a == y_b or not all(
        math.isfinite(v) for v in (value_a, y_a, value_b, y_b, value, baseline)
    ):
        raise ValueError("Cannot calibrate the vertical scale")
    slope = (y_b - y_a) / (value_b - value_a)
    data_end = y_a + (value - value_a) * slope
    bottom_end = y_a + (baseline - value_a) * slope
    return {"y": f"{min(data_end, bottom_end):.10g}", "height": f"{abs(bottom_end - data_end):.10g}"}



def snapshot(svg):
    """Canonical element properties and dependencies, including anonymous nodes."""
    root=etree.parse(str(svg),etree.XMLParser(resolve_entities=False,no_network=True)).getroot()
    elements_by_id(root)
    fields,depends={},{}
    def visit(node,parent,index):
        name=node.get("id") or f"@{parent}/{index}"
        text=node.text or ""
        fields[name]={**node.attrib,"@tag":node.tag,"@parent":parent,"@order":index,
                      "text":text if text.strip() or local_name(node) in ("text","tspan") else "",
                      "@tail":(node.tail or "").strip()}
        deps=set()
        if parent:
            deps.add(parent)
        for key,value in node.attrib.items():
            deps.update(re.findall(r"""url\(\s*['"]?#([^'"\s)]+)""",value))
            if key.endswith("href") and value.startswith("#"):
                deps.add(value[1:])
        depends[name]=deps
        children=[child for child in node if isinstance(child.tag,str)]
        for i,child in enumerate(children):
            visit(child,name,i)
    visit(root,None,0)
    return fields,depends


def authorize(source,plan):
    fields,deps=snapshot(source)
    allowed={}
    for n,op in enumerate(plan["edits"]):
        name=op["id"]
        changes=bar_dimensions(op["bar"]) if "bar" in op else {op["field"]:op["new"]}
        for attr,value in changes.items():
            if attr in allowed.setdefault(name,{}):
                raise ValueError("Duplicate planned change")
            allowed[name][attr]=value
    version=plan.get("version",1)
    if any(name not in fields for name in allowed):
        raise ValueError("Unknown authorized element")
    return dict(edit_id=plan.get("edit_id","edit-"+file_hash(source)[:12]),target_ids=sorted(allowed),
                allowed_attributes={n:sorted(v) for n,v in allowed.items()},expected_changes=allowed,
                protected_ids=plan.get("protected",[]),source_change_allowed=False,
                source_refs=[op["source"] for op in plan["edits"]],rationale=[op["reason"] for op in plan["edits"]],
                version=version,next_version=version+1,source_sha256=file_hash(source),before=fields,
                dependencies={k:sorted(v) for k,v in deps.items()})


def impact(auth,source,output,log):
    old=auth["before"]
    new,deps=snapshot(output)
    expected=auth["expected_changes"]
    report={k:[] for k in ("planned_changes","missing_changes","unexpected_changes","protected_region_changes","source_changes")}
    if file_hash(source)!=auth["source_sha256"]:
        report["source_changes"].append(str(source.name))
    if (log.get("version")!=auth["next_version"] or log.get("edit_id")!=auth["edit_id"]
        or log.get("source_sha256")!=auth["source_sha256"]):
        report["unexpected_changes"].append("version or source history")
    changed=set()
    for name in sorted(set(old)|set(new)):
        a,b=old.get(name,{}),new.get(name,{})
        for key in sorted(set(a)|set(b)|set(expected.get(name,{}))):
            if key in expected.get(name,{}):
                if b.get(key)!=expected[name][key]:
                    report["missing_changes"].append([name,key])
                elif b.get(key)!=a.get(key):
                    report["planned_changes"].append([name,key])
            elif a.get(key)!=b.get(key):
                report["unexpected_changes"].append([name,key])
            if a.get(key)!=b.get(key):
                changed.add(name)
    # Changed children also change their definition or protected ancestor.
    affected=set(changed)
    for data in (old,new):
        for n in changed:
            while n in data:
                if n in auth["protected_ids"] or data[n]["@tag"].split("}")[-1] in {
                    "marker","clipPath","pattern","mask","linearGradient","radialGradient","symbol","filter"}:
                    affected.add(n)
                n=data[n]["@parent"]
    if any((new.get(k) or old[k])["@tag"].endswith("}style") for k in changed):
        affected.update(old)
    while True:
        expanded=affected|{n for n in set(old)|set(new) if affected.intersection(
            deps.get(n,set())|set(auth["dependencies"].get(n,[])))}
        if expanded==affected:
            break
        affected=expanded
    for n in sorted(affected):
        if n in auth["protected_ids"]:
            report["protected_region_changes"].append(n)
        elif n not in expected and not n.startswith("@") and n not in changed:
            report["unexpected_changes"].append([n,"inherited or shared dependency"])
    report["affected_ids"]=sorted(affected)
    report["pass"]=not any(report[k] for k in ("unexpected_changes","missing_changes","protected_region_changes","source_changes"))
    return report


def edit(source, plan, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Choose an output different from the original")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, remove_blank_text=False)
    tree = etree.parse(str(source), parser)
    if local_name(tree.getroot()) != "svg":
        raise ValueError("Input is not SVG")
    index = elements_by_id(tree.getroot())
    from tempfile import TemporaryDirectory
    auth=authorize(source,plan)
    write_json(destination.with_suffix(".authorization.json"),auth)
    locked={identifier:fingerprint(index[identifier]) for identifier in plan.get("protected",[])}
    applied = []
    for operation in plan["edits"]:
        identifier = operation["id"]
        if not (operation["source"].strip() and operation["reason"].strip()):
            raise ValueError(f"Edit {identifier!r} needs a source and a reason")
        target = index[identifier]
        if "bar" in operation:
            if local_name(target) != "rect":
                raise ValueError("Bar calibration needs a rect")
            for name, new_value in bar_dimensions(operation["bar"]).items():
                change_attribute(target, name, operation["old"][name], new_value, index)
        else:
            change_attribute(target, operation["field"], operation.get("old"), operation["new"], index)
        applied.append({**operation, "after": fingerprint(target)})
    log={"source_sha256":auth["source_sha256"],"edits":applied,"protected":locked,
         "version":auth["next_version"],"edit_id":auth["edit_id"]}
    with TemporaryDirectory(dir=destination.parent) as tmp:
        candidate=Path(tmp)/"candidate.svg"
        tree.write(str(candidate),encoding="UTF-8",xml_declaration=True)
        report=impact(auth,source,candidate,log)
        write_json(destination.with_suffix(".impact.json"),report)
        if not report["pass"]:
            raise ValueError("Unauthorized impact: "+str(report)[:400])
        write_json(destination.with_suffix(".edit-log.json"),log)
        candidate.replace(destination)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("plan", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    edit(args.source, read_json(args.plan), args.out)


if __name__ == "__main__":
    main()
