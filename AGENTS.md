# arXivisual — instructions for AI coding agents

This repository holds the arXivisual skill in the open Agent Skills format (a folder with `SKILL.md`):
`.claude/skills/arxivisual/` turns one arXiv paper or research PDF into a reader page with narrated Manim
explainer videos, in Arabic, Turkish or English. The folder is named `.claude` for historical reasons.

Study packs from course material are a separate project, Studyvisual: github.com/AAB20/studyvisual.

## Using the skill from this checkout

If your tool did not load the skill by itself and the user asks to explain or visualize a paper with videos: read
`.claude/skills/arxivisual/SKILL.md` and follow it. Its pipeline agents are in `.claude/agents/`; if you cannot start
subagents, do each step yourself from `references/agents/<agent>.md` inside the skill folder, as SKILL.md explains.

## Installing for an agent

```
python install.py --list
python install.py --platform codex,gemini,copilot,cursor,windsurf,opencode
python install.py --platform all --project <repo>      # project-level instead of home folder
```

Then `pip install -r requirements.txt` (Python 3.10-3.13, plus FFmpeg and LaTeX).

## Working on this repository

- Tests: `python -m unittest discover -s tests` (standard library `unittest`).
- Keep `.claude/agents/*.md` and the copies in `references/agents/` identical.
