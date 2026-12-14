# Evidence and comparisons

Create a fresh output directory for each case. Use the real case_id as the task identifier. Use one job_id per job (defaults to its unique figure stem). Keep names stable across reordering. Never invent data when a case lacks a source. Use an explicit input digest from the work order when available. The optional source_sha256 checks the original CSV, abstract spec or input SVG before rendering. A digest calculated from an already mistaken file cannot establish intent.

## One short example

From the Skill root, run the synthetic insulation example with a single optional claim.

    python3 -B scripts/produce.py --jobs examples/minimal_ga_example/jobs.json --case examples/minimal_ga_example/case.json --outdir /app/work/demo-claims

The result node and caption should both say Layered panel - Bare shell with a difference of −24 W. This is a comparison of two observations under the same bench condition. It establishes neither statistical significance nor causation.

## Job construction

Use spec for a new abstract, input_svg plus ops for a narrow edit, or data plus chart for a companion plot. Resolve these paths from the jobs file. Give each job a name; for example use a figures array containing the following chart job. Replace every illustrative column and value with the real ones.

```json
{
  "name":"response","job_id":"response24","data":"observations.csv","chart":"chart.json",
  "claims":[{"id":"difference","operation":"difference","target":"treated","reference":"control",
    "group":"arm","metric":"signal","unit":"U","unit_column":"units",
    "where":{"hour":"24","protocol":"P"},"condition_cols":["hour","protocol"]}]
}
```

The corresponding illustrative chart.json is

```json
{"chart_type":"bar","x_col":"arm","y_col":"signal","y_unit":"U","unit_column":"units",
 "condition_cols":["hour","protocol"],"where":{"hour":"24","protocol":"P"},
 "exclude_reason":"Only protocol P at hour 24 was requested","width_mm":180}
```

Declare all distinguishing columns. Unfiltered conditions form part of the categorical tick label for bar and grouped_bar. Replicate rows with the same key are averaged by the chart engine. Claims require unique records even if a chart aggregates replicates. Explicitly filter or use documented source summary rows. Use full units, precision and comparison definitions from the material. Without a unit column the supplied unit is an author declaration. Never compare unlike units or convert them silently.

## Optional claims and checks

- Bind only a principal observation. Use difference (target minus reference), ratio (target divided by a nonzero reference), percent_change (positive reference), or value (target alone). Optional decimals controls display precision. Use the same sheet, unit, metric and where filters as the source plot. A chart claim takes over its title. Keep the plot readable.
- On an abstract, add file, node and panel to each claim. The node must already exist in that panel and its label is replaced before layout. Choose a dedicated result node. Do not overwrite a mechanistic explanation. A claim source path is relative to the job file. Give stable id values, and add sha256 if a trusted independent digest exists. Keep ordinary methods and qualitative explanations unbound.
- claims.prepare computes from original rows. claims.verify rereads them after rendering and checks the SVG target. The same text supplies the caption. Read the review list for other numbers, including conditions, axes and unbound text. Manually compare summary, panel takeaways and prose against the source. Never infer causation from a difference. Identify author interpretation, statistical evidence and uncertainty separately.
- For edits specify target_id for each action and protected_ids for sensitive content. For bulk edits explicitly enumerate allowed_ids in the operations object. delivery.inspect checks named non-target attributes and text. Review ID-less objects, moved subtrees, transforms and inherited CSS visually.
- coverage_check.inspect_chart compares final editable bars and series keys plus x labels against source-selected entities. For an independent reread use python3 scripts/coverage_check.py --data observations.csv --chart chart.json --svg response.svg --out review.json. inspect_embedded checks table-bound abstract bars with their declared category legend or direct labels. Use complete matching category keys, keep unrelated legend entries typed appropriately. Scales on encoded entities remain subject to the existing source readback. For stacked, line, box, scatter and heatmap outputs the legacy legend_bijection_verified concerns series mapping only. svg_coverage_verified is null. Check these visually.
- Report missing_visual, extra_visual, missing_legend, extra_legend, condition_mismatch, encoding_mismatch, numeric_mismatch and unknown separately. Match real baseline zeros without inflating a bar. A verified mapping never certifies lack of occlusion, full CSS visibility, glyph coverage or scientific validity. Inspect all previews at target size.

## Output contract and recovery

Each job writes name-evidence.json, name-validation.json, relevant mapping, sources, changes, coverage, claims, quality and export reports. Each record carries task_id, job_id and figure_id. ledger-task.json indexes sources, selected observations, filters, exclusions, operations, claims, artifact paths, SHA-256 hashes, warnings and status. Related paths in this index are relative to the output folder. Single report paths remain available. Shared report paths for multiple jobs point to typed by_job indexes. See result.json evidence_ledger.jobs and bound_captions. Deliver the original contract fields and preserve the ledger alongside the files.

Reassemble without rerendering using python3 scripts/evidence.py --case-id CASE --out ledger-task.json a-evidence.json b-evidence.json with all records from that case. Never include records from a previous run. A nonzero exit requires checking issues. Correct the source selection before recomputing an ambiguous measurement. Preserve successful jobs and disclose missing outputs explicitly. Review named geometry, cropped text, arrow direction and exported page sizes even after all deterministic checks pass.
