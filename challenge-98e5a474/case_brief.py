"""Inventory the case and locate literal evidence in source PDFs."""

import argparse
import re
from itertools import groupby
from pathlib import Path

from _common import read_json, write_json


def pointer_entries(value, location=""):
    if isinstance(value, (list, dict)) and value:
        entries = value.items() if isinstance(value, dict) else enumerate(value)
        for key, entry in entries:
            encoded = str(key).replace("~", "~0").replace("/", "~1")
            yield from pointer_entries(entry, f"{location}/{encoded}")
    else:
        yield location, value


def literal_pattern(term):
    body = re.escape(" ".join(term.split()))
    if re.match(r"[A-Za-z0-9]", term):
        body = r"(?<![A-Za-z0-9])" + body
    if re.search(r"[A-Za-z0-9]$", term):
        body += r"(?![A-Za-z0-9])"
    return re.compile(body, re.IGNORECASE)


def find_in_pdf(path, terms):
    import fitz

    counts = {term: {"total": 0, "hits": []} for term in terms}
    compiled = [(term, literal_pattern(term)) for term in terms]
    no_text = []
    with fitz.open(path) as document:
        if document.needs_pass:
            return {"issue": "password_required"}
        for page in document:
            words = page.get_text("words")
            if not words:
                no_text.append(page.number + 1)
            for _, members in groupby(words, key=lambda word: word[5]):
                offsets = []
                pieces = []
                offset = 0
                for word in members:
                    piece = word[4]
                    offsets.append((offset, offset + len(piece), word[:4]))
                    pieces.append(piece)
                    offset += len(piece) + 1
                phrase = " ".join(pieces)
                for term, pattern in compiled:
                    counter = counts[term]
                    for match in pattern.finditer(phrase):
                        counter["total"] += 1
                        if len(counter["hits"]) >= 12:
                            continue
                        start, stop = match.span()
                        bounds = fitz.Rect()
                        for left, right, coords in offsets:
                            if right > start and left < stop:
                                bounds.include_rect(fitz.Rect(coords))
                        display_box = bounds * page.rotation_matrix
                        counter["hits"].append({
                            "page": page.number + 1,
                            "box_display_pt": [round(v, 2) for v in display_box],
                            "context": phrase[max(0, start - 100):stop + 160],
                        })
        return {"pages": len(document), "pages_without_text": no_text, "matches": counts}


def inventory(root, terms):
    case = read_json(root / "case.json")
    result = {"case_id": case["case_id"], "output_contract": case["output_contract"],
              "workorder": [], "files": []}
    if terms:
        result["pdf_sources"] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        result["files"].append({"path": relative, "bytes": path.stat().st_size})
        suffix = path.suffix.casefold()
        if suffix == ".json" and "workorder" in path.name.casefold():
            for key, value in pointer_entries(read_json(path)):
                result["workorder"].append({"file": relative, "pointer": key, "value": value})
        if terms and suffix == ".pdf":
            try:
                result["pdf_sources"][relative] = find_in_pdf(path, terms)
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                result["pdf_sources"][relative] = {
                    "issue": str(error), "next": "Inspect original page with Poppler or OCR.",
                }
    return result


def render_requested_pages(root, requests, inventory_report, report_path):
    import fitz

    previews = []
    folder = report_path.parent / (report_path.stem + "-pages")
    for sequence, (name, selection) in enumerate(dict.fromkeys(map(tuple, requests)), 1):
        item = {"file": name, "selection": selection, "previews": []}
        previews.append(item)
        try:
            source = (root / name).resolve()
            if not source.is_relative_to(root) or source.suffix.casefold() != ".pdf":
                raise ValueError("Provide a PDF path relative to the input directory")
            relative = source.relative_to(root).as_posix()
            if selection == "hits":
                matches = inventory_report.get("pdf_sources", {}).get(relative, {}).get("matches", {})
                pages = sorted({hit["page"] for entry in matches.values() for hit in entry["hits"]})
                if not pages:
                    raise ValueError("No matching pages; pass a physical page number for a scanned page")
                if len(pages) > 3:
                    item["other_matching_pages"] = pages[3:]
                pages = pages[:3]
            else:
                pages = [int(selection)]
            with fitz.open(source) as document:
                for number in pages:
                    if not 1 <= number <= len(document):
                        raise ValueError(f"Physical page {number} is outside this PDF")
                    page = document[number - 1]
                    scale = min(2.4, 1800 / max(page.rect.width, page.rect.height))
                    folder.mkdir(parents=True, exist_ok=True)
                    dest = folder / f"source-{sequence}-page-{number}.png"
                    page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).save(dest)
                    item["previews"].append({"page": number, "png": dest.relative_to(report_path.parent).as_posix()})
        except (OSError, ValueError, RuntimeError) as error:
            item["issue"] = str(error)
    return previews


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--find", action="append", default=[])
    cli.add_argument("--page-preview", nargs=2, action="append", default=[], metavar=("PDF", "PAGE_OR_HITS"))
    options = cli.parse_args()
    terms = list(dict.fromkeys(term.strip() for term in options.find))
    if "" in terms:
        cli.error("--find needs a nonempty phrase")
    report = inventory(options.input, terms)
    if options.page_preview:
        try:
            report["page_previews"] = render_requested_pages(options.input.resolve(), options.page_preview, report, options.out)
        except ImportError:
            report["page_previews"] = [{"issue": "PyMuPDF is unavailable; inspect the source PDF with another local tool."}]
    report["inventory_fields"] = ["fact_id","fact_type","subject","predicate","object","direction","polarity","conditions","certainty","requirement","source_refs"]
    write_json(options.out, report)


if __name__ == "__main__":
    main()
