# Studyvisual 1.0 for AI coding agents: English · العربية · Türkçe · کوردی · Kurdî

Studyvisual turns your course material (lecture slides and PDFs, professor notes, textbook chapters, references,
past exams) into a **cited, offline study pack**: summaries, explanations at three levels, mind maps, practice tests
with answer keys, spaced-repetition flashcards, a formula sheet, learning analytics, and one interactive study page.
It works in **English, Arabic (right-to-left), Turkish and Kurdish** (Sorani `ckb`, right-to-left; Kurmanji `kmr`), and runs inside [Claude Code](https://claude.com/claude-code)
as a skill with nine subagents. Claude does the writing; Python scripts do extraction, checking and building. No
extra LLM API key, database or cloud service is needed.

**Every statement points back to a page** of a file you gave, or is labelled as an AI explanation. A validator checks
each quoted passage against the cited page before anything reaches the study page, and removes what fails.

Studyvisual grew out of [arXivisual](docs/ARXIVISUAL.md) (narrated Manim videos for research papers). That pipeline
is still here, unchanged: `/arxivisual <paper>` or `/studyvisual --paper <paper>`.

[العربية](README.ar.md) · [Türkçe](README.tr.md) · [کوردی (سۆرانی)](README.ckb.md) · [Kurdî (Kurmancî)](README.kmr.md)

```
/studyvisual "D:/courses/CS201/" --lang en
/studyvisual lectures/ textbook_ch2.pdf midterm_2024.pdf --mode exam --lang ar
/studyvisual week3_slides.pptx notes.docx --mode flashcards,mindmap --export anki,md --lang tr
/studyvisual output/cs201 --mode revision --progress progress-cs201.json
/studyvisual lectures/ --mode visual --narration system  # explainer videos with offline voices
/studyvisual --paper 1706.03762 --lang ar        # the original arXivisual video pipeline
```

## What you get
| | |
|---|---|
| **Sources** | Almost any file a course comes in: PDF, Word, PowerPoint, Excel, OpenDocument, CSV, text/Markdown/LaTeX, web pages, e-mails, e-books, source code, Jupyter notebooks, subtitles, images (OCR), ZIP/TAR archives; with LibreOffice also .doc/.ppt/.xls, Keynote, Pages and more; videos via their subtitles or local transcription ([full list](docs/en/FORMATS.md#input-formats)). Each file is classified as lecture, professor notes, textbook, academic reference, past exam or supplementary material; you can override it. |
| **Cross-source analysis** | Shared terms, coverage, duplicates, formulas, code, gaps (taught but not in the textbook, textbook-only). Conflicting definitions are shown **side by side with both citations**, never merged. |
| **Summaries** | Quick review, comprehensive, exam-focused (from past exams you gave, never predictions), per chapter, definitions, comparisons, examples, misconceptions. |
| **Explanations** | Beginner / intermediate / advanced for the hard concepts, with steps and examples; original terms kept. |
| **Mind map** | Interactive (collapsible) in the page, plus SVG, PNG (not for Arabic script), Mermaid; RTL layout for Arabic and Sorani. |
| **Practice tests** | 10 question types, 4 difficulty levels, learning objectives, explanations, citations; practice mode with instant feedback or timed exam mode; separate answer key. |
| **Flashcards** | 6 formats, deduplicated, FSRS-4.5 scheduling in the page (new / learning / scheduled / due / difficult / mastered); CSV and Anki export. |
| **Formula & code sheet** | LaTeX (rendered with KaTeX), variables, use cases; damaged formulas are flagged, never guessed. |
| **Analytics** | Accuracy per topic, weak topics (only after 3+ attempts), flashcard state, recommendations; never claims mastery. |
| **Explainer videos** | Short cited videos for the hardest topics (`--mode visual`), made offline by `sv.py video` with ffmpeg: one slide per idea, math as readable text, captions, the source pages on screen; in all five languages (Arabic and Sorani right-to-left). Videos can also be made straight from the study material, with no storyboard (`sv.py video --from all`): summaries, each chapter, definitions, misconceptions, concept explanations, the formula sheet and code, flashcards, practice quizzes (question, then answer) and the mind map. Silent with captions by default; narration with your computer's own voices, or Microsoft Edge voices if you allow it. Every video has the same look: dark diagram explainers with outlined boxes and arrows in one palette. When Manim is installed the boxes build up with the narration (the default `--engine auto`); otherwise the built-in slides show them. |
| **Study page** | One offline `study.html`: search, light/dark, language switch, source viewer links, planner, progress export/import. |

## How it works
```
 files ─► sv.py ingest ─► extract (pages/slides/blocks) ─► classify ─► sources/ + manifest.json
                                    │
                         sv.py analyze (terms, conflicts, formulas, code, gaps)
                                    │
             sv-source-ingestion (review types) · sv-source-reconciliation (topic map, conflicts)
                                    │
   ┌────────────── parallel ─────────────────────────────────────────────────────┐
   sv-academic-summarizer   sv-mindmap   sv-assessment   sv-flashcard   sv-visual-explainer
   └──────────────────────────────────┬──────────────────────────────────────────┘
                         sv.py validate (schemas + every citation) ─► repair loop (≤2)
                                    │
                         sv-quality-assurance (answer keys, support, tone) ─► qa-report
                                    │
                         sv.py build ─► study.html, practice-test.html, mindmap.html, md/csv/anki/pdf
```
Details: [docs/en/ARCHITECTURE.md](docs/en/ARCHITECTURE.md) · agents: [docs/en/AGENTS.md](docs/en/AGENTS.md).

## Install as a Claude Code plugin
```
/plugin marketplace add AAB20/arxivisual-skill
/plugin install studyvisual@studyvisual
```
This adds both skills (`/studyvisual`, `/arxivisual`) and their 16 agents to every project. Then install the Python
packages below once; the scripts run with the Python on your `PATH`.

## Install for other AI agents
The skills use the open Agent Skills format (a folder with `SKILL.md`), so they work in other agents too. Clone this
repository and run the installer with the agents you use:
```
python install.py --list
python install.py --platform codex,gemini,copilot,cursor,windsurf,opencode
python install.py --platform all --project path/to/your/repo     # one project instead of your home folder
```
| Agent | Skills go to (home / project) | Pipeline agents |
|---|---|---|
| Claude Code | `~/.claude/skills` / `.claude/skills` | yes |
| OpenAI Codex | `~/.codex/skills` / `.agents/skills` | yes, as `~/.codex/agents/*.toml` |
| Gemini CLI | `~/.gemini/skills` / `.gemini/skills` | no: the skill runs each step itself |
| GitHub Copilot (CLI, VS Code, cloud agent) | `~/.copilot/skills` / `.github/skills` | no: the skill runs each step itself |
| Cursor | `~/.cursor/skills` / `.cursor/skills` | no: the skill runs each step itself |
| Windsurf | `~/.codeium/windsurf/skills` / `.windsurf/skills` | no: the skill runs each step itself |
| OpenCode | `~/.config/opencode/skills` / `.opencode/skills` | yes, as subagents |
| Others that read `.agents/skills` | `~/.agents/skills` / `.agents/skills` | no |

Where an agent has no subagents, the skill does each step one after another from `references/agents/*.md`; the
scripts, validation and citations are the same. Install for one agent per folder: some agents also read other agents'
folders (Cursor and OpenCode read `.claude/skills`; Gemini CLI reads `.agents/skills`), so a second copy only adds a
duplicate. Agents that cannot run local Python (chat-only web apps) cannot run the pipeline. In claude.ai, upload
`dist/studyvisual.skill`. Tested here: Claude Code, and OpenCode 1.18 (it lists the skills and all 16 agents); the
others were installed to their documented folders but not run. Opening this repository in any agent also works:
[AGENTS.md](AGENTS.md) tells it where the skills are.

## Setup
Python 3.10 or newer. Only PyMuPDF is required for the study pipeline.

Windows:
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install pymupdf python-docx
.venv\Scripts\python .claude\skills\studyvisual\scripts\sv.py doctor
```
macOS / Linux:
```bash
python3 -m venv .venv && .venv/bin/pip install pymupdf python-docx
.venv/bin/python .claude/skills/studyvisual/scripts/sv.py doctor
```
Optional: LibreOffice (legacy and Apple/OpenDocument office files), `genanki` (Anki `.apkg`), Tesseract with
`eng+ara+tur` data, plus `ckb`/`kmr` for Kurdish (scanned pages), FFmpeg or `faster-whisper` (lecture recordings), and for videos the full
`requirements.txt` plus FFmpeg and LaTeX ([docs/en/INSTALL.md](docs/en/INSTALL.md)).

Open this folder in Claude Code and run `/studyvisual <files>`. To use it in other projects, copy
`.claude/skills/studyvisual` to `~/.claude/skills/` (add `.claude/skills/arxivisual` only for `--paper`), and
`.claude/agents/sv-*.md` (and `arxiv-*.md` for `--paper`) to `~/.claude/agents/`.

Output goes to `output/<course-id>/` ([docs/en/FORMATS.md](docs/en/FORMATS.md)):
```
manifest.json  sources/  analysis/  summaries/  explanations/  mindmaps/  assessments/  flashcards/
formulas/  qa/  analytics/  exports/  <lang>/videos/  study.html
```

## Privacy
Your files stay on your machine. Nothing is uploaded. The study page makes no network requests except loading the
KaTeX math renderer from a CDN when online (without it, formulas show as LaTeX source). Progress is stored in the
browser's local storage; you can export, import and reset it. Optional external services (Gemini TTS for video
narration) are used only if you configure them yourself.

## Tests
```bash
python -m unittest discover -s tests -v
```
174 tests (two Manim tests skipped when Manim is missing) on synthetic fixtures (English/Arabic/Turkish PDFs, Sorani and Kurmanji documents, a DOCX handout, a PPTX, a past exam, about 30 other file formats, a conflicting
definition, a scanned page, a damaged PDF, formulas and code): extraction, classification, citations, validation
(including 15 deliberately broken artifacts), study-page payload, RTL build, exports, FSRS (Python vs the page's
JavaScript), analytics, schemas, and the legacy arXivisual scripts. See [docs/en/LIMITATIONS.md](docs/en/LIMITATIONS.md)
for what is not covered.

## Documentation
English: [install](docs/en/INSTALL.md) · [CLI](docs/en/CLI.md) · [workflows](docs/en/WORKFLOWS.md) ·
[architecture](docs/en/ARCHITECTURE.md) · [agents](docs/en/AGENTS.md) · [schemas](docs/en/SCHEMAS.md) ·
[formats](docs/en/FORMATS.md) · [troubleshooting](docs/en/TROUBLESHOOTING.md) · [limitations](docs/en/LIMITATIONS.md)
· [changelog](CHANGELOG.md) · [migration from arXivisual](docs/MIGRATION_PLAN.md) · [arXivisual guide](docs/ARXIVISUAL.md)

العربية: [README.ar.md](README.ar.md) · [دليل الاستخدام](docs/ar/GUIDE.md)
Türkçe: [README.tr.md](README.tr.md) · [Kullanım kılavuzu](docs/tr/GUIDE.md)
کوردی (سۆرانی): [README.ckb.md](README.ckb.md) · Kurdî (Kurmancî): [README.kmr.md](README.kmr.md)

## License
Apache License 2.0, see [LICENSE](LICENSE). Study material is AI-generated from your sources and can contain
mistakes; check the cited pages before you rely on it.
