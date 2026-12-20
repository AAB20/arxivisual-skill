# Changelog

## 1.1.0
- Studyvisual (course study packs) moved to its own repository, github.com/AAB20/studyvisual, with its full history.
  This repository holds arXivisual only again; the plugin is now named `arxivisual`
  (`/plugin marketplace add AAB20/arxivisual-skill`, then `/plugin install arxivisual@arxivisual`).
- `install.py` installs the skill for Claude Code, OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor, Windsurf and
  OpenCode; `AGENTS.md` for agents that open the repository.
- The skill runs each step itself when subagents are not available (`references/agents/`).
- Tests (`tests/test_arxivisual.py`): PDF sections, scene validator, reader page, installer.

## 1.0.0
- Narrated Manim explainer videos and a reader page for arXiv papers and research PDFs, in Arabic, Turkish and English.
