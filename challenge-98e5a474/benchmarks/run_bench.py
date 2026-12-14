"""Prepare and run six offline cases, then check real files against their expected contents."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fitz
from PIL import Image

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL))

import _deliver
from _common import elements_by_id, local_name, parse_svg, read_json, write_json
from _svgdraw import MARKS, PAD, crosses
from svg_proof import item_hashes


def materialize(fixture, folder):
    inputs = folder / "input"
    inputs.mkdir(parents=True)
    for name, content in fixture["inputs"].items():
        target = inputs / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            target.write_text(content, encoding="utf-8")
        else:
            with fitz.open() as document:
                for page in content["pdf_pages"]:
                    document.new_page().insert_text((38, 85), page, fontsize=11)
                document.save(target)
    write_json(inputs / "case.json", fixture["case"])
    spec = {**fixture["spec"], "case": "input/case.json", "inputs": "input", "deliver_to": "output"}
    write_json(folder / "spec.json", spec)
    write_json(folder / "gold.json", fixture["gold"])
    return folder / "spec.json"


def cli(path):
    return subprocess.run([sys.executable, "-B", str(SKILL / "run.py"), str(path)],
                          capture_output=True, encoding="utf-8", errors="replace", timeout=90)


def validate_case(fixture, folder):
    from verify import validate

    case, spec, gold = (fixture[name] for name in ("case", "spec", "gold"))
    output = folder / "output"
    stem = spec.get("stem", "figure")
    svg = output / f"{stem}.svg"
    root = parse_svg(svg).getroot()
    index = elements_by_id(root)
    ids = set(gold["ids"])
    assert ids <= index.keys(), ids - index.keys()
    readback = read_json(output / "topology-readback.json")
    legend = readback["legend"]
    edges = [list(item.values()) for item in readback["relations"]]
    if "relations" in gold:
        assert edges == gold["relations"], edges
        assert set(legend) == {"legend-" + edge[3] for edge in edges}
        for name, source, target, kind in edges:
            actual = [node for node in index[name] if node.get("class") == "head"]
            if kind in ("binding", "association"):
                assert not actual
            else:
                assert len(actual) == 1 and actual[0].get("data-mark") == MARKS[kind]
            for box_name, rectangle in readback["boxes"].items():
                if box_name not in {source, target}:
                    path = readback["routes"][name]
                    assert not any(crosses(a, b, rectangle, 0) for a, b in zip(path, path[1:])), (name, box_name)
        for name, width in readback["label_widths"].items():
            assert width <= readback["boxes"][name][2] - PAD * 2 + 1
    for name, parent in gold.get("membership", {}).items():
        actual = readback["membership"][name]
        assert actual["parent"] == parent and actual["membership_source"]
        assert index[name] in list(index[parent])
    for name, values in gold.get("attrs", {}).items():
        assert all(index[name].get(key) == value for key, value in values.items()), (name, values)
    for name, expected in gold.get("text", {}).items():
        assert "".join(index[name].itertext()) == expected
    if "viewport" in gold:
        assert root.get("viewBox") == gold["viewport"]
    protected = gold.get("protected", [])
    if protected:
        old = item_hashes(folder / "input/original.svg")
        new = item_hashes(svg)
        assert all(old[name] == new[name] for name in protected)
    if "table_counts" in gold:
        synchronization = read_json(output / "table-sync.json")
        assert synchronization["counts_by_entity"] == gold["table_counts"]
        assert all(claim["locator_check"] == "located" for claim in synchronization["evidence_claims"])
    if "series" in gold:
        assert {key: row["records"] for key, row in readback["series"].items()} == gold["series"]
        assert legend == gold["legend"]
        colors = set()
        for key in readback["series"]:
            styles = " ".join(node.get("style", "") for node in index[key].iter())
            for color in read_json(SKILL / "resources/palette.json")["series"]:
                if color.lower() in styles.lower():
                    colors.add(color)
        assert len(colors) == len(legend)
    ledger = read_json(output / "evidence-ledger.json")
    reviews = {row["id"]: row.get("found_page") for row in ledger if row["check"] == "review"}
    assert reviews == gold.get("page_review", {})
    checks = read_json(output / "export-check.json")
    font_state = next(row["pass"] for row in checks if row["check"] == "font_embedding")
    assert font_state is not False
    if gold.get("fonts") and font_state is not None:
        assert font_state
    with Image.open(output / f"{stem}.png") as image:
        assert image.format == "PNG" and image.width > 100
    with fitz.open(output / f"{stem}.pdf") as document:
        assert len(document) == 1
        pdf_text = " ".join(document[0].get_text().split())
        assert pdf_text
        assert all(row["label"] in pdf_text for row in spec.get("relations", []) if row.get("label"))
    result = read_json(output / "result.json")
    assert result["status"] == "complete"
    validate(case, result, output.resolve(), [f"{stem}.svg", f"{stem}.pdf", f"{stem}.png"])
    return {"ids": len(ids), "relations": len(edges), "legend": len(legend),
            "located": len(ledger) - len(reviews), "reviews": len(reviews),
            "embedded": font_state, "protected": len(protected),
            "editable_text": sum(local_name(node) == "text" for node in root.iter()),
            "traceable_ids": sum(row["svg_id"] in index for row in ledger if row.get("svg_id"))}


def negative_cases(path):
    spec = read_json(path)
    case = read_json(path.parent / spec["case"])
    output = path.parent / spec["deliver_to"]
    old = {file.name: file.read_bytes() for file in output.iterdir() if file.is_file()}
    bad = {**spec, "nodes": [], "entities": [{"id": "a a", "label": "", "source": {}}],
           "relations": [{"id": "edge", "from": "missing", "to": "absent", "type": "wrong", "source": {}}],
           "export": {"formats": ["invalid"], "dpi": -1}}
    write_json(path.parent / "bad.json", bad)
    rejected = cli(path.parent / "bad.json")
    assert rejected.returncode == 2 and all(field in rejected.stderr for field in (
        "spec.entities[0].id", "spec.relations[0].from", "spec.relations[0].type", "spec.export.formats", "spec.export.dpi"
    ))
    assert old == {file.name: file.read_bytes() for file in output.iterdir() if file.is_file()}
    known = case["output_contract"]
    case["output_contract"] = [*known, "external_id"]
    write_json(path.parent / spec["case"], case)
    absent = cli(path)
    assert absent.returncode == 0 and "UNFILLED: external_id" in absent.stdout
    result = read_json(output / "result.json")
    assert result["external_id"] is None and result["status"] == "partial"
    typed = {"required": [*known, "external_id"], "properties": {"external_id": {"type": "string"},
                                                               "export_artifact": {"type": "string"}}}
    case["output_contract"] = typed
    write_json(path.parent / spec["case"], case)
    assert "UNFILLED" in cli(path).stderr
    write_json(path, {**spec, "fields": {"external_id": "from-case"}})
    ok = cli(path)
    assert ok.returncode == 0, ok.stderr
    final = read_json(output / "result.json")
    assert final["external_id"] == "from-case" and final["export_artifact"] == "figure.pdf"
    with TemporaryDirectory(dir=path.parent) as temp:
        root = Path(temp)
        pdf = root / "fallback.pdf"
        with patch("_deliver.shutil.which", return_value=None), patch.dict(sys.modules, {"cairosvg": None}):
            assert _deliver.to_pdf(output / "figure.svg", pdf) == "MuPDF"
        with fitz.open(pdf) as document:
            assert len(document) == 1
    return {"aggregated_errors": len(rejected.stderr.strip().splitlines()), "rollback": True, "fitz_fallback": True,
            "unknown_contract": True}


def export_cases(fixture, folder):
    if _deliver.shutil.which("pdftops") is None:
        formats = ["pdf", "tiff"]
    else:
        formats = ["pdf", "tiff", "eps"]
    fixture["inputs"]["local.txt"] = "ミキサー 入口・測定・출구"
    fixture["spec"]["entities"][0].update(label=fixture["inputs"]["local.txt"],
                                        source={"file": "local.txt", "quote": fixture["inputs"]["local.txt"]})
    fixture["spec"]["export"].update(formats=formats, dpi=144)
    path = materialize(fixture, folder)
    result = cli(path)
    assert result.returncode == 0, result.stderr
    with Image.open(folder / "output/figure.tiff") as image:
        assert image.format == "TIFF" and image.info["compression"] == "tiff_lzw"
        assert tuple(image.info["dpi"]) == (144, 144)
    if "eps" in formats:
        with (folder / "output/figure.eps").open("rb") as stream:
            assert b"EPSF" in stream.readline()
    with fitz.open(folder / "output/figure.pdf") as document:
        rendered = document[0].get_text()
    checks = read_json(folder / "output/export-check.json")
    embedding = next(row["pass"] for row in checks if row["check"] == "font_embedding")
    cjk = next(row["pass"] for row in checks if row["check"] == "pdf_cjk_text_readback")
    assert cjk and fixture["inputs"]["local.txt"] in rendered, rendered
    return {"tiff_lzw": True, "eps": "eps" in formats, "font_embedding": embedding,
            "cjk_text_readback": fixture["inputs"]["local.txt"] in rendered,
            "font_fallback": [row["observed"] for row in checks if row["check"] == "font_fallback"]}


def compare_png(folder):
    from figure import plt

    figure, axes = plt.subplots()
    for x, name in enumerate(("Sampling sensor", "Threshold controller", "Flow drive"), 1):
        axes.text(x, 1, name)
    axes.set(xlim=(0, 5), ylim=(0, 2))
    file = folder / "plain-matplotlib.png"
    figure.savefig(file)
    plt.close(figure)
    with Image.open(file) as image:
        assert image.format == "PNG"
    return {"editable_text": 0, "traceable_ids": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, help="Only materialize raw cases and runnable specifications")
    parser.add_argument("--keep", type=Path, help="Preserve the local benchmark files")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="schematic-bench-") as folder:
        work = args.prepare or args.keep or Path(folder)
        scores = {}
        for file in sorted((Path(__file__).parent / "cases").glob("*.json")):
            location = work / file.stem
            fixture = read_json(file)
            spec = materialize(fixture, location)
            if args.prepare:
                continue
            start = time.perf_counter()
            result = cli(spec)
            elapsed = round(time.perf_counter() - start, 3)
            assert result.returncode == 0, (file.stem, result.stdout, result.stderr)
            scores[file.stem] = {**validate_case(fixture, location), "wall_seconds": elapsed}
            print(json.dumps({file.stem: scores[file.stem]}, ensure_ascii=False), flush=True)
        if not args.prepare:
            template = read_json(Path(__file__).parent / "cases/mechanism.json")
            checks = materialize(template, work / "acceptance")
            assert cli(checks).returncode == 0
            print(json.dumps({"acceptance": negative_cases(checks), "plain_matplotlib_png": compare_png(work),
                              "export_formats": export_cases(template, work / "extra-exports")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
