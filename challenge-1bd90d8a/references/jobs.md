# Job reference

Python 3.10+ standard library plus one installed SVG renderer as documented in method.md. No new runtime packages. Use paths relative to the job or absolute. Use one case_id from the actual case. Keep result.json outside version folders. Mechanical reports do not resolve scientific ambiguities.

## One chart

~~~json
{"task_type":"chart","case_id":"demo","chart_type":"line","source_files":["both.csv"],
 "data_mapping":{"group":"G","x":"T","y":"Y","unit":"V","x_unit":"d"},
 "filters":{"Unit":"d"},"x_axis":{"label":"Time","domain":[-0.1,2.1]},
 "sampling_plan":{"source":"plan.csv","group":"G","x":"T","x_unit":"d","connect":true},
 "export_config":{"formats":["png","pdf"]}}
~~~

Use CSV / first-header XLSX (sheet inside data_mapping or sampling_plan). Select bar, point or line. The original series_chart.py spec also works. Keep all row filters literal. Optional domains are numeric, increasing and must include every measurement and interval. Colors use exact group labels as keys. No implicit aggregation. Keep reported interval semantics in data_mapping.error.

Only supply sampling_plan when evidenced by a table and work order. One plan row per scheduled group and time. Use where to subset the plan independently. Time matches by exact rational conversion for ms, s, min, h and d. Identical units pass unchanged. Reject mismatches, duplicate times, off-plan readings and entire groups without usable readings. Blank scheduled values or absent rows break the line. Non-numeric readings are INVALID and never drawn. Zero is plotted. Other groups' slots are NOT_SCHEDULED and do not interrupt this series. Set connect false to suppress all segments. Without a schedule the legacy row order applies, and continuity remains unknown. Check raw values, plan locations, endpoint_cells and blocked_by in mapping.json. If a single panel includes only one series, still name its real grouping column.

## Panels

See examples/panels.json. Set task_type to panels. Specify panel_config with panels, cols and optional gap in pixels. Use 2–6 distinct panel_id values with ASCII letters, digits or hyphens, starting with a letter. Each panel recursively overrides only declared fields of the global job. Lists replace lists. Put panel-specific filters, x_axis and y_axis (unit, domain, label), legend_config.colors and style_overrides (title, width, height, font_family, font_size) in the relevant panel. Unit labels describe the actual measurements, never convert values by renaming an axis. Use separate plan declarations for unrelated schedules. Keep global defaults minimal. Fixed cells translate without scaling. Check source_map.json for original and final IDs, panels/ for individual evidence, canvas_audit.json for layout. Review PDF fonts and PNG glyphs manually. The tool estimates text bounds and flags placeholder characters, but cannot prove font coverage.

## Revision

For task_type edit, supply source_files with one original SVG and revision_request pointing to the exact authorized JSON described in SKILL.md. Its edits are the authority. Use this route for simple leaves only. Inspect shared resources and styles manually.

For task_type revise, provide the full new chart job, revision_request pointing to a prior verified chart directory, and authorization_scope with before_hash (prior SVG SHA-256), reason, source, fields and cells. Fields lists exact changed normalized top-level series spec fields and new values (e.g. {"domains":{"y":[0,8]}}). Cells lists changed raw values such as {"R1.y":"3.50"}. For a data update preserve both tables and authorize the new absolute source path under fields.source. Keep row identities stable. Use a fresh chart for additions or deletions. Any mismatch blocks approval. The old and new sources must remain readable. Compare object hashes, scale changes and evidence in audit.json. Generated changes inherit authorization only when the complete output matches the checked rebuild. Untrusted configuration must never grant its own approval.
