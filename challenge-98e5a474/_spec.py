"""Read and validate a single diagram, chart, or revision specification."""

import math
from pathlib import Path

from _common import read_json


from relations import KINDS, UNDIRECTED
FORMATS = {"svg", "pdf", "png", "tiff", "eps"}
STATES = {"missing_source", "undeterminable", "execution_failed"}


class SpecError(ValueError):
    def __init__(self, errors):
        super().__init__("\n".join(errors))


def valid_id(value):
    return isinstance(value, str) and bool(value) and not any(c.isspace() for c in value)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def input_file(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("path is outside inputs")
    return path


def items(spec):
    """Yield the public content and its JSON path for validation and provenance."""
    for collection, kind in (("entities", "entity"), ("relations", "relation"), ("groups", "group"),
                             ("series", "series"), ("edits", "edit")):
        for index, row in enumerate(spec.get(collection, [])):
            yield f"spec.{collection}[{index}]", kind, row


def validate_source(source, path, error):
    if not isinstance(source, dict):
        error(path, "expected a source object")
        return
    for name in ("file", "quote"):
        if not nonempty(source.get(name)):
            error(f"{path}.{name}", "expected nonempty text")
    selectors = sum(key in source for key in ("page", "record", "pointer"))
    if selectors > 1:
        error(path, "choose one of page, record, or pointer")
    for name in ("page", "record"):
        if name in source and (type(source[name]) is not int or source[name] < 1):
            error(f"{path}.{name}", "expected a positive 1-based integer")
    if "record" in source and not nonempty(source.get("column")):
        error(f"{path}.column", "a CSV record needs its column")
    if "pointer" in source and (not isinstance(source["pointer"], str)
                                or (source["pointer"] and not source["pointer"].startswith("/"))):
        error(f"{path}.pointer", 'expected a JSON Pointer beginning with "/" or the empty root pointer')


def check_diagram(spec, error):
    entities = {row["id"] for row in spec["entities"] if valid_id(row.get("id"))}
    groups = {row["id"] for row in spec["groups"] if valid_id(row.get("id"))}
    if not entities:
        error("spec.entities", "provide at least one entity")
    used = set()
    for path, kind, row in items(spec):
        if kind not in {"entity", "group", "relation"} or not valid_id(row.get("id")):
            continue
        name = row["id"]
        if name in used or name in {"title", "legend", "legend-title", "membership-root"} or name.startswith("legend-"):
            error(path + ".id", f"duplicate or reserved ID {name!r}")
        used.add(name)
        if kind == "relation":
            for key in ("from", "to"):
                if not valid_id(row.get(key)) or row[key] not in entities:
                    error(f"{path}.{key}", f"{row.get(key)!r} is not an entity (available: {', '.join(sorted(entities))})")
            if row.get("type") not in KINDS:
                error(path + ".type", f"choose one of {', '.join(KINDS)}")
            if "feedback" in row and type(row["feedback"]) is not bool:
                error(path + ".feedback", "expected a boolean")
            if row.get("feedback") and isinstance(row.get("type"), str) and row["type"] in UNDIRECTED:
                error(path + ".feedback", "feedback requires a direction")
        if kind == "group":
            members = row.get("members")
            if not isinstance(members, list) or not members or not all(valid_id(item) for item in members):
                error(path + ".members", "expected a nonempty list of IDs")
            elif len(set(members)) != len(members) or set(members) - (entities | groups) or name in members:
                error(path + ".members", "members must be distinct declared entities or other groups")
    for name in used:
        if f"{name}-label" in used:
            error("spec", f"{name}-label conflicts with the generated label ID for {name}")
    layout = spec["layout"]
    if isinstance(layout, dict):
        if layout.keys() != entities:
            error("spec.layout", "provide one position for each entity")
        for name, point in layout.items():
            if not isinstance(point, list) or len(point) != 2 or not all(number(v) and 0 <= v <= 1 for v in point):
                error(f"spec.layout.{name}", "expected two normalized coordinates in [0, 1]")
    elif layout not in ("auto", "rows"):
        error("spec.layout", 'use "auto", "rows", or explicit entity coordinates')


def load(path):
    path = path.resolve()
    spec = read_json(path)
    if not isinstance(spec, dict):
        raise SpecError(["spec: expected a JSON object"])
    errors = []

    def error(key, reason):
        errors.append(f"{key}: {reason}")

    mode = spec.get("mode")
    if mode not in ("diagram", "chart", "edit"):
        error("spec.mode", "choose diagram, chart, or edit")
    defaults = {"case": "/input/case.json", "inputs": "/input", "deliver_to": "/app/output"}
    for name, default in defaults.items():
        value = spec.get(name, default)
        if not nonempty(value):
            error(f"spec.{name}", "expected a path")
            value = default
        spec[name] = (path.parent / value).resolve()
    if not spec["case"].is_file():
        error("spec.case", "case JSON file does not exist")
    if not spec["inputs"].is_dir():
        error("spec.inputs", "input directory does not exist")
    if spec["deliver_to"].exists() and not spec["deliver_to"].is_dir():
        error("spec.deliver_to", "expected a directory")
    spec.setdefault("stem", "figure")
    stem = spec["stem"]
    if not valid_id(stem) or any(c in stem for c in '/\\:*?"<>|') or stem in (".", ".."):
        error("spec.stem", "expected a single safe filename stem")
    spec.setdefault("status", "partial")
    if spec["status"] not in ("partial", "complete"):
        error("spec.status", "choose partial or complete")
    spec.setdefault("layout", "auto")
    for name in ("fields", "export"):
        value = spec.setdefault(name, {})
        if not isinstance(value, dict):
            error(f"spec.{name}", "expected an object")
            spec[name] = {}
    export = spec["export"]
    formats = export.setdefault("formats", ["svg", "pdf", "png"])
    if not isinstance(formats, list) or not formats or not all(isinstance(f, str) and f in FORMATS for f in formats):
        error("spec.export.formats", "select one or more of svg, pdf, png, tiff, eps")
    elif len(formats) != len(set(formats)):
        error("spec.export.formats", "formats must be distinct")
    dpi = export.setdefault("dpi", 300)
    if type(dpi) is not int or dpi <= 0:
        error("spec.export.dpi", "expected a positive integer")
    if "width_mm" in export and (not number(export["width_mm"]) or export["width_mm"] <= 0):
        error("spec.export.width_mm", "expected a positive finite width in mm")
    for name in ("title", "notes", "journal", "font", "xlabel", "ylabel"):
        if name in spec and not isinstance(spec[name], str):
            error(f"spec.{name}", "expected text")
    for name in ("entities", "groups", "relations", "series", "edits", "uncertain"):
        value = spec.setdefault(name, [])
        if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
            error(f"spec.{name}", "expected an array of objects")
            spec[name] = []
    if spec.get("ledger"):
        spec["_inventory_path"]=(path.parent/spec["ledger"]).resolve()
        if "facts" in spec:
            raise ValueError("Choose ledger or inline facts")
        spec["facts"]=read_json(spec["_inventory_path"])
        del spec["ledger"]
    facts={f["fact_id"]:f for f in spec.get("facts",[])}
    for key, kind, row in items(spec):
        candidate=facts.get(row.get("fact_id",row.get("id")))
        if candidate and candidate.get("source_refs"):
            row.setdefault("source",candidate["source_refs"][0])
        if not valid_id(row.get("id")):
            error(key + ".id", "expected a nonempty ID without whitespace")
        if kind in {"entity", "group", "series"} and not nonempty(row.get("label")):
            error(key + ".label", "expected nonempty label text")
        if kind == "relation" and "label" in row and row["label"] is not None and not isinstance(row["label"], str):
            error(key + ".label", "expected text or null")
        validate_source(row.get("source"), key + ".source", error)
    for i, row in enumerate(spec["uncertain"]):
        if not isinstance(row.get("category"), str) or row["category"] not in STATES:
            error(f"spec.uncertain[{i}].category", "choose missing_source, undeterminable, or execution_failed")
        if not nonempty(row.get("note")):
            error(f"spec.uncertain[{i}].note", "expected nonempty text")
    if mode == "diagram":
        check_diagram(spec, error)
    if mode == "chart":
        if not spec["series"]:
            error("spec.series", "provide at least one series")
        identifiers = [row["id"] for row in spec["series"] if valid_id(row.get("id"))]
        if len(identifiers) != len(set(identifiers)):
            error("spec.series", "series IDs must be distinct")
        for i, row in enumerate(spec["series"]):
            for key in ("csv", "x", "y"):
                if not nonempty(row.get(key)):
                    error(f"spec.series[{i}].{key}", "expected nonempty text")
            if row.get("kind", "scatter") not in ("scatter", "line"):
                error(f"spec.series[{i}].kind", "choose scatter or line")
            if not isinstance(row.get("where", {}), dict):
                error(f"spec.series[{i}].where", "expected a column to value map")
        for key in ("xlabel", "ylabel"):
            if not nonempty(spec.get(key)):
                error("spec." + key, "provide the axis label and units where applicable")
    if mode == "edit":
        original = spec.get("original")
        try:
            spec["original"] = input_file(spec["inputs"], original) if nonempty(original) else None
            if not spec["original"] or not spec["original"].is_file() or spec["original"].suffix.casefold() != ".svg":
                raise ValueError("expected an existing SVG in inputs")
        except ValueError as exc:
            error("spec.original", str(exc))
        protected = spec.setdefault("protected", [])
        if not isinstance(protected, list) or not all(valid_id(s) for s in protected):
            error("spec.protected", "expected a list of SVG IDs")
        for i, edit in enumerate(spec["edits"]):
            if "bar" in edit:
                if not isinstance(edit["bar"], dict) or not isinstance(edit.get("old"), dict):
                    error(f"spec.edits[{i}].bar", "provide bar calibration and previous geometry")
            elif not nonempty(edit.get("field")) or "new" not in edit or "old" not in edit:
                error(f"spec.edits[{i}]", "provide a field, old value, and new value")
        table = spec.get("table_sync")
        if table is not None and (not isinstance(table, dict) or not nonempty(table.get("csv"))
                                  or not isinstance(table.get("mapping"), dict)):
            error("spec.table_sync", "expected csv and mapping")
        elif table is not None and "protected" in table["mapping"]:
            bound = table["mapping"]["protected"]
            if not isinstance(bound, list) or not all(valid_id(s) for s in bound):
                error("spec.table_sync.mapping.protected", "expected a list of SVG IDs")
        if not spec["edits"] and not table:
            error("spec.edits", "provide at least one edit or a table_sync")
    if errors:
        raise SpecError(errors)
    return spec
