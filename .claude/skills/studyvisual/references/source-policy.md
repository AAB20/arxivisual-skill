# Source policy

## Source types
| Type | What it is | Typical cues |
|---|---|---|
| `LECTURE` | Slides or lecture handouts from the course | `.pptx`, landscape low-text PDF pages, "Lecture 3", "Week 2", "Ders", "المحاضرة" |
| `PROFESSOR_NOTES` | Notes, handouts or summaries written by the instructor | `.docx`, "notes", "handout", "not", "ملاحظات" |
| `TEXTBOOK` | A book or chapter | ISBN, edition, "Chapter", 100+ pages, exercises |
| `ACADEMIC_REFERENCE` | Papers, standards, documentation | abstract/references sections, DOI, arXiv |
| `PAST_EXAM` | Previous exams, quizzes, assignments with questions | "Midterm", "Final", "Question 1 (10 marks)", "Sınav", "امتحان" |
| `SUPPLEMENTARY_MATERIAL` | Anything else (web pages, student notes, lab sheets) | fallback |

Classification is heuristic (`classify.py`): filename cues, content cues in en/tr/ar, and format cues. Each result
has `confidence` (0-0.95) and `reasons`. A user override (`--as FILE=TYPE`, `sv.py reclassify`) always wins and is
kept across re-ingests (`type_source: "user"`).

## Priority (default; lower number = more authority)
| Type | Priority | Role |
|---|---|---|
| LECTURE | 1 | defines course scope and the instructor's terminology |
| PROFESSOR_NOTES | 1 | same as lecture; often the clearest statement of what the course expects |
| TEXTBOOK | 2 | depth, rigorous definitions, proofs, extra examples |
| PAST_EXAM | 2 | question formats and styles only; never a source of facts |
| ACADEMIC_REFERENCE | 3 | background and precise statements |
| SUPPLEMENTARY_MATERIAL | 4 | extra explanation only |

The user can change these (`--priority TEXTBOOK=1`). The policy is stored in `manifest.json` (`source_policy`).

## How the priority is used
- **Scope:** topics come from lectures and professor notes. Textbook-only material is marked as extra
  (`gaps[].kind = "textbook_only"`), not dropped and not presented as required.
- **Terminology:** use the instructor's terms; give the textbook's term next to it when they differ.
- **Definitions:** when sources agree, cite the higher-priority source (and others if useful).
- **Conflicts:** never pick a winner silently. Create a `conflicts[]` entry with one position per source, each with a
  citation, an `explanation` of the difference (scope, notation, simplification, error), `is_real_conflict`, and a
  `recommendation` (usually: use the course's wording, know the textbook's caveat). Show both in the study page.
- **Past exams:** used to set question styles, mark distributions and topic emphasis that is *observed*
  ("past exams asked tracing questions"). Never claim future exam content.

## Cross-source analysis (what `sv.py analyze` gives you)
- `shared_terms`, `coverage`: which source types mention each key term.
- `definitions`: definition sentences found by patterns (en/tr/ar), with page.
- `candidate_conflicts`: the same term defined in 2+ sources with low wording similarity. These are **candidates**:
  the reconciliation agent reads both pages and decides whether it is a real difference in meaning, a notation
  difference, or just wording.
- `duplicates`: near-identical pages across sources (e.g. the same chapter twice).
- `formulas`: equation-like lines; `damaged: true` with `problems` when brackets are unbalanced, characters are
  undecodable, or the line is cut off.
- `code_snippets`: code blocks with indentation kept.
- `gaps`: `taught_not_in_textbook`, `textbook_only`, `appears_in_past_exam`.

## Gaps and limitations to report
`manifest.json` → `limitations` lists: a single source, no lecture, no textbook, no past exam (so no exam-pattern
questions), pages needing OCR, partial extraction, low-confidence classifications, rejected files. Repeat the ones
that matter in the final report.
