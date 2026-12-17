# Phase 0: repository audit and migration plan

Audit date: 2026-12-17. Base commit: `8b8cb42 Publish arxivisual skill for Claude Code`.

## What the repository contained

| Area | Files | Notes |
|---|---|---|
| Orchestrator skill | `.claude/skills/arxivisual/SKILL.md` | 9-step pipeline, Claude does all reasoning through subagents; no LLM API key. |
| Subagents (5) | `.claude/agents/arxiv-{section-analyzer,viz-planner,manim-generator,visual-qa,translator}.md` | Each writes one JSON or scene file; paths passed by the orchestrator. |
| Ingestion | `scripts/fetch_paper.py`, `scripts/pdf_sections.py` | arXiv HTML/ar5iv/PDF; local PDF with font-size heading detection; ar/tr/en language detection; TOC, header/footer, references removal. No page numbers survive into `paper.json`. |
| Animation | `scripts/axv_runtime.py`, `validate_scene.py`, `render.py`, `extract_frames.py` | Manim + manim-voiceover; Arabic shaping via Pango `MarkupText` with bidi isolates; static AST validator; frame sampling for QA. |
| TTS | `edge_tts_service.py`, `gemini_tts_service.py` | edge-tts by default, Gemini optional with env key. |
| Reader | `build_reader.py`, `templates/reader.html`, `i18n/{en,ar,tr}.json` | Static page, RTL, KaTeX from CDN, language switcher. No interactivity beyond `<details>`. |
| Checks | `doctor.py` | Environment preflight. |
| Tests | none | No automated tests existed. |

## Reusable as-is
- The whole Manim chain (runtime, validator, renderer, frame extraction, TTS services) and the three visual agents (planner, generator, visual QA). Studyvisual's visual mode calls them unchanged.
- `pdf_sections.detect_language`, `clean_text` (ligatures, Arabic presentation forms), the heading vocabulary in three languages.
- The JSON-repair trick in `build_reader.load_json` (LaTeX single backslashes).
- RTL and font conventions of the reader template.

## Limitations found
1. Page provenance is lost: `pdf_sections` merges pages into section text, so nothing could be cited by page.
2. One document per run; no notion of source type or authority.
3. No DOCX/PPTX/image input, no OCR path (scanned PDFs stop the run).
4. No schema validation of agent output; malformed JSON is repaired silently in the reader builder.
5. Reader is read-only; no quizzes, flashcards, progress, search, theme switch.
6. No tests.
7. Python 3.10-3.13 is required only by Manim; the text pipeline has no such limit.

## Regression risks and how they are avoided
| Risk | Mitigation |
|---|---|
| Renaming `arxivisual` breaks `/arxivisual` users | The `arxivisual` skill directory and its five agents stay in place, unchanged. Studyvisual is a new sibling skill. `/studyvisual --paper <id>` routes to the legacy workflow. |
| Shared scripts drift | Studyvisual imports `pdf_sections` helpers and calls `render.py`/`validate_scene.py` by path instead of copying them. A backward-compatibility test imports the legacy modules and builds a legacy reader page. |
| Output folder collision | Studyvisual writes to `output/<course-id>/` with a `manifest.json` whose `kind` is `studyvisual-course`; legacy runs write `paper.json` there. The builders check for their own marker. |
| Manim Python limit blocks students without Manim | The study pipeline runs on any Python ≥3.10 with PyMuPDF; Manim is only required for `--mode visual`. |

## Design decisions
- **Split of work.** Deterministic, testable steps are Python (extraction, page-level evidence store, classification heuristics, cross-source candidate detection, schema and citation validation, dedup, exports, reader build, analytics, FSRS). Judgement steps (summaries, explanations, questions, flashcards, conflict judgement, mind-map relations, translation) are subagents that must cite evidence that the validator then checks against the extracted page text.
- **Citations are verified, not trusted.** An agent cites `{source_id, page, quote}`. `sv.py validate` normalizes and searches for the quote on that page; a miss is an error and the item is excluded from the reader. Content without a source is labelled `ai_explanation` or `inference`.
- **Conflicts are never merged.** `sv.py analyze` only flags candidate conflicts; the reconciliation agent must record each side with its own citation.
- **No new mandatory dependencies.** PyMuPDF (already required). python-docx is optional (a built-in zip + XML reader handles plain DOCX); PPTX is read with the standard library (zip + XML); OCR (PyMuPDF's Tesseract binding, needs the Tesseract program) and genanki are optional with an explained fallback.
- **Offline reader.** One self-contained `study.html` with embedded data and vanilla JS; progress in `localStorage` with JSON export/import. KaTeX is loaded from a CDN when online; offline, formulas show as LaTeX source.
- **Tests with the standard library** (`unittest`) so they run without pytest.

## Phase order
See `STAGES.md`.
