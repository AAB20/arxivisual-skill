# Limitations (version 1.0)

What is implemented and tested is described in the README. This page lists what is not, or only partly.

## Not tested in the development environment
- **OCR.** Implemented through PyMuPDF + Tesseract (`eng+ara+tur`), but Tesseract was not installed where the tests
  ran, so OCR output quality and the OCR code path are untested. Without Tesseract, scanned pages are reported and
  skipped.
- **Local transcription** (faster-whisper / openai-whisper) is implemented but was not installed, so it is untested.
  Subtitle files and subtitle tracks inside videos are tested.
- **Formats without test files:** XPS, MOBI, CBZ, Keynote, Pages, Numbers, Visio, Publisher and WordPerfect go through
  the same tested paths (PyMuPDF, or LibreOffice conversion), but no sample of those exact formats was tested.
- **`.apkg` export.** Implemented with `genanki`, which was not installed; the Anki text import file is tested.
- **Videos (mode `visual`).** The built-in maker (`sv.py video`) is tested end to end (`tests/test_video.py`):
  English and Sorani videos are rendered, probed (H.264/AAC, 1920x1080), their captions checked, and a frame is
  measured to confirm right-to-left layout. Narration was tested with the Windows offline voice (English); Edge
  voices, macOS `say` and espeak-ng are implemented but untested here. Videos from the study material
  (`--from`) are tested from every artifact kind, with QA exclusions, in English and Arabic
  (`tests/test_videogen.py`). The Manim engine was run here with Python 3.11 and Manim 0.22.1 (no LaTeX): every
  `--from` kind rendered in English (16 videos, silent with burned captions) and quizzes and summaries in Arabic;
  flashcards and quizzes with the Windows offline voice; a hand-written Kurmanji scene; frames were checked by eye.
  Not tried: Turkish, Sorani and Kurmanji `--from` videos, macOS and Linux, Manim with LaTeX installed (MathTex
  is then used instead of the text fallback). Manim-only tests skip when `SV_MANIM_PYTHON` names no Manim Python.
- **Without Manim, videos are slides, not animations.** Same look (black background, outlined boxes), but each
  beat appears at once; `shape` items are skipped; math is readable text converted from LaTeX, not typeset.
- **Diagram layouts are fixed.** The automatic style draws 11 layouts (title, points, steps, card, quiz, answer,
  versus, formula, code, tree, table). Bar charts, number lines, timelines and moving processes need a
  hand-written scene from `sv-manim-generator`.
- **The agents' writing quality.** Tests use hand-written example artifacts; they prove the validator, build and
  page work, not that every generated summary is good. That is what QA and the citation checks are for.
- **Study page interactions** were checked by hand in a Chromium-based browser (tabs, practice grading of every
  question type, timed exam, flashcard keyboard flow and FSRS states, search, theme, progress export, Arabic RTL
  page). There is no automated browser test suite.

## Known limitations
- Classification is heuristic; low-confidence results are flagged for you to confirm.
- DOCX has no fixed pages: citations point to text blocks ("¶ 3"), not printed pages.
- Formulas in PDFs are plain text; LaTeX is written by the agents and checked for syntax, not for meaning.
- Fuzzy quote matching accepts small differences (line breaks, OCR noise); it cannot prove the quote *supports* the
  claim - the QA agent checks that.
- Arabic and Sorani in PDF export and in the mind-map PNG depend on fonts/renderers (PNG skipped for Arabic script).
- **Kurdish.** Sorani (`ckb`) and Kurmanji (`kmr`) are detected, matched, translated and tested (`tests/test_kurdish.py`).
  Not covered: Kurdish OCR (Tesseract not installed here); Kurmanji written in Arabic script (Badini), which is
  detected as Sorani or Arabic; spoken Kurdish narration, since no voice engine here has a Sorani voice (espeak-ng has Kurmanji): Kurdish videos are captioned, or narrated in English, Arabic or Turkish. Some PDF
  makers store the joined forms of ێ and ڵ with wrong Unicode values: text read from those PDFs is wrong and the
  page gets a warning (PDFs exported by Word or LibreOffice read correctly). The PDF export of a Sorani pack looks
  right, but text copied out of it can contain wrong letters for the same reason.
- The limitation notes that `sv.py ingest` writes (e.g. "No past exam ...") are in English in every language.
- Right-to-left text inside math is not supported (math is always left-to-right).
- Progress is per browser; there is no sync service by design (export/import instead).
- Very large courses (hundreds of pages) work, but agents must be split by chapter; the orchestrator does this.
- `.7z`, `.rar`, `.msg`, `.djvu`, `.ps/.eps`, `.heic`, Kindle and `.chm` files are not read (the fix is reported).
- LibreOffice conversion takes about 10 s per file; e-book page numbers are PyMuPDF's layout, not an e-reader's.
- Without LibreOffice, `.odt`/`.odp`/`.rtf` are read as text without pages or layout, and the other office formats
  are not read.
- Spreadsheet formulas show their last saved values; dates appear as stored (often serial numbers).
- E-mail attachments are listed but not read; save them as files.
- Other AI agents: `install.py` copies the skills to the folders Codex, Gemini CLI, Copilot, Cursor, Windsurf and
  OpenCode document. Only Claude Code and OpenCode 1.18 were checked here (OpenCode lists both skills and all 16
  agents); the others were not run. Gemini CLI marks skills as experimental (enable them in its settings). Agents
  without subagents run the steps one after another, which is slower on large courses. Chat-only web apps that
  cannot run local Python cannot run the pipeline.
