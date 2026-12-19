# Changelog

## 1.0.0 - Studyvisual (unreleased)
### Added
- One video look, modelled on dark Manim diagram explainers: black background, bold heading, ideas in rounded
  outlined boxes with a faint fill (teal, green, orange, yellow, purple, red), arrows, the correct answer in green.
  `scripts/manim/sv_style.py` animates any plan in it with no scene code (`PlanScene`, 11 beat layouts), so
  `sv.py video --from ...` and storyboards are animated whenever Manim is available. `--engine auto` is the new
  default (Manim if found, else slides); the slide engine uses the same look. Plans from `--from` carry
  `layout`/`data` per beat; the validator checks them. Symbols missing from Noto Sans (✓ ✗ ≈ → ...) are drawn with
  a symbol font, and code keeps its indentation.
- `install.py`: installs both skills for Claude Code, OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor, Windsurf,
  OpenCode and any agent reading `.agents/skills` (home or `--project` folder, `--dry-run`, never deletes, leaves
  folders and agent files that are not ours alone). Agents are converted to Codex TOML and OpenCode subagents;
  elsewhere the skills run each step themselves. Root `AGENTS.md` for agents that open the repository.
- `/studyvisual` skill and `sv.py` CLI (`ingest`, `reclassify`, `analyze`, `search`, `show`, `validate`, `build`,
  `export`, `analytics`, `modes`, `status`, `schemas`, `doctor`).
- Ingestion of almost every course file type, each with an honest citation unit: PDF, Word, PowerPoint, Excel,
  OpenDocument, CSV, text/Markdown/LaTeX, HTML/MHT, e-mail, EPUB/MOBI/FB2/XPS/SVG, about 90 code and data
  formats, Jupyter notebooks, subtitles, images (OCR through Tesseract when installed); legacy and non-Microsoft
  office files (.doc, .rtf, .ppt, .xls, Keynote, Pages, Numbers, Visio, ...) through optional LibreOffice with
  real page numbers; video subtitle tracks through FFmpeg; optional local transcription (faster-whisper);
  ZIP/TAR archives unpacked safely; wrong or missing extensions detected from the content; classification into six source types with confidence, reasons and user overrides; source priorities;
  incremental re-ingest with stable source ids.
- Explainer videos without Manim: `sv.py video` turns cited storyboards (`<lang>/plans/<n>.json`) into 1080p MP4s
  with ffmpeg and PyMuPDF, in English, Arabic, Turkish, Sorani and Kurmanji; captions burned in and as WebVTT
  (shown as a caption track in the study page); narration off by default, offline system voices, or Edge voices
  with the user's consent; plans whose quotes are not on the cited page are refused. `sv-visual-explainer` now
  writes the storyboards itself; the Manim engine can render the same plans.
- Videos from every study artifact: `sv.py video --from all` (or `summaries,explanations,formulas,flashcards,
  questions,mindmap`) builds cited plans straight from the validated material (QA-excluded items left out), saves
  them to `<lang>/plans/auto/`, and renders quick reviews, chapters, definitions, misconceptions, concept levels,
  the formula sheet and code (monospace slides), flashcards, quizzes (question then answer) and the mind map.
  The sources slide now shows each unit's label (page, slide, sheet, timestamp).
- The arXivisual Manim engine is bundled in `studyvisual/scripts/manim` (runtime, render, validator, frame
  extractor, TTS services) with new `sv-manim-generator` and `sv-visual-qa` agents, so videos no longer need the
  arxivisual skill. It now supports Sorani (RTL) and Kurmanji, offline narration (system voices) and silent
  captioned tracks, falls back offline when an online engine has no voice for the language, and writes `.vtt`
  subtitles. Run it with `sv.py video --engine manim`.
- Cross-source analysis: key terms, definitions, candidate conflicts, duplicates, formulas (damaged ones flagged),
  code snippets with indentation, coverage gaps.
- Verified citations (`source_id`, page, quote) with exact, normalised and order-aware fuzzy matching; page
  suggestions when a quote is on another page; provenance labels (source / AI explanation / inference).
- JSON Schemas (version 1.0) for 13 files, with a built-in validator and per-artifact rules (answer formats,
  exam-pattern origin needs a past exam, no exam predictions in en/ar/tr/ckb/kmr, damaged formulas without LaTeX, duplicate
  flashcards, mind-map cycles).
- Study artifacts: topic map with judged conflicts, summaries, three-level explanations, formula & code sheet, mind
  map, question bank (10 types, practice exams), flashcards, QA report, learning analytics.
- Offline `study.html` in English, Arabic (RTL), Turkish and Kurdish (Sorani RTL, Kurmanji): search, light/dark, practice and timed exam modes,
  FSRS-4.5 flashcards, revision planner, analytics, source links, progress export/import/reset.
- Exports: Markdown, answer key, CSV (UTF-8 BOM), Anki text import, `.apkg` (with genanki), PDF, SVG/PNG/Mermaid
  mind maps.
- Nine agents: `sv-source-ingestion`, `sv-source-reconciliation`, `sv-academic-summarizer`, `sv-mindmap`,
  `sv-assessment`, `sv-flashcard`, `sv-visual-explainer`, `sv-localization`, `sv-quality-assurance`.
- Modes: quick, full, exam, flashcards, recall, mindmap, visual, revision, summary.
- Kurdish: Sorani (`ckb`) and Kurmanji (`kmr`) language detection, Arabic/Kurdish letter-variant matching, interface
  translations, Kurdish OCR data when installed, and a warning for PDFs whose Kurdish letters are mis-encoded.
- Claude Code plugin packaging (`.claude-plugin/plugin.json`, `marketplace.json`).
- 126 unit/integration tests with synthetic en/ar/tr/ckb/kmr fixtures; documentation in English, Arabic and Turkish,
  READMEs in Sorani and Kurmanji.

### Fixed
- PDF pages with a short real text (title slides) were reported as empty; only blank pages are now.
- PDF files were left open after reading (Windows could not move or delete them).

### Changed
- `README.md` now describes Studyvisual; the arXivisual guide moved to `docs/ARXIVISUAL.md`.
- `requirements.txt` groups required, optional and video dependencies.

### Unchanged
- The arXivisual skill, its five agents and scripts. `/arxivisual` works as before; `/studyvisual --paper` routes to it.

## 0.x - arXivisual
- Narrated Manim explainer videos and a reader page for arXiv papers and research PDFs, in Arabic, Turkish and English.
