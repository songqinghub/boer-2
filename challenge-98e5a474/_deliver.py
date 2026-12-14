"""Export, measure, and publish a validated set of deliverables."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops

from _common import SVG_NS, file_hash, local_name, parse_svg, read_json, write_json
from _svgdraw import EAST_ASIAN
from svg_proof import item_hashes, svg_page_size
from verify import accepts, install_result, required_fields, validate


VERSION = "3.0"
PRESETS = Path(__file__).with_name("resources") / "export-presets.json"


def local_command(name, args):
    executable = shutil.which(name)
    if executable is None:
        raise FileNotFoundError(f"{name} is unavailable")
    return subprocess.run([executable, *map(str, args)], check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=45)


def mupdf_native_labels(root):
    """Preserve CJK text via an embedded PDF font when MuPDF converts the SVG."""
    if root.get("data-layout") != "native":
        return []
    rows = []
    body = next((node for node in root if local_name(node) == "g" and node.get("transform")), None)
    offset = float(body.get("transform").removeprefix("translate(0 ").removesuffix(")")) if body is not None else 0
    shifted = set(body.iter()) if body is not None else set()
    parents = {child: parent for parent in root.iter() for child in parent}
    for node in list(root.iter()):
        if local_name(node) != "text" or not EAST_ASIAN.search("".join(node.itertext())):
            continue
        shift = offset if node in shifted else 0
        x, y = float(node.get("x", 0)), float(node.get("y", 0)) + shift
        size = float(node.get("font-size", root.get("font-size", 11)))
        for child in list(node) or [node]:
            row_x = float(child.get("x", x))
            y += float(child.get("dy", 0))
            rows.append((row_x, y, size, node.get("text-anchor") == "middle", "".join(child.itertext())))
        parents[node].remove(node)
    return rows


def to_pdf(svg, pdf):
    root = parse_svg(svg).getroot()
    for node in root.iter():
        if local_name(node) in {"image", "use"}:
            href = node.get("href") or node.get("{http://www.w3.org/1999/xlink}href", "")
            if href and not href.startswith(("#", "data:")):
                raise ValueError("Embed externally referenced SVG resources before export.")
    if shutil.which("inkscape"):
        try:
            local_command("inkscape", [svg, "--export-type=pdf", f"--export-filename={pdf}"])
            if pdf.is_file() and pdf.stat().st_size:
                return "Inkscape"
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        import cairosvg

        cairosvg.svg2pdf(url=str(svg), write_to=str(pdf))
        return "CairoSVG"
    except (ImportError, OSError, ValueError):
        import fitz

        rows = mupdf_native_labels(root)
        if rows:
            ET.register_namespace("", SVG_NS)
        with fitz.open(stream=ET.tostring(root, encoding="utf-8") if rows else svg.read_bytes(), filetype="svg") as document:
            converted = document.convert_to_pdf()
        if not rows:
            pdf.write_bytes(converted)
            return "MuPDF"
        with fitz.open(stream=converted, filetype="pdf") as document:
            page = document[0]
            width, height = map(float, (root.get("width"), root.get("height")))
            x_scale, y_scale = page.rect.width / width, page.rect.height / height
            font = fitz.Font("cjk")
            writer = fitz.TextWriter(page.rect)
            for x, y, size, centered, label in rows:
                size *= y_scale
                anchor = x * x_scale - (font.text_length(label, fontsize=size) / 2 if centered else 0)
                writer.append((anchor, y * y_scale), label, font=font, fontsize=size)
            writer.write_text(page, color=(.094, .161, .2))
            document.subset_fonts()
            pdf.write_bytes(document.tobytes(garbage=3, deflate=True))
        return "MuPDF"


def size_pdf(pdf, width_mm):
    if width_mm is None:
        return
    import fitz

    width = width_mm * 72 / 25.4
    with fitz.open(pdf) as original:
        old = original[0].rect
        if abs(old.width - width) < 0.035:
            return
        with fitz.open() as scaled:
            page = scaled.new_page(width=width, height=old.height * width / old.width)
            page.show_pdf_page(page.rect, original, 0)
            data = scaled.tobytes(garbage=3, deflate=True)
    pdf.write_bytes(data)


def rasterize(pdf, png, dpi):
    try:
        local_command("pdftoppm", ["-f", 1, "-l", 1, "-singlefile", "-r", dpi, "-png", pdf, png.with_suffix("")])
    except (OSError, subprocess.SubprocessError):
        import fitz

        with fitz.open(pdf) as document:
            document[0].get_pixmap(dpi=dpi, alpha=False).save(png)
    with Image.open(png) as image:
        rgb = image.convert("RGB")
        if ImageChops.difference(rgb, Image.new("RGB", rgb.size, "white")).getbbox() is None:
            raise ValueError("The PDF preview contains no visible ink")


def export_all(spec, art, work):
    svg = art["svg"]
    stem = spec["stem"]
    pdf, png = work / f"{stem}.pdf", work / f"{stem}.png"
    renderer = art.get("renderer") or to_pdf(svg, pdf)
    size_pdf(pdf, spec["export"].get("width_mm"))
    dpi = spec["export"]["dpi"]
    rasterize(pdf, png, dpi)
    outputs = {"svg": svg, "pdf": pdf, "png": png}
    if "tiff" in spec["export"]["formats"]:
        outputs["tiff"] = target = work / f"{stem}.tiff"
        with Image.open(png) as image:
            image.convert("RGB").save(target, compression="tiff_lzw", dpi=(dpi, dpi))
    if "eps" in spec["export"]["formats"]:
        outputs["eps"] = target = work / f"{stem}.eps"
        local_command("pdftops", ["-eps", pdf, target])
        with target.open("rb") as stream:
            if b"EPSF" not in stream.readline():
                raise ValueError("pdftops did not produce an EPS file")
    protection = None
    if spec["mode"] == "edit":
        original = spec["original"]
        old, new = item_hashes(original), item_hashes(svg)
        changed = [name for name in spec["protected"] if name not in old or old[name] != new.get(name)]
        if changed:
            raise ValueError("Protected SVG elements changed: " + ", ".join(changed))
        protection = {"protected": spec["protected"], "protected_changes": changed, "original_sha256": file_hash(original)}
        with TemporaryDirectory(dir=work) as sandbox:
            before = Path(sandbox)
            old_pdf, old_png = before / "before.pdf", before / "before.png"
            old_renderer = to_pdf(original, old_pdf)
            size_pdf(old_pdf, spec["export"].get("width_mm"))
            rasterize(old_pdf, old_png, dpi)
            with Image.open(old_png) as first, Image.open(png) as second:
                if old_renderer == renderer and first.size == second.size:
                    diff = ImageChops.difference(first.convert("RGB"), second.convert("RGB"))
                    protection["changed_bounds"] = diff.getbbox()
                    diff.save(work / "difference.png")
                    from svg_proof import protected_pixels
                    protection["region"]=protected_pixels(original,spec["protected"],before,first,second,spec["export"].get("width_mm"),dpi)
                else:
                    protection["diff_note"] = "Rendered page size or renderer differs"
    return outputs, renderer, protection


def pdf_fonts(pdf):
    try:
        lines = local_command("pdffonts", [pdf]).stdout.splitlines()
    except (OSError, subprocess.SubprocessError) as error:
        return {"status": "unavailable", "reason": str(error)}, None
    entries = []
    for line in lines[2:]:
        parts = line.split()
        if len(parts) >= 8 and all(value in {"yes", "no"} for value in parts[-5:-2]):
            entries.append({"name": parts[0], "embedded": parts[-5] == "yes"})
    return entries, all(row["embedded"] for row in entries) if entries else None


def compliance(spec, art, exports, renderer):
    import fitz

    svg = parse_svg(art["svg"]).getroot()
    text_count = sum(local_name(node) == "text" for node in svg.iter())
    id_count = sum(bool(node.get("id")) for node in svg.iter())
    with fitz.open(exports["pdf"]) as document:
        page = document[0]
        size = [round(value * 25.4 / 72, 3) for value in (page.rect.width, page.rect.height)]
        spans = [item for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
                 for line in block.get("lines", []) for item in line["spans"] if item["text"].strip()]
        sizes = sorted({round(item["size"], 2) for item in spans})
        families = sorted({item["font"] for item in spans})
        image_spaces = sorted({image[5] for image in page.get_images() if image[5]})
        pdf_text = re.sub(r"\s+", "", page.get_text())
    embedded, embedded_pass = pdf_fonts(exports["pdf"])
    dpi = spec["export"]["dpi"]
    with Image.open(exports["png"]) as image:
        pixels, measured, mode = list(image.size), image.info.get("dpi"), image.mode
    expected_width = spec["export"].get("width_mm")
    records = []

    def add(name, seen, expected, ok=None):
        records.append({"check": name, "observed": seen, "expected": expected, "pass": ok})

    add("renderer", renderer, "local SVG or Matplotlib PDF renderer", True)
    add("font_embedding", embedded, "embedded fonts for PDF text", embedded_pass)
    add("page_mm", size, expected_width, None if expected_width is None else abs(size[0] - expected_width) <= .15)
    add("png_pixels", pixels, [round(value * dpi / 25.4) for value in size],
        all(abs(pixel - value * dpi / 25.4) <= 1.5 for pixel, value in zip(pixels, size)))
    add("preview_dpi", list(measured) if measured else {"status": "unavailable", "reason": "PNG has no DPI metadata"}, dpi,
        all(abs(value - dpi) < 1 for value in measured) if measured else None)
    add("color", {"png": mode, "pdf_image_spaces": image_spaces}, "inspect PDF vector colors separately")
    add("editable_svg", {"text": text_count, "named_objects": id_count}, "editable SVG shapes and text where applicable", True)
    add("pdf_text_points", sizes, "recorded physical font size")
    add("pdf_font_families", families, "recorded PDF font selection")
    cjk = [(node.get("id"), re.sub(r"\s+", "", "".join(node.itertext()))) for node in svg.iter()
           if local_name(node) == "text" and EAST_ASIAN.search("".join(node.itertext()))]
    if cjk:
        missing = [{"id": identifier, "text": label} for identifier, label in cjk if label not in pdf_text]
        add("pdf_cjk_text_readback", {"checked": len(cjk), "missing": missing}, "all CJK labels in PDF text", not missing)
    for warning in art.get("font_warnings", []):
        add("font_fallback", warning, "inspect rendered characters", None)
    for kind in ("tiff", "eps"):
        if kind in exports:
            seen = {}
            if kind == "tiff":
                with Image.open(exports[kind]) as image:
                    seen = {"pixels": list(image.size), "mode": image.mode,
                            "dpi": [float(dpi) for dpi in image.info.get("dpi", ())],
                            "compression": image.info.get("compression")}
            else:
                seen = {"signature": "EPSF", "bytes": exports[kind].stat().st_size}
            add(kind, seen, "requested artifact", True)
    journal = spec.get("journal") or spec["export"].get("journal")
    if journal:
        preset = read_json(PRESETS).get(journal.strip().casefold())
        if not preset:
            add("journal_preset", {"status": "unavailable", "journal": journal}, "choose a supported preset or use the case requirements")
        else:
            rules = {"reference": preset["url"], "prescribed_case_width": expected_width,
                     "preset_width_mm": preset.get("widths_mm"), "minimum_pt": preset.get("min_pt"),
                     "width_range_mm": preset.get("width_range_mm"), "fonts": preset.get("fonts"),
                     "color": preset.get("color"), "preset_dpi": preset.get("raster_dpi"),
                     "paper_type": preset.get("applies_to")}
            if preset.get("secondary_url"):
                rules["secondary_reference"] = preset["secondary_url"]
            add("journal_preset", journal, rules)
            widths = preset.get("widths_mm", [])
            interval = preset.get("width_range_mm")
            if (widths or interval) and expected_width is None:
                fits = any(abs(size[0] - width) < 1 for width in widths)
                if interval:
                    fits |= interval[0] <= size[0] <= interval[1]
                add("journal_width", size[0], {"choices_mm": widths, "range_mm": interval}, fits)
            if sizes and "min_pt" in preset:
                add("journal_minimum_text", min(sizes), preset["min_pt"], min(sizes) >= preset["min_pt"] - .02)
    return records


def normalized(name):
    return re.sub(r"[-_]", "", name).casefold()


def as_type(value, rule):
    kinds = rule.get("type") if isinstance(rule, dict) else None
    if not kinds or accepts(value, kinds):
        return value
    if isinstance(kinds, str):
        kinds = [kinds]
    if "string" in kinds:
        if isinstance(value, dict) and "svg" in value:
            return value["svg"]
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if "array" in kinds:
        if isinstance(value, dict) and "svg" in value:
            return [value["svg"]]
        return [] if value is None else [value]
    if "object" in kinds and isinstance(value, list):
        return {"files" if all(isinstance(item, str) for item in value) else "items": value}
    return value


def build_result(case, spec, ledger, exports, checks, readback, changes, version):
    exceptions = {name: [] for name in ("missing_source", "undeterminable", "execution_failed", "needs_review")}
    for row in spec["uncertain"]:
        exceptions[row["category"]].append({key: value for key, value in row.items() if key != "category"})
    for row in ledger:
        if row["check"] == "review":
            exceptions["needs_review"].append({"id": row["id"], "note": row["reason"]})
    requested = [exports[kind].name for kind in spec["export"]["formats"] if kind != "svg"]
    if not requested:
        requested = [exports["png"].name]
    aliases = [
        (("editable_source",), {"svg": exports["svg"].name}),
        (("export_artifact",), requested),
        (("content_map", "sources", "provenance"), ledger),
        (("compliance_checks", "export_checks"), checks),
        (("exceptions", "uncertainty"), exceptions),
        (("change_log", "modifications", "edits"), changes),
        (("topology", "readback"), readback),
        (("version",), version),
        (("notes", "summary"), spec.get("notes", "")),
    ]
    lookup = {normalized(key): value for names, value in aliases for key in names}
    contract = case["output_contract"]
    required = required_fields(contract)
    properties = contract.get("properties", contract) if isinstance(contract, dict) else {}
    result = {"case_id": case["case_id"], "status": spec["status"]}
    missing = []
    for name in sorted((required | set(properties) | spec["fields"].keys()) - {"case_id", "status", "required", "properties", "type"}):
        if name in spec["fields"]:
            result[name] = spec["fields"][name]
        elif normalized(name) in lookup:
            rule = properties.get(name)
            value = as_type(lookup[normalized(name)], rule)
            result[name] = requested[0] if normalized(name) == "exportartifact" and isinstance(value, str) else value
        elif name in required:
            result[name] = None
            missing.append(name)
    if missing:
        result["status"] = "partial"
        if "exceptions" not in result and "uncertainty" not in result:
            result["unfilled_contract_fields"] = missing
    return result, missing


def deliver(work, spec, case, result, names):
    names = sorted(set(names))
    # The staged copy is verified before the first change to the delivery directory.
    validate(case, result, work.resolve(), names)
    output = spec["deliver_to"]
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".incoming-", dir=output) as folder:
        incoming = Path(folder)
        backup = incoming / "previous"
        backup.mkdir()
        for name in names:
            shutil.copy2(work / name, incoming / name)
        install_result(incoming, result)
        installed, previous = [], []
        try:
            for name in [*names, "result.json"]:
                target = output / name
                if target.is_symlink() or target.exists():
                    if not target.is_file() or target.is_symlink():
                        raise ValueError(f"Delivery path is not a regular file: {target}")
                    os.replace(target, backup / name)
                    previous.append(name)
                os.replace(incoming / name, target)
                installed.append(name)
        except (OSError, ValueError):
            for name in reversed(installed):
                (output / name).unlink(missing_ok=True)
            for name in previous:
                os.replace(backup / name, output / name)
            raise
