# Command line (`sv.py`)

`python .claude/skills/studyvisual/scripts/sv.py <command> ...` - every command prints JSON and exits non-zero on
failure. The skill runs these for you; you can also run them directly.

| Command | What it does |
|---|---|
| `ingest COURSE INPUT... [--title T] [--course-id ID] [--lang en\|ar\|tr\|ckb\|kmr] [--as FILE=TYPE]... [--priority TYPE=N]... [--ocr auto\|off] [--copy-sources]` | Extract and classify files (folders are searched recursively). Incremental: unchanged files keep their ids; `--as` overrides are remembered. Unsupported files are listed with a reason. |
| `reclassify COURSE --as FILE=TYPE ... [--priority TYPE=N ...]` | Change source types or priorities without re-reading files. |
| `analyze COURSE` | Cross-source analysis → `analysis/source-comparison.json`. |
| `search COURSE "query" [--k 8] [--type LECTURE]` | BM25 search over page passages; returns source, page, label and text. |
| `show COURSE SOURCE_ID PAGE` | Text of one page / slide / block. |
| `validate COURSE [--lang L]` | Schema + citation validation of all artifacts → `qa/validation-report.json`. Exit 1 if any error. |
| `build COURSE [--lang L] [--export html,md,csv,anki,mindmap,pdf]` | Validate, then write the study page and exports for one language. |
| `export COURSE --format anki\|csv\|html\|md\|pdf\|mindmap\|all [--lang L]` | Exports only. |
| `analytics COURSE --progress FILE [--lang L]` | Learning report from a progress file exported by the study page. |
| `modes [--mode quick,exam,...]` | Steps, agents and parallel waves for the given modes. |
| `status COURSE` | Manifest summary, limitations, validation state, built files. |
| `schemas [--write]` | List artifact schemas; `--write` regenerates `schemas/*.schema.json`. |
| `video COURSE [--lang L] [--tts none\|system\|edge] [--voice V] [--only 1,2] [--overwrite] [--no-burn]` | Make MP4 videos (with `.vtt` captions) from the storyboards in `<lang>/plans/`. Offline; `--tts edge` sends the narration text to Microsoft. Existing videos are kept unless `--overwrite`. |
| `video COURSE --from all\|summaries,explanations,formulas,flashcards,questions,mindmap [--limit N]` | Make videos straight from the validated study material, no storyboard needed; plans are saved to `<lang>/plans/auto/`. |
| `video COURSE [--engine auto\|manim\|slides] [--python PATH] [--quality l\|m\|h]` | `auto` (default): animated Manim diagram videos (black background, outlined boxes and arrows that build up with the narration) when Python 3.10-3.13 with manim and manim-voiceover is found (`--python` or `SV_MANIM_PYTHON`), else the built-in slides in the same look. A hand-written `<lang>/scenes/scene_<n>.py` is rendered instead of its plan. Works with `--from` too. `--quality` 480p/720p/1080p. |
| `doctor` | Python and optional tools (python-docx, genanki, Tesseract, Node, Manim, FFmpeg). |

## Skill arguments (`/studyvisual`)
| Flag | Values | Default |
|---|---|---|
| `--lang` | `en`, `ar`, `tr`, `ckb`, `kmr` | the language you write in |
| `--mode` | `quick`, `full`, `exam`, `flashcards`, `recall`, `mindmap`, `visual`, `revision`, `summary` (comma separated, combinable) | `full` |
| `--export` | `html`, `md`, `csv`, `anki`, `pdf`, `mindmap` | `html,md,csv,anki,mindmap` |
| `--narration` | `none` (captions only), `system` (offline voices), `edge` (online, asks first) | `none` |
| `--course` | course id / folder name | from the title |
| `--as FILE=TYPE` | `LECTURE`, `PROFESSOR_NOTES`, `TEXTBOOK`, `ACADEMIC_REFERENCE`, `PAST_EXAM`, `SUPPLEMENTARY_MATERIAL` | automatic |
| `--priority TYPE=N` | 1 (most authority) … 9 | see source policy |
| `--progress FILE` | `progress-*.json` from the study page | - |
| `--paper X` | arXiv id/URL or PDF → legacy arXivisual pipeline | - |

## Modes
| Mode | Produces |
|---|---|
| `quick` | topic map + quick-review summary |
| `full` | everything except videos |
| `exam` | exam-focused summary, formula sheet, question bank, practice exams |
| `flashcards` | flashcards |
| `recall` | flashcards + questions (active recall) |
| `mindmap` | mind map |
| `visual` | mind map + explainer videos: storyboards for selected topics and videos from the study material (Manim optional) |
| `revision` | analytics from `--progress`, then questions and flashcards for weak topics |
| `summary` | all summaries + formula sheet |
