#!/usr/bin/env python3
"""Install the skills in this repository (arXivisual) for AI coding agents.

Every supported agent reads skills in the open Agent Skills format (a folder with SKILL.md),
so the same skill folder is copied to each agent's skills directory. Where an agent also has
its own subagent format, the pipeline agents are converted to it; elsewhere the skill runs
each step itself from references/agents/*.md (SKILL.md says how).

    python install.py --list
    python install.py --platform codex,gemini            # user-level (your home folder)
    python install.py --platform all --project path/to/repo   # inside one project
    python install.py --platform cursor --dry-run

Standard library only. Files are copied over earlier copies of the same skill; nothing is
deleted, and a folder or agent file that is not ours is left alone unless --force is given.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILLS_SRC = ROOT / ".claude" / "skills"
AGENTS_SRC = ROOT / ".claude" / "agents"
# Known skills and the prefix of their pipeline agents; only those present in this checkout are installed.
AGENT_PREFIX = {"studyvisual": "sv-", "arxivisual": "arxiv-"}
SKILLS = tuple(s for s in AGENT_PREFIX if (SKILLS_SRC / s / "SKILL.md").is_file())

# name: (label, user skills dir, project skills dir, agent format, user agents dir, project agents dir)
PLATFORMS: dict[str, tuple] = {
    "claude": ("Claude Code", "~/.claude/skills", ".claude/skills", "claude", "~/.claude/agents", ".claude/agents"),
    "codex": ("OpenAI Codex", "~/.codex/skills", ".agents/skills", "codex", "~/.codex/agents", ".codex/agents"),
    "gemini": ("Gemini CLI", "~/.gemini/skills", ".gemini/skills", None, None, None),
    "copilot": ("GitHub Copilot (CLI, VS Code, cloud agent)", "~/.copilot/skills", ".github/skills", None, None, None),
    "cursor": ("Cursor", "~/.cursor/skills", ".cursor/skills", None, None, None),
    "windsurf": ("Windsurf", "~/.codeium/windsurf/skills", ".windsurf/skills", None, None, None),
    "opencode": ("OpenCode", "~/.config/opencode/skills", ".opencode/skills", "opencode",
                 "~/.config/opencode/agents", ".opencode/agents"),
    "agents": ("Any agent that reads the shared .agents/skills folder", "~/.agents/skills", ".agents/skills",
               None, None, None),
}

CLAUDE_ONLY_KEYS = ("argument-hint",)


def split_frontmatter(text: str) -> tuple[dict[str, str], str, str]:
    """Return (fields, raw frontmatter, body). Fields are single-line `key: value` pairs."""
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
    if not m:
        return {}, "", text
    raw = m.group(1)
    fields = {}
    for line in raw.splitlines():
        k, sep, v = line.partition(":")
        if sep and not line.startswith((" ", "\t")):
            fields[k.strip()] = v.strip()
    return fields, raw, text[m.end():]


def portable_skill_md(text: str) -> str:
    """SKILL.md for agents other than Claude: drop Claude-only frontmatter keys."""
    fields, raw, body = split_frontmatter(text)
    if not raw:
        return text
    kept = [ln for ln in raw.splitlines() if ln.partition(":")[0].strip() not in CLAUDE_ONLY_KEYS]
    return "---\n" + "\n".join(kept) + "\n---\n" + body


def toml_string(s: str) -> str:
    if "'''" not in s:
        return "'''\n" + s + "'''"
    esc = s.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return '"""\n' + esc + '"""'


def toml_basic(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def read_only(fields: dict[str, str]) -> bool:
    tools = {t.strip() for t in fields.get("tools", "").split(",") if t.strip()}
    return bool(tools) and not tools & {"Write", "Edit", "Bash"}


def codex_agent(name: str, fields: dict[str, str], body: str) -> str:
    sandbox = "read-only" if read_only(fields) else "workspace-write"
    return (f"name = {toml_basic(name)}\n"
            f"description = {toml_basic(fields.get('description', ''))}\n"
            f"sandbox_mode = {toml_basic(sandbox)}\n"
            f"developer_instructions = {toml_string(body.lstrip())}\n")


def opencode_agent(name: str, fields: dict[str, str], body: str) -> str:
    desc = fields.get("description", "").replace('"', "'")
    lines = ["---", f'description: "{desc}"', "mode: subagent"]
    if read_only(fields):
        lines += ["permission:", "  edit: deny", "  bash: deny"]
    return "\n".join(lines) + "\n---\n" + body.lstrip()


class Installer:
    def __init__(self, dry_run: bool, force: bool, out=None):
        self.dry_run, self.force, self.out = dry_run, force, out
        self.written: list[Path] = []
        self.skipped: list[str] = []

    def say(self, msg: str) -> None:
        print(msg, file=self.out or sys.stdout)

    def write(self, path: Path, data: bytes) -> None:
        if path.exists() and path.read_bytes() == data:
            return
        self.written.append(path)
        if not self.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def install_skill(self, skill: str, dest_root: Path, portable: bool) -> None:
        src, dest = SKILLS_SRC / skill, dest_root / skill
        mine = dest / "SKILL.md"
        if dest.exists():
            name = split_frontmatter(mine.read_text(encoding="utf-8", errors="replace"))[0].get("name") \
                if mine.is_file() else None
            if name != skill and not self.force:
                self.skipped.append(f"{dest} exists and is not the {skill} skill (use --force to copy over it)")
                return
        for f in sorted(src.rglob("*")):
            if f.is_dir() or "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            data = f.read_bytes()
            if portable and f.relative_to(src).as_posix() == "SKILL.md":
                data = portable_skill_md(data.decode("utf-8")).encode("utf-8")
            self.write(dest / f.relative_to(src), data)

    def install_agents(self, skills: list[str], fmt: str, dest: Path) -> None:
        for f in sorted(AGENTS_SRC.glob("*.md")):
            if not any(f.name.startswith(AGENT_PREFIX[s]) for s in skills):
                continue
            text = f.read_text(encoding="utf-8")
            fields, _, body = split_frontmatter(text)
            name = fields.get("name", f.stem)
            if fmt == "claude":
                target, out = dest / f.name, text
            elif fmt == "codex":
                target, out = dest / f"{name}.toml", codex_agent(name, fields, body)
            else:
                target, out = dest / f.name, opencode_agent(name, fields, body)
            if target.exists() and not self.force:
                old = target.read_text(encoding="utf-8", errors="replace")
                if "studyvisual skill" not in old and "arxivisual skill" not in old:
                    self.skipped.append(f"{target} exists and was not written by this installer (use --force)")
                    continue
            self.write(target, out.encode("utf-8"))

    def run(self, platforms: list[str], skills: list[str], project: Path | None) -> None:
        for p in platforms:
            label, user_dir, proj_dir, fmt, user_agents, proj_agents = PLATFORMS[p]
            base = (project / proj_dir) if project else Path(user_dir).expanduser()
            before = len(self.written)
            for s in skills:
                self.install_skill(s, base, portable=(p != "claude"))
            agents_note = "the skill runs each pipeline step itself"
            if fmt:
                adir = (project / proj_agents) if project else Path(user_agents).expanduser()
                self.install_agents(skills, fmt, adir)
                agents_note = f"agents in {adir}"
            n = len(self.written) - before
            verb = "would write" if self.dry_run else "wrote"
            self.say(f"{label}: {base}  ({verb} {n} file(s); {agents_note})")
        for s in self.skipped:
            self.say("skipped: " + s)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Install this repository's skills for AI coding agents.")
    ap.add_argument("--platform", default="", help="comma list: " + ",".join(PLATFORMS) + " or all")
    ap.add_argument("--skills", default=",".join(SKILLS), help="comma list (default: every skill in this checkout)")
    ap.add_argument("--project", help="install into this project folder instead of your home folder")
    ap.add_argument("--dry-run", action="store_true", help="show what would be written")
    ap.add_argument("--force", action="store_true", help="copy over folders or agent files that are not ours")
    ap.add_argument("--list", action="store_true", help="list platforms and where they install")
    a = ap.parse_args(argv)

    if a.list or not a.platform:
        for k, (label, user_dir, proj_dir, fmt, *_rest) in PLATFORMS.items():
            extra = f", {fmt} agents" if fmt else ""
            print(f"{k:9} {label}\n          home: {user_dir}   project: {proj_dir}{extra}")
        if not a.platform:
            print("\nChoose with --platform (for example --platform codex,gemini or --platform all).")
        return 0

    names = list(PLATFORMS) if a.platform.strip() == "all" else [x.strip() for x in a.platform.split(",") if x.strip()]
    bad = [x for x in names if x not in PLATFORMS]
    skills = [x.strip() for x in a.skills.split(",") if x.strip()]
    bad += [x for x in skills if x not in SKILLS]
    if bad:
        print("unknown: " + ", ".join(bad) + "\nplatforms: " + ", ".join(PLATFORMS) + "; skills: " + ", ".join(SKILLS),
              file=sys.stderr)
        return 2
    project = Path(a.project).resolve() if a.project else None
    if project and not project.is_dir():
        print(f"not a folder: {project}", file=sys.stderr)
        return 2
    inst = Installer(a.dry_run, a.force)
    inst.run(names, skills, project)
    if not a.dry_run:
        print("Done. Restart the agent so it picks up the skill. Python 3.10+ and "
              f"`pip install -r {ROOT / 'requirements.txt'}` are needed to run it.")
    return 1 if inst.skipped and not inst.written else 0


if __name__ == "__main__":
    sys.exit(main())
