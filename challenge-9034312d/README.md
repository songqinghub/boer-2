# Apparatus workflow drawing · 1.1
Install this directory intact at /skills/weekly-skill (submission root /app/submission). Read SKILL.md first. Use Python >=3.10 with Matplotlib >=3.8 (python -m pip install "matplotlib>=3.8" in a permitted environment). No network or model calls by the command. Standard library under PSF terms and Matplotlib under its PSF-based license, installed separately. No bundled fonts, papers, icons or other implementations. Base entry supplied by the commissioning user, extended for this release, renderer and fictional example independently written for this package. Use authorized source material and fonts, preserve required credits. The operator needs local vector editing and PDF/PNG viewing capability of their choice.

## Interface before modeling
From the installation directory run `python figure.py INPUT.json DESTINATION_DIR` (-h for help). In production use the absolute script path from /app/work. Read a UTF-8 object:
* title defaults to Scientific figure only if absent. nodes is an array of 1–36 objects. Give each a unique truthy id (prefer stable strings), truthy label and source. Optional group controls sort, tint and repeated caption, order controls sort, shape square alone gives sharp corners.
* edges defaults to [] when omitted, not null. Each entry needs from and to matching node IDs, a truthy kind and its own truthy source. Optional label appears in the key. Give sources as file + effective revision + page/panel/section/row and column. Preserve functions, interfaces, uncertain links, units and changes in additional fields or allowed records as needed. Extra coordinates and ports are preserved but ignored by layout. No trimming, evidence checks, type repair or closed kind list. Mixed IDs can fail comparison or collide as JSON keys.
* Each invocation recomputes strongly connected components over **all** ordered edges including undirected marks and duplicates. Longest predecessor depth on the condensed graph sets columns starting at zero. Sort within each by strings of group then order (missing empty, null None, 10 before 2), then original ID. Split larger inputs yourself with cross-panel references. No automatic routing around obstacles. Use separate editable artwork for spatial apparatus and a native copy for a local edit.
* Solid filled arrows: activation #25745c, transport #257ba3, signal #8d5d23, dependency or sequence #586971, unknown #555f6a. Solid bracket inhibition #ad454b. Solid unheaded physical #555f6a. Dashed unheaded association #747b82. Dashed filled arrow hypothesis #555f6a. Case sensitive. Match line number n to the nth edge and key entry (1-based), not step order.
* Canvas in inches = max(10,3.4 columns + 1.6) by max(4.2,1.55 peak rows + 2.3), built at 180 dpi. Fixed 2.35 by 0.90 boxes, wrap at 22 characters, 12 pt below 38 characters else 10. First registered Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, SimHei, WenQuanYi Zen Hei or environment default. Check actual glyphs, math rendering, long labels, hidden skip edges, cycles and overlapping numbers. Tight crop with 0.12 inch margins changes final size. Meet special specifications separately and recheck.

## Installation example only
`python figure.py example.json demo` uses a fictional archive exercise. Expected stdout:
`{"status": "rendered", "output": "demo", "nodes": 3, "edges": 2}`

In order: figure.svg (live text and paths), figure.pdf (vector), figure.png (240 dpi), figure-model.json (byte copy unless already same path), figure-audit.json (counts, nominal lower left positions, unwrapped legend, raw model SHA-256, node source_locators). Edge evidence stays in the model. Copy figure-model.json to revision.json, change supported facts and locators, run `python figure.py revision.json revision-out` and compare both sets. In an SVG editor ungroup as needed on a copy and select text or paths individually. IDs need not match model IDs. Manual edits never update JSON or sibling exports. Preserve original native objects when editing.

Help exits 0, usage errors 2, normal exceptions 1 on stderr. Bad count, IDs, missing labels/sources or invalid links stop before creating output. Disk errors can leave mixed generations without a receipt. Check freshness, fix the cause and use a clean destination. Font warnings can accompany success. The audit describes calculations only. Inspect exports, record source checks and write the actual contract result yourself.

## Review only the relevant part of the job

The normal route command also gives the SVG stable selection targets within a model. node-N, label-N and group-N use the original 1-based node array index, edge-N and number-N use the edge index. After array reordering consult the new model. The optional stderr review message (first 12 risks and total) points to measured label overflow, arrows intersecting unrelated box bounds, self loops and shared number positions. This examines Matplotlib geometry in the same process, not a readback. Bounds include corners. A warning may be cosmetic and silence does not certify an export. Compare the actual file with the source, shorten only supported wording or revise grouping as needed. Do not remove a prerequisite to clear a warning.

Two narrow SVG aids use only the Python standard library. In /app/work write your own JSON based on the originals. Use either action only where it saves work. Paths below assume installation, JSON reports go to stdout. Diagnostics stay in work. No model calls, dependency installs, implicit conversions, external data fetching or mandatory extra passes. If inapplicable, use a suitable native editor and inspect directly.

### Check declared interfaces in an apparatus you drew

`python /skills/weekly-skill/vector.py bench.svg wiring.json`

```json
{"ports":{"a":{"xy":[20,30],"role":"out","source":"sheet 3 A"},"b":{"xy":[80,30],"role":"in","source":"sheet 3 B"}},"links":[{"id":"wire","from":"a","to":"b","kind":"signal","source":"sheet 3 row 6","tip":"arrow"}]}
```

Fictional coordinates. Name two circle IDs and an absolute SVG line or polyline ID using the same user units. Coordinates describe your drawing, not an inferred installation. Roles in/out/both/unknown refer to documented direction. Unknown remains unresolved. For directed signal, transport, dependency, sequence or activation, use tip for a three-point polygon ID (first vertex at target, base behind it on both sides of the last segment), or marker for a marker-end definition ID. Only the reference is checked for markers. Physical and association admit either endpoint order with no marker. No transforms, CSS classes or inline styles on checked shapes or their ancestors. This is not a visibility test. Check stylesheet effects, hidden objects, missing or extra lines, spatial meaning and visible arrowheads yourself. Do not invent ports or convert an existing drawing for this check.

### Edit only specified simple text

`python /skills/weekly-skill/vector.py original.svg patch.json revised.svg`

```json
{"edits":[{"id":"channel","before":"A","after":"B","source":"revision 2 §3"},{"id":"reading","before":"1.2","cell":{"file":"run.csv","key":"Run","row":"A","column":"Time (s)"},"source":"run.csv A, Time (s)"}]}
```

For a heading use a cell with file, column and "header":true. CSV is UTF-8, relative to the JSON, with unique exact headings and one exact key match. Copy raw text without rounding or unit conversion. Check column meaning, series, error definition and the visible unit separately. When there is no ID, ordinal is a 1-based index among all SVG text elements in document order, including definitions. Confirm the object before using this fallback. Each target needs the exact old value and exactly one after or cell. Verify authorization for all edits. Use simple UTF-8 SVG without DTD, nested spans or shared instances at the target. Keep the original. The command writes a new file exclusively after checking every change, preserves other bytes and records hashes, changed objects and CSV record/column positions. Complex text, existing targets on disk, missing inputs or ambiguous rows require review. Failure exits nonzero. Check any partial output after an I/O error. Regenerate required previews from the revised native source and inspect both versions. Never use a text correction alone to update a plotted value that also controls geometry.

### Method notes

Independently implemented. The design review considered [interface and table binding](https://github.com/aotedijia/zzuboer2/tree/84985479ffa9edfc6b713ec5ee870bea45fc950d/challenge-9034312d), [preservation of untouched SVG objects](https://github.com/Pebble521/zzu2/tree/b07d40295f9bfd3d866d7ae7d72361a703e8a1cd/04) and [geometry inspection](https://github.com/lishenginzzu/apparatus-route-diagram-skill/tree/8788a14aaaf4e711b7770f5930b69fdb345d3a5b). No external code or artwork is bundled.
