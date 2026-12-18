---
name: arxivisual
description: Turn an arXiv paper, or any uploaded research PDF (paper, thesis, dissertation, academic or technical report), into a scrollable reader page with narrated Manim explainer videos, in Arabic (RTL), Turkish or English. Use when the user gives an arXiv id or link, or a .pdf file path or PDF URL, and wants it visualized, animated, explained with videos, or translated into Arabic/Turkish ("/arxivisual 1706.03762 --lang ar", "make a Turkish video explainer of this paper", "اشرح هذه الورقة بالفيديو", "bu makaleyi görselleştir", "/arxivisual D:/thesis.pdf --lang ar", "اشرح هذا التقرير الأكاديمي", "bu tezi videolarla anlat").
argument-hint: <arxiv-id-or-url | file.pdf | pdf-url> [--id NAME] [--lang ar|tr|en] [--max-videos N] [--sections S2,S3] [--narration ar|tr|en] [--voice NAME] [--tts edge|gemini] [--quality l|m|h]
---

# arXivisual

You orchestrate a multi-agent pipeline: fetch paper → pick concepts → plan → write Manim → validate → render → visual QA → localize → build reader page.
The AI agent running this skill does all the reasoning (through the subagents below when it has them); no external LLM API key is used.
When this skill comes from the `studyvisual` plugin, the agents are listed as `studyvisual:arxiv-...`; use
whichever form the available agent list shows.

No agents (an AI tool without subagents, such as Gemini CLI, Copilot, Cursor or Windsurf, the skill uploaded on its own,
or no `arxiv-*` entries in the agent list): do each agent step yourself, one after another, following that agent's
instructions in `references/agents/<agent>.md` (e.g. `references/agents/arxiv-viz-planner.md`). Where this file says
to send errors back to the same agent, fix the file yourself instead.

`$SKILL` below means this skill's base directory (shown when the skill loads, e.g. `.claude/skills/arxivisual`).
`$OUT` means `output/<id>` (the arXiv id, or the folder name fetch_paper prints for a PDF) in the current working directory, and `$LD` means `$OUT/<lang>`.
Use the Python interpreter the user set up (a `.venv` in the project if one exists: `.venv/Scripts/python` on Windows, `.venv/bin/python` elsewhere).

## Arguments
- paper (required; ask if missing), one of:
  - an arXiv id (`1706.03762`) or any arxiv.org URL;
  - a local PDF: a research paper, thesis/dissertation, or academic/technical report (`D:/papers/thesis.pdf`). If the user attached or dropped a file, use its path;
  - a URL that ends in `.pdf` (not on arxiv.org).
- `--id NAME` (PDF only) the output folder name; default is made from the file name.
- `--lang` on-screen and page language: `ar` (default if the user writes in Arabic), `tr` (default if the user writes in Turkish), else `en`.
- `--narration` voice language, defaults to `--lang`.
- **Default: one video per section.** Every content section of the paper gets its own explainer video, in paper order.
- `--max-videos N` switches to *top-N mode*: only the N best concepts across the whole paper (the old behaviour).
- `--sections S2,S3` limits the run to the listed section ids (still one video each).
- `--quality` default `m` (`l` for quick drafts; a full paper is 6-10 videos, so `l` is worth it for a first pass).
- `--voice` any edge-tts voice, e.g. `ar-EG-SalmaNeural`, `tr-TR-EmelNeural`; with `--tts gemini`, a Gemini voice such as `Kore`, `Charon` (default), `Puck`, `Aoede`.
- `--tts` voice engine: `edge` (default, free, no key) or `gemini` (Google AI Studio Gemini TTS, more natural delivery). Gemini needs `GEMINI_API_KEY` in the environment, which the user sets themselves: never ask for the key, write it to a file or pass it on the command line. Without the key render.py falls back to edge-tts and reports `"tts": "edge (no GEMINI_API_KEY)"`; say so in the final report. Optional env: `AXV_GEMINI_MODEL` (default `gemini-3.8-flash-tts`), `AXV_GEMINI_STYLE` (delivery instruction). Switching engines on an existing run only needs step 6 again (re-render); scenes do not change.

## Pipeline

Track the steps in your task list. Tell the user briefly what is happening between steps; a full run takes several minutes.

### 1. Preflight
`python $SKILL/scripts/doctor.py --lang <lang>`. On FAIL lines, show the fixes and stop unless the user only wants the reader page without videos (then skip steps 4-7).

### 2. Fetch
`python $SKILL/scripts/fetch_paper.py <paper> --out output [--id NAME]` → `$OUT/paper.json`. The command prints the id, the section list and, for a PDF, `doc_type` (paper or report), `source_lang`, `heading_scheme` and `warnings`.

For a PDF (`kind: "pdf"`), check the result before going on, then tell the user what was found:
- Sections come from the PDF's headings: chapters for a thesis or report ("Chapter 2", "2. BÖLÜM", "الفصل الثاني"), numbered sections otherwise. Front matter (table of contents, declarations, acknowledgements, lists of figures) and references are dropped; the abstract (Abstract / Özet / المستخلص) goes into `abstract`.
- If `heading_scheme` is `pages`, no headings were found and the text was cut into page ranges: say so; offer to continue or to let the user name the sections.
- If `warnings` mention undecodable characters, or the command says there is no text layer (a scanned PDF), stop and tell the user: the PDF needs OCR or a re-export first.
- A long report can have 8-12 chapters, which means 8-12 videos (about 3-5 minutes each). Say how many before starting; for long reports suggest `--max-videos` or `--sections`.
- PDF text has no LaTeX: `equations` is empty and formulas appear as plain text. Agents write the LaTeX themselves from the text (tell the planners and generators so).
- `source_lang` can be `ar` or `tr` as well as `en`: pass it to the translator, which then summarizes rather than translates when the source and page languages match.
Create `$LD/plans`, `$LD/scenes`, `$LD/videos`.

### 3. Pick concepts (agent: `arxiv-section-analyzer`)
Decide the video units first:
- Every top-level section in `paper.json` is a unit (abstract, references, appendices and acknowledgements are not).
- A section under ~400 chars joins the next section's unit (or the previous one, if it is last); the unit's id list holds both, e.g. `S6+S7`.
- With `--sections`, keep only those units.

Launch one analyzer per unit **in parallel**. Prompt each with: path to `paper.json`, the section id(s), the mode, and the output path `$OUT/analysis/<first_section_id>.json`.
- **Per-section mode (default):** tell the analyzer `mode: per-section`. It must return exactly one candidate for the unit; for a section with nothing to animate (related work, conclusion, evaluation) that is an `overview` candidate. Number the videos 1..N in paper order: video n belongs to unit n. If an analysis file already exists from an earlier run in top-N mode, re-run the analyzer for that unit in per-section mode.
- **Top-N mode (`--max-videos N`):** tell it `mode: top-n`. Read all analysis files, rank candidates by `priority` (5 = best), prefer spreading across sections and visualization types, and keep the top N. Number them 1..N.

Tell the user how many videos will be made and roughly how long it takes (about 3-5 minutes per video at quality `m`).

### 4. Plan (agent: `arxiv-viz-planner`)
One planner per chosen candidate, **in parallel** (batches of about 6 if there are more). Give it: `paper.json` path, the candidate JSON, the language codes, and the output path `$LD/plans/<n>.json`.

### 5. Write scenes (agent: `arxiv-manim-generator`)
One generator per plan, **in parallel** (batches of about 6 if there are more). Give it: plan path, output path `$LD/scenes/scene_<n>.py`, scene class name `Scene<n>`, `lang`, `narration`, and the absolute path of `$SKILL`. The generator self-checks with `validate_scene.py` before it returns.

### 6. Render with a repair loop (at most 3 attempts per scene)
For each scene (two at a time; renders are CPU heavy). Run steps 6 and 7 per video as soon as it renders, so QA overlaps the next renders:
1. `python $SKILL/scripts/validate_scene.py $LD/scenes/scene_<n>.py --lang <lang> --import-test`
2. If ok: `python $SKILL/scripts/render.py $LD/scenes/scene_<n>.py --lang <lang> [--narration ..] [--voice ..] [--tts ..] --quality <q>`
3. On a validation or render failure, send the issue JSON / traceback to the **same** generator agent (SendMessage to its agent id) and ask it to fix the file, then retry. After 3 failed attempts, drop that video and say so in the final report.

### 7. Visual QA (agent: `arxiv-visual-qa`)
For each video: `python $SKILL/scripts/extract_frames.py $LD/videos/scene_<n>.mp4`, then give the frame PNG paths, the plan path and the lang to a QA agent (in parallel across videos).
Frames are taken at fixed times, so a frame can catch an object mid-move. Before acting on a `major` verdict, confirm each flagged issue persists: re-run `extract_frames.py <video> --at <t+1.5> <t+3>` around the flagged frame time and look at the new frames yourself. Drop issues that vanish once the animation settles.
A confirmed `major` verdict gets one repair round: send the issues to the generator, re-validate, re-render. `minor` is noted, not fixed.

### 8. Localize the page text (agent: `arxiv-translator`)
One translator for the whole paper (split into two if there are more than ~12 sections). It writes `$LD/reader.json` with the title, abstract and a summary per section in the target language. Run this **in parallel with steps 4-7**, right after step 2, since it only needs `paper.json`.

### 9. Build the page
`python $SKILL/scripts/build_reader.py $OUT --lang <lang>` → `$LD/index.html`.
Open it for the user (browser pane if available) and report: page path, a table of section → video title → length, any section left without a video and why.

## Rules that apply throughout
- Never put Arabic in `Tex`/`MathTex`; scene text goes through `ltext()` (details in `references/i18n-text.md`).
- Keep math as LaTeX. Translators and planners never translate symbols, variable names or equations.
- Layout rules for scenes are in `references/manim-rules.md`; JSON shapes in `references/schemas.md`. Pass these paths to agents rather than pasting them.
- Re-running for another language reuses `paper.json` and the analysis; start at step 4 with a new `$LD`.
- Generated output is AI-written: the page footer says so. Do not claim a video is correct without the QA step having looked at it.
