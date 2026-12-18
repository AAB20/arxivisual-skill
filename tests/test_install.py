"""install.py: the skills and agents for every supported AI agent."""
import io
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install  # noqa: E402


def run(*args):
    out = io.StringIO()
    with mock.patch("sys.stdout", out):
        code = install.main(list(args))
    return code, out.getvalue()


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_platforms_into_a_project(self):
        code, out = run("--platform", "all", "--project", str(self.p))
        self.assertEqual(code, 0, out)
        for name, (_, _, proj, fmt, _, proj_agents) in install.PLATFORMS.items():
            for skill in install.SKILLS:
                md = self.p / proj / skill / "SKILL.md"
                self.assertTrue(md.is_file(), md)
                fields = install.split_frontmatter(md.read_text(encoding="utf-8"))[0]
                self.assertEqual(fields["name"], skill)
                self.assertLessEqual(len(fields["description"]), 1024)
                # only Claude keeps its own frontmatter key; the open standard does not know it
                if proj != ".claude/skills":
                    self.assertNotIn("argument-hint", fields, name)
            self.assertTrue((self.p / proj / "studyvisual/scripts/sv.py").is_file())
            self.assertTrue((self.p / proj / "studyvisual/references/agents/sv-flashcard.md").is_file())
            self.assertTrue((self.p / proj / "arxivisual/references/agents/arxiv-viz-planner.md").is_file())
            self.assertFalse(list((self.p / proj).rglob("__pycache__")))
        self.assertIn("argument-hint", (self.p / ".claude/skills/studyvisual/SKILL.md").read_text(encoding="utf-8"))

    def test_agent_formats(self):
        run("--platform", "claude,codex,opencode", "--project", str(self.p))
        n = len(list((ROOT / ".claude/agents").glob("*.md")))
        self.assertEqual(len(list((self.p / ".claude/agents").glob("*.md"))), n)
        tomls = sorted((self.p / ".codex/agents").glob("*.toml"))
        self.assertEqual(len(tomls), n)
        for f in tomls:
            d = tomllib.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(d["name"], f.stem)
            self.assertTrue(d["description"] and d["developer_instructions"].strip())
        qa = tomllib.loads((self.p / ".codex/agents/sv-visual-qa.toml").read_text(encoding="utf-8"))
        self.assertEqual(qa["sandbox_mode"], "read-only")
        fc = tomllib.loads((self.p / ".codex/agents/sv-flashcard.toml").read_text(encoding="utf-8"))
        self.assertEqual(fc["sandbox_mode"], "workspace-write")
        self.assertIn("flashcards", fc["developer_instructions"])
        oc = (self.p / ".opencode/agents/sv-visual-qa.md").read_text(encoding="utf-8")
        self.assertIn("mode: subagent", oc)
        self.assertIn("edit: deny", oc)
        self.assertNotIn("edit: deny", (self.p / ".opencode/agents/sv-flashcard.md").read_text(encoding="utf-8"))

    def test_toml_escapes_triple_quotes(self):
        text = install.codex_agent("x", {"description": 'a "b"', "tools": "Read"}, "has ''' and \\frac and \"\"\"\n")
        d = tomllib.loads(text)
        self.assertEqual(d["developer_instructions"], "has ''' and \\frac and \"\"\"\n")
        self.assertEqual(d["description"], 'a "b"')

    def test_rerun_is_quiet_and_keeps_extra_files(self):
        run("--platform", "cursor", "--project", str(self.p))
        extra = self.p / ".cursor/skills/studyvisual/my-notes.txt"
        extra.write_text("mine", encoding="utf-8")
        code, out = run("--platform", "cursor", "--project", str(self.p))
        self.assertEqual(code, 0)
        self.assertIn("wrote 0 file(s)", out)
        self.assertEqual(extra.read_text(encoding="utf-8"), "mine")

    def test_leaves_foreign_folders_and_agents_alone(self):
        other = self.p / ".gemini/skills/studyvisual"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("---\nname: something-else\n---\nx\n", encoding="utf-8")
        mine = self.p / ".claude/agents/sv-flashcard.md"
        mine.parent.mkdir(parents=True)
        mine.write_text("my own agent", encoding="utf-8")
        code, out = run("--platform", "gemini,claude", "--skills", "studyvisual", "--project", str(self.p))
        self.assertIn("skipped:", out)
        self.assertIn("name: something-else", (other / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(mine.read_text(encoding="utf-8"), "my own agent")
        self.assertFalse((other / "scripts").exists())
        run("--platform", "gemini", "--skills", "studyvisual", "--project", str(self.p), "--force")
        self.assertTrue((other / "scripts/sv.py").is_file())

    def test_dry_run_writes_nothing(self):
        code, out = run("--platform", "all", "--project", str(self.p), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would write", out)
        self.assertEqual(list(self.p.iterdir()), [])

    def test_home_install_paths(self):
        env = {"HOME": str(self.p), "USERPROFILE": str(self.p)}
        with mock.patch.dict(os.environ, env):
            code, _ = run("--platform", "windsurf,copilot,codex", "--skills", "studyvisual")
        self.assertEqual(code, 0)
        self.assertTrue((self.p / ".codeium/windsurf/skills/studyvisual/SKILL.md").is_file())
        self.assertTrue((self.p / ".copilot/skills/studyvisual/SKILL.md").is_file())
        self.assertTrue((self.p / ".codex/skills/studyvisual/SKILL.md").is_file())
        self.assertTrue((self.p / ".codex/agents/sv-mindmap.toml").is_file())
        self.assertFalse((self.p / ".codex/agents/arxiv-translator.toml").exists())

    def test_bad_arguments(self):
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(run("--platform", "chatgpt-web", "--project", str(self.p))[0], 2)
            self.assertEqual(run("--platform", "codex", "--skills", "nope", "--project", str(self.p))[0], 2)
        code, out = run("--list")
        self.assertEqual(code, 0)
        for k in install.PLATFORMS:
            self.assertIn(k, out)

    def test_installed_copy_runs(self):
        run("--platform", "gemini", "--skills", "studyvisual", "--project", str(self.p))
        r = subprocess.run([sys.executable, str(self.p / ".gemini/skills/studyvisual/scripts/sv.py"), "--help"],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("video", r.stdout)

    def test_agent_copies_in_skills_match(self):
        for f in (ROOT / ".claude/agents").glob("*.md"):
            skill = "studyvisual" if f.name.startswith("sv-") else "arxivisual"
            copy = ROOT / ".claude/skills" / skill / "references/agents" / f.name
            self.assertEqual(copy.read_bytes(), f.read_bytes(), f.name)

    def test_plugin_manifest_lists_every_agent(self):
        import json
        d = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        listed = {Path(a).name for a in d["agents"]}
        self.assertEqual(listed, {f.name for f in (ROOT / ".claude/agents").glob("*.md")})


if __name__ == "__main__":
    unittest.main()
