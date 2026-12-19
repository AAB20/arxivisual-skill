# Stages: arXivisual → Studyvisual 1.0

Status of each phase of the migration. "Verified" lists what was actually run; see `docs/en/LIMITATIONS.md` for what
was not.

| # | Phase | Status | Verified by |
|---|---|---|---|
| 0 | Audit and migration plan | done | `docs/MIGRATION_PLAN.md` |
| 1 | Multi-source ingestion (PDF, DOCX, PPTX, text, images), page-level extraction, classification with user override, priorities, incremental re-ingest | done | `tests/test_extract.py`, `tests/test_pipeline.py` (IngestTests); fixtures in en/ar/tr, scanned and damaged PDFs |
| 1b | Every other file type: spreadsheets, web, e-mail, e-books, code, notebooks, subtitles, video subtitle tracks, archives, LibreOffice conversion, content sniffing | done (transcription, XPS/MOBI/CBZ and Apple/Visio formats untested) | `tests/test_formats.py` (31 tests incl. ingest -> validate -> build with sheet/line/time citations) |
| 2 | Evidence store, search, citation verification, cross-source analysis (terms, conflicts, duplicates, formulas, code, gaps) | done | `AnalysisTests`, `QuoteMatchTests`; validation of 21 example citations |
| 3 | Artifact schemas (13) and validator (schema, references, citations, per-artifact rules, QA exclusions) | done | `tests/test_schemas_modes_legacy.py`, `NegativeValidationTests` (15 broken artifacts) |
| 4 | Study modules A-G: summaries, explanations, mind maps (HTML/SVG/PNG/Mermaid, RTL), question bank (10 types), flashcards (FSRS-4.5), formula & code sheet, analytics | done | `ValidateBuildTests`, `tests/test_fsrs_analytics.py` (incl. Python/JS FSRS parity) |
| 5 | Offline interactive study page (en/ar/tr/ckb/kmr, light/dark, search, practice + timed exam, flashcards, planner, progress export/import) | done | payload tests; manual browser check of every tab, grading of each question type, flashcard flow, theme, search, progress export, Arabic RTL page |
| 6 | Exports: Markdown, answer key, CSV, Anki text, `.apkg` (genanki), PDF, mind-map files | done (`.apkg` untested: genanki not installed) | `ValidateBuildTests` |
| 7 | Nine agents + orchestrating skill, modes and parallel waves | done | agent files reviewed against the validator rules; `modes` tests. Agents were not run end-to-end on a real course in this session |
| 8 | Backward compatibility (arXivisual skill, agents, scripts unchanged; `--paper` route; videos reuse) | done | `LegacyTests` (PDF parsing, scene validator, reader build) |
| 9 | Documentation (en/ar/tr), changelog, tests | done | this file, `README*.md`, `docs/` |

## Test run
`python -m unittest discover -s tests` - 174 tests, all passing on Windows 11, Python 3.15 (2 skipped without Manim; with `SV_MANIM_PYTHON` pointing at Python 3.11 + Manim 0.22.1 all 174 run and pass, LaTeX not installed) (PyMuPDF 1.28.2, LibreOffice, FFmpeg,
python-docx, jsonschema, Node for the FSRS parity test). Python 3.11 byte-compiles all scripts and tests.
