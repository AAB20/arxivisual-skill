# Artifacts

All artifacts are JSON, `"schema_version": "1.0"`, with a `lang` (`en|ar|tr|ckb|kmr`). The JSON Schemas are in
`../schemas/<name>.schema.json` (generated from `scripts/svlib/schemas.py` by `sv.py schemas --write`).
Small valid examples are in `examples/` (source ids there are placeholders such as `{{LEC}}`; real files use ids from
`sources/source-index.json`). Write JSON with `\\` for every LaTeX backslash (`"\\frac{a}{b}"`).

| Name | Path (course lang) | Other language | Written by |
|---|---|---|---|
| topic-map | `analysis/topic-map.json` | `analysis/topic-map.<lang>.json` | sv-source-reconciliation |
| summaries | `summaries/summaries.json` | `summaries.<lang>.json` | sv-academic-summarizer |
| explanations | `explanations/explanations.json` | … | sv-academic-summarizer |
| formula-sheet | `formulas/formula-sheet.json` | … | sv-academic-summarizer |
| mindmap | `mindmaps/mindmap.json` | … | sv-mindmap |
| question-bank | `assessments/question-bank.json` | … | sv-assessment |
| flashcards | `flashcards/flashcards.json` | … | sv-flashcard |
| qa-report | `qa/qa-report.json` | `qa-report.<lang>.json` | sv-quality-assurance |

## Shared pieces
- **id**: `^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$`, unique inside the artifact. Keep ids stable when you revise or
  translate (the study page stores progress by id).
- **citation**: `{source_id, page, quote, note?}` - see `citations.md`.
- **block**: `{id, text, provenance, citations, topic_id?, heading?}`. `text` is Markdown with `$...$` / `$$...$$`
  math, `**bold**`, lists, `` `code` ``. Keep each block to one idea (2-6 sentences).
- **topic_id** must exist in `topic-map.json` (warning otherwise).

## topic-map
- `topics[]`: `{id, title, parent (null for top level), sources: [{source_id, pages: [..]}], order?, description?,
  taught?, title_original?, exam_evidence?: [citation to a PAST_EXAM]}`. A tree, no cycles; pages must exist.
- `terminology[]`: `{id, term, original, original_lang?, translations?: {ar, tr, en}, topic_id?, note?, citations?}`.
- `conflicts[]`: `{id, term, kind (definition|formula|notation|fact|scope|terminology), positions: [≥2 {source_id, statement,
  citation}], explanation, is_real_conflict?, recommendation?, topic_id?}`. Positions come from different sources.
- `gaps[]`: `{id, kind, description, topic_id?, citations?}`; kinds: `taught_not_in_textbook`, `textbook_only`,
  `missing_explanation`, `missing_pages`, `extraction_problem`, `other`.

## summaries
Required: `quick` (short review, one block per key idea). Optional: `comprehensive`, `exam_focused`, `chapters[]`
(`{id, title, topic_id?, blocks[]}`), `definitions[]` (`{id, term, term_original?, text, provenance, citations}`),
`comparisons[]` (`{id, title, columns, rows: [{label, cells}], provenance, citations}`), `examples[]` (blocks),
`misconceptions[]` (`{id, wrong, right, provenance, citations}`).
`exam_focused` describes what past exams *did* ask, with citations to them; it never predicts.

## explanations
`concepts[]`: `{id, title, title_original?, topic_id?, levels: {beginner, intermediate, advanced} (blocks),
steps?: [strings], real_world_example?, technical_example?, analogy?, derivation? (blocks)}`. The three levels must
differ (warning if two are identical). Beginner: no jargon without a definition; advanced: precise, formal.

## formula-sheet
- `formulas[]`: `{id, name, status, citations, latex?, source_text?, notes?, variables?: [{symbol, meaning, unit?}],
  application?, example?, topic_id?}`.
  - `status: "from_source"`: `latex` written from the source; must parse (balanced braces, known structure).
  - `"reconstructed"`: the source was garbled but the formula is certain from context: `source_text` (what the page
    shows) and `notes` (why you are sure) are required.
  - `"damaged"`: unreadable: `source_text` required, **no `latex`**. The page shows it as damaged.
- `code[]`: `{id, title, language, code, provenance, citations, explanation?, kind?, topic_id?}`; keep indentation.
- `symbols[]`: `{symbol, meaning, unit?, citations}`.

## mindmap
`{root, nodes: [{id, label, kind, parent, detail?, latex?, topic_id?, label_original?, citations?}],
relations: [{from, to, type, label?}]}`. Kinds: `root, topic, subtopic, concept, definition, formula, example`.
One root (parent `null`), every other node reaches it, no cycles. Relation types: `depends_on, part_of,
contrasts_with, causes, example_of, uses, leads_to, equivalent_to, generalizes`. Labels ≤ 40 characters; detail holds the longer text.

## question-bank
See `questions.md`. `questions[]` plus optional `exams[]` (`{id, title, question_ids, duration_minutes?,
instructions?}`); exam question ids must exist.

## flashcards
`cards[]`: `{id, format, front, back, provenance, citations, topic_id?, tags?}`; formats `definition, qa, term,
formula, concept_example, problem_solution`. One fact per card: a front that asks two questions, or a back over
600 characters, gets a warning. Duplicate or near-duplicate fronts (after normalisation) are errors.

## qa-report
`{schema_version, checked_at?, findings: [{artifact, item_id, severity (info|warn|error), problem, action?,
exclude?}], summary?}`. `exclude: true` removes the item from the study page and exports.

## Video storyboard (`<lang>/plans/<n>.json`, written by sv-visual-explainer)
```json
{"n": 1, "topic_id": "t-quicksort", "concept_name": "Quicksort", "title": "Quicksort in one minute",
 "lang": "en", "narration_lang": "en", "learning_goal": "...", "visualization_type": "process",
 "citations": [{"source_id": "src-9e2ea7a5", "page": 1, "quote": "The average running time of quicksort is O(n log n)."}],
 "beats": [{"order": 1, "purpose": "title", "narration": "10-28 spoken words in narration_lang.",
            "on_screen": [{"kind": "text", "content": "Quicksort"}, {"kind": "math", "content": "O(n \\log n)"},
                          {"kind": "shape", "content": "English drawing note, Manim only"}],
            "duration_seconds": 6}]}
```
Same shape as the arXivisual plan, plus `topic_id` and `citations`. `sv.py video` renders each plan to
`<lang>/videos/scene_<n>.mp4` with captions in `scene_<n>.vtt`: one slide per beat, `text` and `math` items
appearing in order (math shown as readable text, no LaTeX needed), the narration as a caption bar, and the cited
sources on the last slide. A plan with no beats, an empty narration or a citation whose quote is not on its page is
refused; a plan without citations or with an unknown `topic_id` gets a warning. Existing videos (for example Manim
renders) are kept unless `--overwrite`. The study page lists videos under "Videos" with the caption track.

`sv.py video --from <kinds>` writes plans of the same shape itself, one per video, to `<lang>/plans/auto/<name>.json`
(extra keys: `artifact`, `item_ids`), built only from items that passed validation. Names: `summaries-quick`,
`summaries-chapter-<id>`, `summaries-definitions`, `summaries-misconceptions`, `summaries-comparisons`,
`explanations-<concept id>`, `formulas`, `formulas-code`, `flashcards`, `questions-<k>`, `mindmap-overview`,
`mindmap-<node id>` (a `-<k>` suffix when a list needs several videos). Beats may also hold `{"kind": "code"}` items,
drawn in monospace. Manim scenes for a plan go in `<lang>/scenes/scene_<n>.py`; `sv.py video --engine manim`
renders them to `scene_<n>.mp4`.

## Validation outcome
`sv.py validate` writes `qa/validation-report.json`. Per artifact: `valid`, `partial` (some items excluded),
`invalid` (top-level problem, nothing used) or `missing`. Item-level errors exclude only that item.
