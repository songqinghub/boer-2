# Editable, source-linked diagrams

Use Python 3.10+ with Pillow and PyMuPDF. An available Inkscape or CairoSVG renderer may be used first; PDF inspection then uses PyMuPDF or pypdf. Layout and SVG creation run locally with the standard library. Run the fictional calibration example from this directory:

```sh
python figure.py example.json demo
python figure.py example.json review --audit-svg demo/figure.svg
```

A successful first command writes editable `figure.svg`, `figure-model.json` with the original input bytes, `figure.pdf`, `figure.png` and `figure-audit.json`. The second reads back the actual SVG and writes `review/readback.json`. It checks this renderer's SVG structure and uses regenerated model geometry as the expectation. A manually rearranged drawing needs visual review and an updated model or edit record.

## Input

| Field | Meaning |
|---|---|
| `title` | Visible title |
| `nodes` | One to 36 nodes per panel. Each needs a unique string `id`, a visible `label`, and a `source` locator such as a filename, PDF page and panel. Optional `group` selects a fill with a legend key; `shape: square` selects square corners; `order` sets within-layer priority. |
| `edges` | Each relationship needs `from`, `to`, `kind` and `source`. Optional `label` records medium, condition or other annotation in the numbered key. `from_side` and `to_side` accept left, right, top or bottom to constrain diagram geometry. |

Use `activation`, `transport`, `signal`, `dependency` or `sequence` for documented directional relationships; `inhibition` uses a terminal bar. `physical` denotes a physical connection. `association` denotes an established association. Other nonempty kinds retain their own text in the key and carry no directional symbol. If evidence does not establish any relationship, leave it out and report the uncertainty. A side specifies a drawing attachment, not a named scientific port. Labels and source locators come from the work order. The skill does not independently read the source behind a locator.

## Layout and audit

Directed cycles share a layer. The renderer orders nodes within layers using neighboring ranks, sizes the boxes from the labels, and searches an obstacle-expanded orthogonal visibility graph. Search costs incorporate length, bends and existing line usage. Loops, return legs and parallel relations get separate boundary attachments. These choices produce a schematic; dimensions and spatial positions of a physical device require source-specific geometry. Congested drawings may still have line crossings or overlapping runs. Inspect them at the delivery size and split panels where appropriate.

Editable node, edge and label groups have stable IDs for a fixed input order. SVG readback checks the actual box boundaries, polylines and terminal geometry; each relation is tied to its originating evidence. The machine-readable audit lists positions, paths, source locators, export status and file hashes. It covers generated geometry; scientific correctness, font substitution and visual readability need source and preview inspection. An invalid model fails with exit code 2. Partial render or failed geometric audit returns 1 and records the available evidence. Use a separate output directory per version.

The layer-ordering heuristic draws on [Gansner et al. (1993)](https://graphviz.org/documentation/TSE93.pdf). The rectangle-obstacle and bend-aware search draws on [Wybrow, Marriott and Stuckey](https://users.monash.edu/~mwybrow/papers/wybrow-gd-2009.pdf).

## Evidence and ports

Use Python 3.10+, Pillow >=9.1 and PyMuPDF. JSON Schema checks additionally use jsonschema. Install missing packages with python -m pip install Pillow PyMuPDF jsonschema when the environment permits. All examples are fictional. Use a fresh directory per attempt.

    python figure.py ports.json demo-ports
    python figure.py ports.json review-ports --audit-svg demo-ports/figure.svg

The second output of the meter connects to the logger. Check that the line begins at 75 percent on the right, ends halfway down the left, has one arrow and both literal quotes occur in fixture.txt. The coordinates are layout choices. Use --case case.json on the first command for print settings. The original example.json still works.

A node may have ports with unique local id, label, side and offset between 0 and 1 inclusive, measured from top or left. Supply direction input/output/bidirectional/unknown. position_basis defaults to layout. Use source only for a documented position. Only specify positive integer capacity or enforce_direction=true with an explicit source or task constraint. Each incident endpoint consumes one slot. A port reference from_port or to_port must agree with any explicit side. A physical edge may have flow with direction forward/reverse/unknown relative to the connection order and medium. Give the flow its own source or evidence_ids for a known direction. Reverse swaps the rendered endpoints, preserving the input JSON. Unknown flows remain undirected. Port direction never creates flow.

Nodes, ports, edges and flows accept source or evidence_ids. Each evidence record has evidence_id, source_id, quote, locator and supports (direct, partial, ambiguous, none, conflict). Use distinct records for competing statements. Locator file paths resolve relative to the model, with optional page, paragraph (blank-line separated), row and column (CSV/TSV including header), all one-based. PDF page matching requires readable text. For figure, region or ocr=true expect manual review. A locator-only reference still needs human interpretation. Check negation, time and subject. Explicit weak or conflicting evidence blocks full status. Do not include unsupported connections as facts. Exit 0 indicates technical rendering, 1 partial, 2 invalid input. Check routing-failure.json if fixed ports cannot route.

## Edit and verify

    python edit_svg.py demo-ports/figure.svg ops.json revision
    python edit_svg.py demo-ports/figure.svg ops.json reviewed --compare revision/edited.svg

Example ops.json for an explicitly authorized shorter name (also review any repeated legend text separately):

    [{"target_id":"label-1-1","property":"text","old_value":"Meter","new_value":"M1","reason":"Authorized abbreviation"}]

Use a new destination. changes.json records hashes and exceptions. Only stable, simple SVG leaves are editable. Attribute values are strings. Allowed properties include fill/stroke (#RRGGBB or none), stroke-width, opacity, visibility, font-size and font-weight. insert_after takes null then a named SVG leaf XML string with namespace. delete takes the SHA-256 of the parsed leaf serialized with ElementTree.tostring after default SVG namespace registration, then null. Only authorize those when a work order explicitly requires them. Comparison checks the entire expected XML tree including transforms, references, text, order and parentage. Unsupported CSS, linked content, nested viewports and shared resource edits require native review. Structural agreement cannot certify visual equivalence. Inspect renders for collisions and missing labels. For simple supported artwork re-export with artwork.export_previews(Path('revision/edited.svg'), Path('revision/edit.pdf'), Path('revision/edit.png'), dpi=300) using pathlib.Path and the requested density. Confirm the backend preserves all symbols.

## Delivery

Use top-level, print or export keys dpi, width_px, height_px, width_mm, height_mm, aspect_ratio (numeric width/height), font, color_mode (Pillow mode), editable (boolean), formats (list of extensions without dots). One dimension preserves aspect. Two use centered fitting. Explicit font checks use the first PDF page's font names. Check glyphs, embedded fonts and color profiles manually. Unspecified density defaults to 240. Resolve prose-only requirements into a separate print settings file for --case, and keep the original work order for final checks.

    python delivery.py case.json output/result.json

Checks case_id, output_contract as required field list or a self-contained JSON Schema, required_files and paths, SVG parsing, PDF and PNG dimensions and specified formats. A field list alone carries no type information. Unsupported schemas or ambiguous file mappings need manual review. Use relative file paths inside the result directory. Work files are not replacements for the original contract. Never publish a stale preview from a previous run.
