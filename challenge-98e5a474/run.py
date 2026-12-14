"""Produce and verify an editable scientific figure from one JSON specification."""

import argparse
import time
from ledger import prepare, issue
from final_verify import final_verify
import csv
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import _deliver
import _spec
import evidence
from _common import elements_by_id, file_hash, local_name, parse_svg, read_json, write_json
from _svgdraw import RESOURCE_DIR, font_for, source_text


def nearby_pdf_page(path, locator):
    import fitz

    with fitz.open(path) as document:
        for page in document:
            if page.number + 1 != locator["page"] and evidence.has_phrase(locator["quote"], page.get_text()):
                return page.number + 1
    return None


def verify_sources(spec):
    ledger = []
    for key, kind, item in _spec.items(spec):
        locator = item["source"]
        row = {"id": item["id"], "kind": kind, "source": locator, "spec_path": key,
               "label": item.get("label"), "check": "review"}
        try:
            path = _spec.input_file(spec["inputs"], locator["file"])
            if evidence.has_phrase(locator["quote"], evidence.excerpt(path, locator)):
                row.update(check="located", reason="Quote found at declared locator")
            else:
                row["reason"] = "Quote absent at declared locator"
                if path.suffix.casefold() == ".pdf" and "page" in locator:
                    found = nearby_pdf_page(path, locator)
                    if found is not None:
                        row.update(found_page=found, reason=f"Quote absent on p.{locator['page']}; found on p.{found}")
        except (*evidence.READ_ERRORS, RuntimeError, ImportError) as error:
            row["reason"] = f"Source could not be checked: {error}"
        ledger.append(row)
    return ledger


def containment(spec, svg, work):
    from lxml import etree

    import hierarchy
    from _common import SVG_NS

    names = {item["id"]: item for group in ("entities", "groups") for item in spec[group]}
    parents = {}
    for group in spec["groups"]:
        for name in group["members"]:
            if name in parents:
                raise ValueError(f"{name} has multiple containment parents")
            parents[name] = group["id"]
    for start in names:
        path, name = set(), start
        while name in parents:
            if name in path:
                raise ValueError(f"Containment cycle at {name}")
            path.add(name)
            name = parents[name]

    def tree(name):
        row = names[name]
        source = source_text(row["source"])
        node = {"id": name, "label": row["label"], "source": source}
        if name in parents:
            node["membership_source"] = source_text(names[parents[name]]["source"])
        if "members" in row:
            node["members"] = [tree(child) for child in row["members"]]
        return node

    _, family, warnings = font_for([row["label"] for row in names.values()], spec.get("font"))
    from matplotlib.font_manager import FontProperties, findfont
    from PIL import ImageFont

    font = ImageFont.truetype(findfont(FontProperties(family=family)), hierarchy.FONT_SIZE)
    used = set()
    boxes = [hierarchy.measure(tree(name), font, used) for name in names if name not in parents]
    width = max(box.width for box in boxes) + 24
    header = 36 if spec.get("title") else 12
    height = sum(box.height + 12 for box in boxes) + header
    scaled = spec["export"].get("width_mm", width * 25.4 / 96) * 96 / 25.4
    root = etree.Element(f"{{{SVG_NS}}}svg", nsmap={None: SVG_NS},
                         attrib={"width": str(scaled), "height": str(height * scaled / width),
                                 "viewBox": f"0 0 {width} {height}", "font-family": family})
    if spec.get("title"):
        hierarchy.element(root, "text", {"id": "title", "x": 12, "y": 24, "font-size": 16}, spec["title"])
    ledger = {}
    for box in boxes:
        hierarchy.draw(box, root, (12, header), (12, header), 0, None, ledger)
        header += box.height + 12
    etree.ElementTree(root).write(str(svg), encoding="utf-8", xml_declaration=True)
    write_json(work / "hierarchy-map.json", ledger)
    return {"svg": svg, "font": family, "font_warnings": warnings, "membership": ledger}


def diagram(spec, work, palette):
    from _svgdraw import render

    svg = work / f"{spec['stem']}.svg"
    if spec["groups"] and not spec["relations"]:
        return containment(spec, svg, work)
    return render(spec, svg, palette)


def filter_csv(spec, series, target):
    source = _spec.input_file(spec["inputs"], series["csv"])
    where = series.get("where", {})
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        required = {series["x"], series["y"], *where}
        if series.get("error"):
            required.add(series["error"])
        names = reader.fieldnames or []
        if len(set(names)) != len(names) or not required <= set(names):
            raise ValueError(f"Series {series['id']} has missing or ambiguous CSV columns")
        rows = [(number, row) for number, row in enumerate(reader, 1)
                if all(row[key] == str(value) for key, value in where.items())]
    if not rows or any(None in row or any(row[key] is None for key in required) for _, row in rows):
        raise ValueError(f"Series {series['id']} has empty or malformed selected CSV records")
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=names)
        writer.writeheader()
        writer.writerows(row for _, row in rows)
    return {"file": series["csv"], "sha256": file_hash(source), "records": [number for number, _ in rows],
            "x": series["x"], "y": series["y"], "where": where, "count": len(rows)}


def chart(spec, work, palette):
    from figure import Diagram, plt
    from cycler import cycler

    colors = palette["series"]
    if len(spec["series"]) > len(colors):
        raise ValueError("Split the chart so each series has a distinct color")
    label_set = [row["label"] for row in spec["series"]]
    if len(set(label_set)) != len(label_set):
        raise ValueError("Chart series need distinct legend labels")
    svg, pdf = (work / f"{spec['stem']}.{suffix}" for suffix in ("svg", "pdf"))
    width = spec["export"].get("width_mm", 180) / 25.4
    labels = [*label_set, spec["xlabel"], spec["ylabel"], spec.get("title", "")]
    _, family, warnings = font_for(labels, spec.get("font"))
    selections = {}
    with TemporaryDirectory(prefix="chart-data-", dir=work) as directory:
        root = Path(directory)
        with plt.rc_context({"svg.fonttype": "none", "pdf.fonttype": 42, "font.family": family}):
            figure, axes = plt.subplots(figsize=(width, width * .65), layout="constrained")
            try:
                drawing = Diagram(axes)
                for i, series in enumerate(spec["series"]):
                    target = root / f"series-{i}.csv"
                    selections[series["id"]] = filter_csv(spec, series, target)
                    axes.set_prop_cycle(cycler(color=[colors[i]]))
                    drawing.draw_series({"series": [{**series, "csv": target.name}], "xlabel": spec["xlabel"],
                                         "ylabel": spec["ylabel"]}, root)
                if spec.get("title"):
                    axes.set_title(spec["title"])
                for file in (svg, pdf):
                    figure.savefig(file)
            finally:
                plt.close(figure)
    return {"svg": svg, "renderer": "Matplotlib", "series": selections, "font": family, "font_warnings": warnings}


def revision(spec, work, _palette):
    from source_edit import edit
    from table_sync_plan import build_plan

    source = spec["original"]
    target = work / f"{spec['stem']}.svg"
    edits = [{**row, "source": source_text(row["source"]), "reason": row.get("reason", "spec edit")} for row in spec["edits"]]
    claims = []
    table_data = None
    if spec.get("table_sync"):
        table = spec["table_sync"]
        mapping = table["mapping"]
        spec["protected"] = list(dict.fromkeys([*spec["protected"], *mapping.get("protected", [])]))
        csv_data = _spec.input_file(spec["inputs"], table["csv"])
        with csv_data.open(encoding="utf-8-sig", newline="") as stream:
            table_data = build_plan(parse_svg(source).getroot(), csv.DictReader(stream, strict=True),
                                    {**mapping, "protected": spec["protected"]}, table["csv"])
        for record in table_data["records"]:
            text = f'{record["value"]} {record["unit"]} [{record["code"]}]'
            for shape, label in record["targets"]:
                locator = {"file": table["csv"], "record": record["record"], "column": record["column"], "quote": record["value"]}
                claims.append({"id": "table:" + label, "source": locator, "target": {"id": label, "text": text}})
        edits.extend(table_data["edits"])
    seen = set()
    for item in edits:
        fields = ("y", "height") if "bar" in item else (item["field"],)
        for field in fields:
            key = (item["id"], field)
            if key in seen:
                raise ValueError(f"Conflicting edits for {item['id']}.{field}")
            seen.add(key)
    edit(source, {"protected": spec["protected"], "edits": edits, "version":spec.get("revision",1)}, target)
    original = parse_svg(source).getroot()
    revised = parse_svg(target).getroot()
    if any(original.get(name) != revised.get(name) for name in ("viewBox", "width", "height")):
        raise ValueError("The original SVG viewport changed")
    changes = read_json(target.with_suffix(".edit-log.json"))["edits"]
    result = {"svg": target, "changes": changes}
    if claims:
        checked = evidence.audit(spec["inputs"], claims, target)
        table_data.update(source_csv_sha256=file_hash(csv_data), evidence_claims=checked["claims"])
        write_json(work / "table-sync.json", table_data)
        result.update(table_evidence=checked["claims"], table_hash=table_data["source_csv_sha256"])
    return result


def topology_readback(spec, art, ledger):
    root = parse_svg(art["svg"]).getroot()
    indices = elements_by_id(root)
    for row in ledger:
        identifier = row["id"]
        row["svg_id"] = identifier if identifier in indices else None
        if row["kind"] == "series":
            row["selected_data"] = art["series"][identifier]
        if identifier in art.get("membership", {}):
            row["membership_source"] = art["membership"][identifier]["membership_source"]
        if row["kind"] != "edit" and row["svg_id"] is None:
            raise ValueError(f"Rendered {row['kind']} {identifier} is missing")
    relations = []
    for relation in spec["relations"]:
        node = indices[relation["id"]]
        actual = tuple(node.get("data-" + key) for key in ("from", "to", "type"))
        relations.append({"id": relation["id"], "from": actual[0], "to": actual[1], "type": actual[2]})
    legend = sorted(name for name in indices if name.startswith("legend-") and not name.endswith("-label"))
    if spec["mode"] == "diagram" and legend != sorted({"legend-" + row["type"] for row in relations}):
        raise ValueError("The SVG relation legend does not match its relations")
    for row in art.get("table_evidence", []):
        ledger.append({"id": row["id"], "kind": "table_binding", "label": row["target"]["text"],
                       "svg_id": row["target"]["id"], "source": row["source"], "check": row["locator_check"],
                       "reason": ", ".join(row["issues"]) or "Located CSV record and resulting SVG label"})
    if spec["mode"] == "chart":
        legend = [row["label"] for row in spec["series"]]
        actual = {" ".join("".join(node.itertext()).split()) for node in root.iter() if local_name(node) == "text"}
        if any(label not in actual for label in legend):
            raise ValueError("A chart series label is missing from the editable SVG")
    return {"relations": relations, "legend": legend, **{name: art[name] for name in (
        "boxes", "routes", "label_widths", "membership", "series"
    ) if name in art}}


def summary(spec, result, names, ledger, checks, missing):
    print(f"run.py: OK ({spec['mode']}) [{result['status']}] -> {spec['deliver_to']}")
    print("artifacts: " + ", ".join(sorted(names)))
    reviews = [row for row in ledger if row["check"] == "review"]
    print(f"sources: {len(ledger) - len(reviews)} located, {len(reviews)} review")
    for row in reviews[:3]:
        print(f"review {row['id']}: {row['reason'].splitlines()[0]}")
    failed = [row["check"] for row in checks if row["pass"] is False]
    unknown = [row["check"] for row in checks if isinstance(row["observed"], dict)
               and row["observed"].get("status") == "unavailable"]
    print("compliance: " + (f"inspect {', '.join(failed)}" if failed else "no automatic failures"))
    if unknown:
        print("unavailable checks: " + ", ".join(unknown))
    print("UNFILLED: " + (", ".join(missing) if missing else "none"))
    print(f"preview: {spec['stem']}.png from the final PDF")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    args = parser.parse_args()
    started=time.perf_counter()
    work=args.spec.resolve().parent / ("proof-"+str(time.time_ns()))
    work.mkdir()
    try:
        spec = _spec.load(args.spec)
        prepare(spec,args.spec.resolve().parent)
        case = read_json(spec["case"])
        if not isinstance(case.get("output_contract"), (dict, list)) or "case_id" not in case:
            raise ValueError("case.json needs a case_id and a list or object output_contract")
    except (ValueError, OSError, TypeError, KeyError) as error:
        write_json(work/"failure.json",issue("SPEC",actual=str(error)))
        parser.exit(2, f"{error}\n")

    step = "source verification"
    try:
        ledger = verify_sources(spec)
        spec_path = args.spec.resolve()
        version = {"skill": _deliver.VERSION, "spec_sha256": file_hash(spec_path)}
        palette = read_json(RESOURCE_DIR / "palette.json")
        functions = {"diagram": diagram, "chart": chart, "edit": revision}
        step = "render"
        art = functions[spec["mode"]](spec, work, palette)
        if spec.get("facts"):
            from ledger import audit
            pre=audit(spec,art)
            if any(i["status"]=="fail" for i in pre["issues"]):
                write_json(work/"fact-audit.json",dict(pre,status="fail"))
                raise ValueError("Resolve facts before export: "+str([i["error_code"] for i in pre["issues"]][:8]))
            art["inventory_report"]=pre
            art["validated_svg"]=file_hash(art["svg"])
        step = "export"
        exports, renderer, protection = _deliver.export_all(spec, art, work)
        step = "readback and compliance"
        readback = topology_readback(spec, art, ledger)
        checks = _deliver.compliance(spec, art, exports, renderer)
        if protection is not None:
            checks.append({"check": "protected_svg", "observed": protection, "expected": "no changed protected IDs", "pass": True})
            version["original_svg_sha256"] = protection["original_sha256"]
        if "table_hash" in art:
            version["source_csv_sha256"] = art["table_hash"]
        if "series" in art:
            version["source_csv_sha256"] = {row["file"]: row["sha256"] for row in art["series"].values()}
        write_json(work / "evidence-ledger.json", ledger)
        write_json(work / "topology-readback.json", readback)
        write_json(work / "export-check.json", checks)
        result, missing = _deliver.build_result(case, spec, ledger, exports, checks, readback, art.get("changes", []), version)
        typed_missing = [key for key in missing if result[key] is None]
        if typed_missing:
            contract = case["output_contract"]
            properties = contract.get("properties", {}) if isinstance(contract, dict) else {}
            bad = [key for key in typed_missing if properties.get(key, {}).get("type") and not
                   _deliver.accepts(None, properties[key]["type"])]
            if bad:
                raise ValueError("UNFILLED required typed fields: " + ", ".join(bad))
        step = "final verification"
        report=final_verify(spec,art,exports,checks,result,missing,protection,started)
        print("fact-audit:",report["status"],"issues:",len(report["issues"]))
        step = "verify and deliver"
        if spec.get("_inventory_path") and file_hash(spec["_inventory_path"])!=spec["_ledger_hash"]:
            raise ValueError("Fact inventory changed during execution")
        kept = set(spec["export"]["formats"]) | {"svg", "png"}
        names = {exports[kind].name for kind in kept}
        names.update(file.name for file in work.iterdir() if (file.suffix == ".json" and not file.name.endswith(".authorization.json")) or file.name == "difference.png")
        _deliver.deliver(work, spec, case, result, names)
        summary(spec, result, names, ledger, checks, missing)
    except (OSError, RuntimeError, KeyError, TypeError, ValueError, ImportError, subprocess.SubprocessError) as error:
        write_json(work/"failure.json",dict(issue("PIPELINE",actual=str(error),note=step),script_model_requests=0,elapsed_s=time.perf_counter()-started))
        parser.exit(1, f"run.py: {step} failed: {error}\n")


if __name__ == "__main__":
    main()
