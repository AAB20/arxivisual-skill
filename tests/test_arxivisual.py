"""arXivisual: skill files, PDF section parsing, the scene validator, the reader page and the installer."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "arxivisual"
SCRIPTS = SKILL / "scripts"
AGENTS = ("arxiv-section-analyzer", "arxiv-viz-planner", "arxiv-manim-generator", "arxiv-visual-qa", "arxiv-translator")
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


def run(*args, **kw):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                          env=ENV, **kw)


class Files(unittest.TestCase):
    def test_skill_and_agents_present(self):
        self.assertTrue((SKILL / "SKILL.md").is_file())
        for a in AGENTS:
            agent = ROOT / ".claude" / "agents" / f"{a}.md"
            self.assertTrue(agent.is_file(), a)
            self.assertEqual((SKILL / "references" / "agents" / f"{a}.md").read_bytes(), agent.read_bytes(), a)

    def test_plugin_manifest(self):
        d = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(d["name"], "arxivisual")
        self.assertEqual({Path(a).stem for a in d["agents"]}, set(AGENTS))


class Scripts(unittest.TestCase):
    def test_pdf_sections_on_a_small_pdf(self):
        import pymupdf
        tmp = Path(tempfile.mkdtemp())
        doc = pymupdf.open()
        body = ("Quicksort splits a list around a pivot element and sorts both parts. " * 6).strip()
        for n, title in enumerate(["Introduction", "Analysis", "Experiments"], 1):
            page = doc.new_page()
            page.insert_text((72, 80), f"{n}. {title}", fontsize=16)
            page.insert_textbox(pymupdf.Rect(72, 100, 520, 700), " ".join([body] * 4), fontsize=10)
        doc.save(tmp / "p.pdf")
        sys.path.insert(0, str(SCRIPTS))
        try:
            import pdf_sections
        finally:
            sys.path.remove(str(SCRIPTS))
        res = pdf_sections.parse_pdf_bytes((tmp / "p.pdf").read_bytes())
        self.assertTrue(res["sections"])
        self.assertIn("Quicksort", json.dumps(res))

    def test_example_scene_passes_static_validator(self):
        p = run(SCRIPTS / "validate_scene.py", SKILL / "references" / "example_scene.py", "--lang", "en")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(json.loads(p.stdout)["ok"])

    def test_build_reader_on_minimal_paper(self):
        tmp = Path(tempfile.mkdtemp()) / "2401.00001"
        (tmp / "en").mkdir(parents=True)
        (tmp / "paper.json").write_text(json.dumps({
            "arxiv_id": "2401.00001", "kind": "arxiv", "title": "A Test Paper", "authors": ["A. Author"],
            "abstract": "We test $x^2$.",
            "sections": [{"id": "S1", "title": "Introduction", "text": "Text of the introduction.", "equations": []}]}),
            encoding="utf-8")
        p = run(SCRIPTS / "build_reader.py", tmp, "--lang", "en")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("A Test Paper", next(tmp.rglob("*.html")).read_text(encoding="utf-8"))


class Installer(unittest.TestCase):
    def test_project_install_for_several_agents(self):
        tmp = Path(tempfile.mkdtemp())
        p = run(ROOT / "install.py", "--platform", "claude,codex,gemini,opencode", "--project", tmp)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for d in (".claude/skills", ".agents/skills", ".gemini/skills", ".opencode/skills"):
            self.assertTrue((tmp / d / "arxivisual" / "SKILL.md").is_file(), d)
        self.assertEqual(len(list((tmp / ".codex" / "agents").glob("arxiv-*.toml"))), len(AGENTS))
        self.assertEqual(len(list((tmp / ".opencode" / "agents").glob("arxiv-*.md"))), len(AGENTS))
        self.assertFalse((tmp / ".claude" / "skills" / "studyvisual").exists())


if __name__ == "__main__":
    unittest.main()
