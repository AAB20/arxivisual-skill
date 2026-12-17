# Questions

Every question: `id, type, topic_id, difficulty, learning_objective, origin, stem, explanation, citations` plus the
type's answer fields. `stem`, options and explanation are Markdown with `$...$` math.

## Types and answer formats (the validator enforces these)
| type | fields | answer | graded in the page |
|---|---|---|---|
| `mcq` | `options: [{id, text}]` (at least 3, unique) | one option id | automatically |
| `true_false` | - | `true` / `false` | automatically |
| `fill_blank` | stem with `____` (3+ underscores) per blank | list, one entry per blank; an entry is a string or a list of accepted strings | automatically (case/space-insensitive) |
| `matching` | `pairs: [{left, right}]` (≥ 3, unique both sides) | - | automatically |
| `calculation` | - | number, string, or `{value, unit?, tolerance?}` (default tolerance 1 %) | automatically when numeric |
| `code_analysis` | `code`; optional `options` | option id when options exist, else model answer string | automatically / self-graded |
| `short_answer` | optional `keywords` | model answer string | self-graded against the model answer |
| `long_answer` | `rubric: [{criterion, points}]` | model answer string | self-graded |
| `essay` | `rubric` | model answer string | self-graded |
| `practical` | optional `rubric` | model answer string | self-graded |

Self-graded answers are recorded as correct / partly correct / incorrect by the student.

## Difficulty
`easy` (recall a definition or fact), `medium` (apply to a familiar case), `hard` (multi-step, combine ideas),
`advanced` (transfer to a new situation, justify, design). Aim for a spread; label honestly.

## Origin
| origin | meaning | citations |
|---|---|---|
| `source_based` | tests a fact or method stated in the sources | ≥ 1 verified citation to the supporting passage |
| `ai_application` | you made a new scenario that applies course ideas | cite the ideas it relies on when possible |
| `exam_pattern` | follows the format/style of a question in a past exam the user gave | must cite the PAST_EXAM page that shows the pattern |

Never write that a question "will be asked", "is likely on the exam", or that the professor "will ask" it (in any
language). The validator rejects such wording. An exam-style set is "practice in the format of the 2024 midterm".

## Quality checklist
- The answer key agrees with the cited passage (QA re-derives it).
- MCQ distractors are plausible and wrong for a reason; no "all of the above"; one correct option.
- The stem is answerable without the options for `mcq` where possible; no trick wording.
- `explanation` says why the answer is right (and, for MCQ, why the tempting distractor is wrong).
- `learning_objective` starts with a verb ("Compute…", "Compare…", "Trace…").
- Separate answer sheets are produced by the build (`assessments/answer-key.md`); do not put answers in `stem`.
