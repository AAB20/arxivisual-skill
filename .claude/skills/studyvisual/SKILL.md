---
name: studyvisual
description: Turn a student's course material (lecture PDFs and slides, professor notes, textbook chapters, references, past exams, scanned pages) into a cited, offline study pack in English, Arabic (RTL), Turkish or Kurdish (Sorani RTL, Kurmanji) - summaries, concept explanations, mind maps, practice tests with answer keys, spaced-repetition flashcards, a formula sheet, learning analytics and an interactive study page. Use when the user gives course files and wants to study, revise, prepare for an exam, get summaries/flashcards/quizzes/mind maps, compare lecture vs textbook, or says things like "/studyvisual lectures/ --mode exam", "make flashcards from these slides", "لخص هذه المحاضرات واعمل اختبار", "bu ders notlarından sınav soruları hazırla". For a single arXiv paper or research PDF to be explained with videos, `/studyvisual --paper ...` hands over to the arxivisual skill.
argument-hint: <files-or-folders...> [--course NAME] [--lang en|ar|tr|ckb|kmr] [--mode quick|full|exam|flashcards|recall|mindmap|visual|revision|summary] [--export html,md,csv,anki,pdf,mindmap] [--as FILE=TYPE] [--priority TYPE=N] [--progress progress.json] [--paper <arxiv-id|pdf>]
---

# Studyvisual 1.0

You orchestrate a pipeline that turns course sources into a study pack. Python scripts do the deterministic work
(extraction, page-level evidence, classification, candidate conflicts, schema and citation validation, exports, the study
page, FSRS scheduling, analytics). Subagents do the judgement work (reconciling sources, writing summaries, questions,
cards, mind maps, translations, QA). Every claim must be traceable to a page of a source the user gave, or be labelled
as an AI explanation or inference.

`$SKILL` is this skill's directory (e.g. `.claude/skills/studyvisual`). `$SV` is `python $SKILL/scripts/sv.py`.
`$C` is the course folder `output/<course-id>` in the current working directory. Use the project's `.venv` Python if
there is one. Every `sv.py` command prints JSON; read it.

## Arguments
- Inputs (required; ask if missing): files, folders and archives, in any mix. Read directly: PDF, Word
  (.docx/.docm), PowerPoint (.pptx/.ppsx), Excel (.xlsx/.xlsm), OpenDocument (.ods; .odt/.odp text), CSV/TSV,
  TXT/Markdown/LaTeX/RST, HTML/MHT, e-mail (.eml), e-books (EPUB/MOBI/FB2), XPS, SVG, source code and data files
  (Python, Java, C/C++, MATLAB, R, SQL, JSON, XML, YAML, ...), Jupyter notebooks, subtitles (.srt/.vtt), images
  (OCR), ZIP/TAR archives (unpacked safely; each file inside becomes a source). With **LibreOffice** installed:
  .doc, .rtf, .ppt, .xls, .odt/.odp with real pages, Keynote, Pages, Numbers, Visio, Publisher, WordPerfect.
  Videos: the subtitle track inside; audio/video without subtitles needs a local transcriber (faster-whisper).
  Wrong or missing extensions are detected from the content. `sv.py ingest` lists anything it could not read, with
  the fix (e.g. `.7z`/`.rar`: extract first; `.msg`: save as .eml): pass that on to the user.
- `--course NAME` course id (folder name); default from the title or first file.
- `--lang` output language: `ar` if the user writes in Arabic, `tr` if in Turkish, `ckb` if in Kurdish Sorani (Arabic
  script: ڕ ڵ ێ ۆ ە), `kmr` if in Kurdish Kurmanji (Latin script: ê î û, no ğ/ı), else `en`. If the user says just
  "Kurdish", ask which dialect (Sorani or Kurmanji). Original technical
  terms are always kept next to translations.
- `--mode` one or more, comma separated (default `full`): `quick`, `full`, `exam`, `flashcards`, `recall`
  (active recall), `mindmap`, `visual` (adds Manim videos), `revision` (needs `--progress`), `summary`.
- `--export` extra files: `html` (always), `md`, `csv`, `anki`, `mindmap`, `pdf`.
- `--as FILE=TYPE` override a classification; `--priority TYPE=N` override source priority (1 = most authority).
- `--progress FILE` a `progress-*.json` exported from the study page (for analytics and `revision`).
- `--paper X` legacy route: run the **arxivisual** skill with X and the remaining flags, and stop here.

## Rules (apply to you and to every agent you launch)
1. **Never fabricate citations.** A citation is `{source_id, page, quote}`; `quote` is copied from `sv.py show` or
   `sv.py search` output for that page (≤ 400 chars). `page` is the unit number `show` prints (page, slide, block, sheet rows, lines, cell or time range; see
   `references/citations.md`).
2. Anything not traceable to a page is `provenance: "ai_explanation"` (an explanation, analogy, example you wrote) or
   `"inference"` (a conclusion drawn from sources but not stated in them), with no citation needed.
3. **Never say what the professor or exam will ask.** No "this will be on the exam", "sınavda çıkacak", "سيأتي في
   الامتحان". `origin: "exam_pattern"` questions are allowed only when the user gave a past exam, and must cite it.
4. Conflicting definitions or facts between sources are shown side by side with both citations; never merged silently.
5. Never guess a damaged formula. Mark it `status: "damaged"` with `source_text` and no `latex`.
6. Do not claim mastery: analytics describe practice results only.
7. Do not send the user's documents to any external service. Optional external tools (OCR engine, Gemini TTS) run
   only if the user installed/configured them. The study page works offline (KaTeX loads from a CDN when online and
   falls back to LaTeX source).
8. Do not overwrite user files. Everything is written under `$C`; source files are only read (or copied with
   `--copy-sources`).

Agent names: when this skill comes from the `studyvisual` plugin, its agents are listed with the plugin prefix
(`studyvisual:sv-flashcard`); use whichever form the available agent list shows.

No agents (the skill was uploaded on its own, e.g. as a `.skill` file in claude.ai, or the agent list has no
`sv-*` entries): do each agent step yourself, one after another, following that agent's instructions in
`references/agents/<agent>.md` (same name, e.g. `references/agents/sv-flashcard.md`). Steps that would run in
parallel run in sequence; everything else, including validation, stays the same.

## Pipeline
Track the steps in your task list and tell the user briefly what is happening.

### 0. Plan and preflight
- `$SV modes --mode <modes>` → the steps, agents and parallel waves for the requested modes. Follow it.
- `$SV doctor` → shows which optional tools exist (OCR, python-docx, genanki, ffmpeg/manim for videos).
  Mention missing optional tools only when they matter for this run.

### 1. Ingest (script; agent `sv-source-ingestion` reviews)
`$SV ingest $C <inputs...> --title "<title>" --lang <lang> [--course-id ID] [--as FILE=TYPE] [--priority TYPE=N]`
→ `$C/manifest.json`, `$C/sources/source-index.json`, `$C/sources/extracted/<source_id>.json`.
Re-running ingest is incremental (unchanged files keep their ids; user overrides are kept).
Launch **sv-source-ingestion** with `$C`. It checks each classification against the text, applies corrections with
`$SV reclassify`, and returns a short source table plus warnings (OCR needed, partial extraction, unsupported files).
Show the user that table: file → type (confidence) → pages → language → status. Ask the user to confirm only if a
type is uncertain (confidence < 0.6) and it changes what gets generated (e.g. a past exam vs notes).

### 2. Analyze (script)
`$SV analyze $C` → `$C/analysis/source-comparison.json`: shared terms, coverage, definition candidates,
**candidate** conflicts, duplicates, formula candidates (damaged ones flagged), code snippets, gaps.

### 3. Reconcile + topic map (agent `sv-source-reconciliation`)
Input: `$C`, the lang. Output: `$C/analysis/topic-map.json` (topics with page ranges, terminology, judged conflicts,
gaps, duplicates). It uses the source policy (lecture/professor notes first for course scope and terminology,
textbook for depth, past exams only for patterns).

### 4. Glossary (agent `sv-localization`, only when `--lang` ≠ the sources' language)
Adds `translations` to `topic-map.json` terminology so every agent uses the same term pair.

### 5. Generate (parallel wave, only the steps `modes` listed)
Launch these **in parallel** in one message, each with `$C`, the lang, and the step variant from `modes`
(e.g. `summaries:exam`, `questions:weak`):
- `sv-academic-summarizer` → `summaries/summaries.json`, `explanations/explanations.json`, `formulas/formula-sheet.json`
  (split into separate agents per artifact when the course is large: one for summaries, one for explanations+formulas).
- `sv-mindmap` → `mindmaps/mindmap.json`
- `sv-assessment` → `assessments/question-bank.json`
- `sv-flashcard` → `flashcards/flashcards.json`
- `sv-visual-explainer` (mode `visual` only; the arxivisual video steps speak only `en`, `ar` and `tr`: for a
  `ckb`/`kmr` course ask the user which of those three the videos should use, default `en`, and say so) → `visual/paper.json` + `visual/candidates.json`. Then run the
  arxivisual video steps yourself with `$LD = $C/<lang>` and that `paper.json` (see the arxivisual skill, steps 4-7):
  `arxiv-viz-planner` per candidate → `$LD/plans/<n>.json`; `arxiv-manim-generator` → `$LD/scenes/scene_<n>.py`;
  `python <arxivisual>/scripts/validate_scene.py` and `render.py` (needs Manim, ffmpeg, a TTS voice; check with
  `python <arxivisual>/scripts/doctor.py`); `extract_frames.py` + `arxiv-visual-qa`. Videos in `$LD/videos/` appear
  under their topic in the study page. If Manim is not installed, say so and skip videos; everything else still works.

For a language other than the course `lang`, files are named `<name>.<lang>.json` (e.g. `summaries.ar.json`). To add
a language to an existing pack, launch `sv-localization` with the target language: it translates each artifact,
keeping ids, citations and quotes unchanged.

### 6. Validate → repair (script + agents; at most 2 repair rounds)
`$SV validate $C [--lang L]` → `$C/qa/validation-report.json`. For each artifact with errors, send the errors
(item id, code, message) back to the agent that wrote it and ask it to fix only those items. Citation errors say
when a quote was found on another page ("found on p. 4"): the agent must check and correct, not blindly copy.
Items that still fail after 2 rounds stay excluded: they never reach the study page.

### 7. QA (agent `sv-quality-assurance`)
Reads the artifacts and the validation report, re-derives answer keys, checks Q/A consistency, explanation levels,
terminology, tone. Writes `$C/qa/qa-report.json`; findings with `"exclude": true` remove items from the page.

### 8. Build
`$SV build $C --lang <lang> --export <list>` → `$C/study.html` (+ `assessments/practice-test.html`,
`mindmaps/mindmap.html`, Markdown/CSV/Anki/PDF exports). Build validates again and drops excluded items.
For each extra language: `$SV build $C --lang ar` (or `tr`, `ckb`, `kmr`).

### 9. Analytics / revision (when `--progress` is given)
`$SV analytics $C --progress <file>` → `analytics/learning-report.json`, `analytics/weakness-report.md`.
For mode `revision`, pass the weak topics to `sv-assessment` (`questions:weak`) and `sv-flashcard` (`flashcards:weak`),
then validate and build again.

## Final report to the user
Keep it short: sources and their types, what was generated (counts), validation result (citations checked/verified,
items excluded and why), limitations from `manifest.json` (missing OCR, no textbook, no past exam, partial pages),
open questions (uncertain classifications, real conflicts found), and the path of `study.html`. Say plainly what
could not be done. Never report a feature as done if its step failed or was skipped.

## Useful commands
- `$SV search $C "query" [--type LECTURE]` → best-matching passages with page numbers (for quotes).
- `$SV show $C <source_id> <page>` → the exact text of one page/slide/block.
- `$SV status $C` → manifest, limitations, validation summary.
- `$SV export $C --format anki|csv|md|pdf|mindmap|all [--lang L]` → exports without rebuilding the page.
- `$SV schemas` → artifact schema names; the JSON Schemas are in `$SKILL/schemas/`.

## References
- `references/source-policy.md` - source types, priorities, conflict handling, gaps.
- `references/citations.md` - citation and provenance rules, quoting, page numbering per format.
- `references/artifacts.md` - what each artifact contains, with the field rules the validator enforces.
- `references/questions.md` - question types, answer formats, difficulty, origins.
- `references/examples/` - small valid example artifacts (source ids are placeholders like `{{LEC}}`).
