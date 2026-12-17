# Architecture

## Principles
- **Deterministic work in Python, judgement in agents.** Scripts extract text with page numbers, classify, find
  candidate conflicts, validate schemas and citations, deduplicate, export, build the page, schedule flashcards and
  compute analytics. Agents read sources and write summaries, questions, cards, mind maps, translations and QA.
- **Evidence first.** Every artifact item carries `provenance` and citations `{source_id, page, quote}`. The validator
  checks every quote against the page text before the item can be shown.
- **Fail visibly, degrade gracefully.** A scanned page without OCR, a damaged PDF, a missing optional package or an
  invalid artifact is reported and skipped; the rest of the pack still builds.
- **No mandatory services.** No database, no server, no API key. Files are JSON; the study page is one HTML file.
- **Backward compatible.** The arXivisual skill, its agents and scripts are untouched; Studyvisual reuses them for
  videos.

## Layout
```
.claude/
  skills/studyvisual/
    SKILL.md                     orchestrator instructions (/studyvisual)
    references/                  rules for agents (source policy, citations, artifacts, questions, examples)
    schemas/*.schema.json        JSON Schemas (generated from svlib/schemas.py)
    scripts/sv.py                CLI
    scripts/svlib/
      textutil.py                normalisation (ligatures, soft hyphens, Arabic forms), language detection, JSON IO
      extract.py                 PDF / DOCX / PPTX / text / image → units with page labels and status
      classify.py                source type heuristics (filename, content and format cues, en/tr/ar)
      ingest.py                  incremental ingest, overrides, priorities, manifest, limitations
      evidence.py                Course model, passage index, BM25 search, quote matching, citation verification
      analysis.py                key terms, definitions, candidate conflicts, duplicates, formulas, code, gaps
      schemas.py                 artifact schemas (draft 2020-12 subset) and paths
      validate.py                schema + citation + per-artifact rules, QA exclusions, validation report
      fsrs.py                    FSRS-4.5 scheduler (mirrored in assets/fsrs.js)
      mindmap.py                 tree layout → SVG (LTR/RTL), PNG, Mermaid
      exports.py                 Markdown, answer key, CSV, Anki, PDF
      analytics.py               learning report and weakness report
      reader.py                  study page payload + build of all outputs
      modes.py                   modes → steps, agents, parallel waves
      i18n.py                    UI strings (scripts/i18n/{en,ar,tr}.json)
    scripts/assets/              study.js, study.css, fsrs.js
    scripts/templates/study.html page template
  skills/arxivisual/             legacy pipeline (unchanged)
  agents/sv-*.md                 9 Studyvisual agents
  agents/arxiv-*.md              5 arXivisual agents (reused for videos)
tests/                           unittest suite + synthetic fixtures + example artifacts
```

## Data flow
1. `ingest`: each file → `sources/extracted/<source_id>.json` (units: `page`, `label`, `kind`, `heading`,
   `section`, `text`, `lang`, `status`, `warnings`) and an entry in `sources/source-index.json` (type, confidence,
   reasons, priority, role). `manifest.json` holds the course, source policy, limitations and built artifacts.
2. `analyze` → `analysis/source-comparison.json` (candidates for agents, not conclusions).
3. Agents write artifacts (`analysis/topic-map.json`, `summaries/…`, …), language variants as `<name>.<lang>.json`.
4. `validate` → `qa/validation-report.json`: per artifact `valid | partial | invalid | missing`, excluded item ids,
   errors, warnings, citation statistics. Agents repair; QA adds `qa/qa-report.json` exclusions.
5. `build` → loads artifacts, removes excluded items, writes `study.html` (data embedded as JSON), module pages,
   exports, `analysis/evidence-map.json` (which item cites which page), and updates the manifest.

## Source ids and pages
`source_id = "src-" + sha256(file)[:8]`: stable while the file is unchanged; a changed file gets a new id (its old
citations then fail validation, which is the point). Units are 1-based: PDF pages, PPTX slides (presentation order),
DOCX/TXT blocks of ≤ ~1800 characters that never cross a heading.

## Validation layers
1. JSON parse (with position), 2. schema (built-in subset validator; jsonschema used in tests to cross-check),
3. ids unique, references resolve (topic ids, exam question ids, mind-map parents),
4. citations verified (exact → normalised → fuzzy with order check), suggestions for wrong pages,
5. artifact rules (answer formats, exam-pattern needs a past exam, damaged formulas without LaTeX, LaTeX sanity,
   duplicate flashcards, mind-map cycles/orphans, exam-prediction wording in en/tr/ar),
6. QA exclusions from `qa-report.json`.
An item-level error excludes the item; a top-level error marks the artifact invalid.

## Study page
`study.html` = template + CSS + `fsrs.js` + `study.js` + the data JSON. No build step, no framework. Hash routing
(`#/practice`), `localStorage` key `studyvisual:<course_id>` for attempts, card states, reviews, exams and settings.
KaTeX is loaded from jsDelivr when online; without it, math shows as LaTeX source (`body.no-katex`).
Arabic: `dir="rtl"`, logical CSS properties, Noto Naskh Arabic / system Arabic fonts, `<bdi>` around file names.

## Parallelism
`modes.WAVES`: ingest → analyze → (reconcile, topic map) → (glossary, analytics) → (summaries, explanations, formulas,
mind map, questions, flashcards, videos in parallel) → QA → build. The orchestrator launches each wave's agents in
one message.
