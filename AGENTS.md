# Studyvisual — instructions for AI coding agents

This repository holds two skills in the open Agent Skills format (a folder with `SKILL.md`):

- `.claude/skills/studyvisual/` — turns course material into a cited, offline study pack
  (summaries, explanations, mind maps, practice tests, flashcards, formula sheet, videos) in
  English, Arabic, Turkish or Kurdish (Sorani, Kurmanji).
- `.claude/skills/arxivisual/` — narrated Manim explainer videos for one arXiv paper or research PDF.

The folder is named `.claude` for historical reasons; nothing in the skills needs Claude.

## Using the skills from this checkout

If your tool did not load the skill by itself and the user asks to study course files, make
flashcards, quizzes, summaries or mind maps, or explain a paper with videos: read
`.claude/skills/studyvisual/SKILL.md` (or `.claude/skills/arxivisual/SKILL.md`) and follow it.
Its pipeline agents are in `.claude/agents/`; if you cannot start subagents, do each step yourself
from `references/agents/<agent>.md` inside the skill folder, as SKILL.md explains.

## Installing for an agent

```
python install.py --list
python install.py --platform codex,gemini,copilot,cursor,windsurf,opencode
python install.py --platform all --project <repo>      # project-level instead of home folder
```

Then `pip install -r requirements.txt` (Python 3.10+).

## Working on this repository

- Tests: `python -m unittest discover -s tests` (standard library `unittest`).
- Keep `.claude/agents/*.md` and the copies in each skill's `references/agents/` identical.
- Never invent citations; every generated claim must point to a page of a source the user gave.
