# Source coverage, rendering and revision

## Before planning

The paper and task define the target. The deck is not the source of its own acceptance criteria. Use one source index and keep its original files accessible. Example paths below assume the current directory contains the scripts.

```sh
python facts.py seed /app/work/index.json /input/case.json /app/work/facts.json
```

This writes task and index digests, source gaps and a **sample** of up to five candidate spans for each topic. Read the actual material, including the result tables, caption context and conflicting passages. Review background, question, objective, method, population/data, groups and conditions, result, comparison, statistics, figures, conclusion, limitations and future work for relevance. The keyword lists do not rank importance. Check unrepresented topics and unparsed pages yourself. Write the register before opening a new page plan. A short talk can combine related facts or put explanations in notes. Never silently discard a comparator, a population boundary or a caveat to fit.

Keep the digests. Fill `scope` with audience, task and budget; `requirements` with every mandatory ID; `required_roles` with explicit narrative duties only. Complete `facts` with source-anchored entries. Use each fact's verbatim quote as its evidence. Do not add uncited numerical summaries. A machine-validated quote does not validate an interpretation.

```json
{"id":"dry_control","category":"result","importance":"required","reason":"Both groups requested","source":"S1","line":3,"quote":"Control dry mass was 12 mg.","group":"Control","metric":"dry mass","value":"12","unit":"mg","comparison":"dry"}
```

For a PDF use one-based physical `page`; for delimited tables use `row`; for text use `line`. DOCX line means one-based main-document paragraph in XML order, including table paragraphs. Other parts need separate review. Prefer short unambiguous source clauses. Keep the original unit case and precision. When a header or condition lies elsewhere, create a separate context fact and cite both locations. Don't copy a header into a verbatim row quote. Omit fields not in the source. Non-numeric entries just need id, category, importance, reason, source, locator and quote. Store literal `condition`, `comparator` and `qualifiers` (list) where available. Give related readings the same `comparison` label. Use different IDs for conditions. Optional context is `optional`; `conditionally_omitted` needs an explicit `allowed_omission` reason tied to a real constraint. Required facts stay required. Review contradictions, uncertainty and source gaps manually. Keep essential uncertain items open, with a cautious formulation, never invent a missing group. OCR and alternate PDF text are unverified. Python may use pdftotext after extraction errors and Tesseract on blank pages among the first three if installed. For further scans inspect the original or a recorded crop.

## Plan and check

Keep the register fixed. Calculate its digest with `python -c "import hashlib; print(hashlib.sha256(open('/app/work/facts.json','rb').read()).hexdigest())"`. Add a top-level block to the plan (paths relative to the plan or absolute):
```json
{"fact_context":{"case":"/input/case.json","register":"facts.json","index":"index.json","sha256":"REPLACE_WITH_DIGEST"}}
```
Set `required_fact_ids` on each slide, e.g. `["dry_control","dry_treated"]`. Include matching citations, unit-bearing chart series or table headers, and native bindings as in [evidence-format.md](evidence-format.md). Use `roles` on a merged slide for additional duties. In an adaptation map all original pages, including unchanged ones, to final order. Use native editing for preservation. Run the gate before applying a patch as well as before constructing pages.

```sh
python facts.py gate /app/work/index.json /input/case.json /app/work/facts.json /app/work/plan.json /app/work/pre.json --template /input/TEMPLATE.pptx
```

Omit --template for an edit without a replacement template. Fix blocking issues first. Build repeats the planned-page gate for linked plans and records PLAN.gate.json. The sparse matrix maps IDs to responsible page numbers. The post-check reads real shapes, notes, table cells and chart category/series pairs. A warning may reflect paraphrase, a source-language difference, ambiguity, a picture, or a real omission. Compare against evidence. A visible false claim must be corrected even if notes contain the right number. Do not use a generic sign-off. Legacy unlinked plans remain readable but cannot assert independent coverage.

## After export

`workflow.py check` refreshes the status before checking files. It runs evidence, structure, export (or explicit reuse), render inspection and delivery. Inspect `coverage.json` and `render-quality.json` in the output folder. Look at high-priority pages first and every other PNG once. PDF extraction is a warning system. Embedded fonts can be subsets, explicit font names can differ from PDF names, and images or outlined glyphs may have no text. Line rectangles do not establish text-box clipping. Review chart labels, legends, superscripts, column order, line endings, units, footer spacing and crop boundaries against the original. If a page is crowded move detail to notes, split within the allowed count or redistribute across the existing pages before reducing type. Use a different candidate layout if necessary.

After resolving all alerts, supplement the standard review JSON with `coverage_sha256` and a specific `fact_resolution` for fact warnings, and `quality_sha256` and `render_resolution` for render findings. These hashes refer to the complete sidecar bytes. Cite inspected pages, sources and observations. Keep unresolved items partial. Changed content needs fresh exports and review. Reuse unchanged exports with --reuse-render. Never reuse stale evidence. If the template is unreadable, preserve the source and any valid draft, record the template failure, request a usable file or use an explicitly allowed substitute as a partial draft. If Office is missing retain the PPTX. Do not claim complete without real previews. The scripts do not count external Agent requests. Check the harness before each batch and reserve the final calls for audit and correction.
