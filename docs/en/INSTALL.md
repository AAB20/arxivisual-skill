# Install

## Requirements
| Need | For | Check |
|---|---|---|
| Python 3.10+ | everything | `python --version` |
| `pymupdf` | PDF extraction, PNG/PDF export (required) | `sv.py doctor` |
| `python-docx` (optional) | better DOCX extraction (tables); a built-in reader works without it | `sv.py doctor` |
| `genanki` (optional) | `flashcards.apkg`; otherwise an Anki text import file is written | `sv.py doctor` |
| Tesseract + `eng`, `ara`, `tur` data, and `ckb`/`kmr` for Kurdish (optional) | OCR of scanned PDFs and images | `sv.py doctor` |
| LibreOffice (optional) | .doc, .rtf, .ppt, .xls, .odt/.odp with pages, Keynote, Pages, Numbers, Visio, Publisher, WordPerfect | `sv.py doctor` |
| FFmpeg (optional) | subtitle tracks inside videos | `sv.py doctor` |
| `faster-whisper` (optional) | local transcription of audio/video without subtitles (downloads a speech model on first use) | `sv.py doctor` |
| Node.js (optional) | only for the FSRS JavaScript parity test | `node --version` |
| Python 3.10-3.13, Manim, FFmpeg, LaTeX, edge-tts | videos (mode `visual`) and the arXivisual pipeline | `python .claude/skills/arxivisual/scripts/doctor.py` |

## Which AI agent
Claude Code: the plugin (`/plugin install studyvisual@studyvisual`) or a copy of `.claude/skills` and `.claude/agents`.
Codex, Gemini CLI, Copilot, Cursor, Windsurf, OpenCode: `python install.py --platform <names>` from a clone (see
`python install.py --list` and the README table). The Python steps below are the same for every agent.

## Steps
Windows (PowerShell):
```powershell
git clone https://github.com/AAB20/arxivisual-skill.git
cd arxivisual-skill
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install pymupdf python-docx genanki
.venv\Scripts\python .claude\skills\studyvisual\scripts\sv.py doctor
```
macOS / Linux:
```bash
git clone https://github.com/AAB20/arxivisual-skill.git && cd arxivisual-skill
python3 -m venv .venv && .venv/bin/pip install pymupdf python-docx genanki
.venv/bin/python .claude/skills/studyvisual/scripts/sv.py doctor
```
For videos as well: `pip install -r requirements.txt`, then FFmpeg and a LaTeX distribution (see
[../ARXIVISUAL.md](../ARXIVISUAL.md#setup)).

### LibreOffice (optional)
Free, from libreoffice.org (Windows: `winget install TheDocumentFoundation.LibreOffice`; macOS:
`brew install --cask libreoffice`; Debian/Ubuntu: `apt install libreoffice`). It is found on `PATH` or in its standard
install folder.

### OCR (optional)
- Windows: install Tesseract (e.g. the UB Mannheim build), tick Arabic and Turkish language data, and make sure
  `tesseract` is on `PATH` (or set `TESSDATA_PREFIX` to the `tessdata` folder).
- macOS: `brew install tesseract tesseract-lang`. Debian/Ubuntu: `apt install tesseract-ocr tesseract-ocr-ara tesseract-ocr-tur`.
For Kurdish, add `ckb.traineddata` (Sorani) and/or `kmr.traineddata` (Kurmanji) from the Tesseract `tessdata`
repository to the `tessdata` folder; Studyvisual uses every one of `eng ara tur ckb kmr` that is installed.
Without Tesseract, scanned pages are reported as "needs OCR" and are not used as evidence.

## Use in Claude Code
Open the repository folder in Claude Code and type `/studyvisual <files or folders>`.
For all projects: copy `.claude/skills/studyvisual` (and `.claude/skills/arxivisual` for videos) to
`~/.claude/skills/`, and `.claude/agents/sv-*.md` (and `arxiv-*.md`) to `~/.claude/agents/`.

## Verify
```bash
python -m unittest discover -s tests -v
```
