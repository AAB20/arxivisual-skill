# Schemas

JSON Schemas (draft 2020-12) for every file the pipeline exchanges are in
`.claude/skills/studyvisual/schemas/`, generated from `scripts/svlib/schemas.py`:

| Schema | File |
|---|---|
| `source-index` | `sources/source-index.json` |
| `extracted` | `sources/extracted/<source_id>.json` |
| `topic-map` | `analysis/topic-map.json` |
| `summaries` | `summaries/summaries.json` |
| `explanations` | `explanations/explanations.json` |
| `formula-sheet` | `formulas/formula-sheet.json` |
| `mindmap` | `mindmaps/mindmap.json` |
| `question-bank` | `assessments/question-bank.json` |
| `flashcards` | `flashcards/flashcards.json` |
| `qa-report` | `qa/qa-report.json` |
| `progress` | progress file exported from the study page |
| `learning-report` | `analytics/learning-report.json` |
| `evidence-map` | `analysis/evidence-map.json` |

Every schema has `schema_version` (`"1.0"`). Field-by-field rules that go beyond JSON Schema (answer formats per
question type, citation verification, exam-pattern origin, damaged formulas, duplicates, cycles) are described in
`.claude/skills/studyvisual/references/artifacts.md` and `questions.md`, and enforced by `svlib/validate.py`.

Regenerate after changing `schemas.py`: `python sv.py schemas --write` (a test fails if the files are out of date).

## Versioning
`schema_version` is `"1.<minor>"`. Additive optional fields raise the minor number and stay readable; removing a
field or changing its meaning would mean `2.0`, which this version's validator rejects (the pattern is `^1\.\d+$`),
so such artifacts are regenerated rather than misread.
