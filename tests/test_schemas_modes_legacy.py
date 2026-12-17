"""Schema files in sync, validator agrees with jsonschema, mode planning, and the legacy arXivisual skill."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ARTIFACTS, AXV_SCRIPTS, ROOT, SV_SCRIPTS, CourseFixture, resolve, run_sv, source_ids
from svlib.modes import MODES, steps_for
from svlib.schemas import SCHEMAS
from svlib.validate import check_schema

SCHEMA_DIR = SV_SCRIPTS.parent / "schemas"
FAKE_IDS = {fn: f"src-{i:08x}" for i, fn in enumerate(__import__("helpers").PLACEHOLDERS.values(), 1)}


def fixture(name):
    return json.loads(resolve((ARTIFACTS / f"{name}.json").read_text(encoding="utf-8"), FAKE_IDS))


NAMES = ["topic-map", "summaries", "explanations", "formula-sheet", "mindmap", "question-bank", "flashcards", "qa-report"]


class SchemaTests(unittest.TestCase):
    def test_schema_files_match_code(self):
        for name, schema in SCHEMAS.items():
            with self.subTest(name=name):
                f = SCHEMA_DIR / f"{name}.schema.json"
                self.assertTrue(f.exists(), "run: python sv.py schemas --write")
                self.assertEqual(json.loads(f.read_text(encoding="utf-8")), schema)

    def test_fixture_artifacts_pass_own_validator(self):
        for name in NAMES:
            with self.subTest(name=name):
                self.assertEqual(check_schema(fixture(name), SCHEMAS[name]), [])

    def test_validator_agrees_with_jsonschema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
        for name in NAMES:
            data = fixture(name)
            jsonschema.Draft202012Validator(SCHEMAS[name]).validate(data)
            # and a broken copy is rejected by both
            broken = json.loads(json.dumps(data))
            broken["schema_version"] = 7
            self.assertTrue(check_schema(broken, SCHEMAS[name]))
            self.assertFalse(jsonschema.Draft202012Validator(SCHEMAS[name]).is_valid(broken))

    def test_all_schemas_are_valid_draft_2020_12(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
        for name, schema in SCHEMAS.items():
            with self.subTest(name=name):
                jsonschema.Draft202012Validator.check_schema(schema)


class ModeTests(unittest.TestCase):
    def test_every_mode_plans(self):
        for m in MODES:
            with self.subTest(mode=m):
                plan = steps_for([m])
                self.assertTrue(plan["steps"])
                self.assertTrue(all(st["agent"] for st in plan["steps"]))

    def test_modes_combine_without_duplicates(self):
        plan = steps_for(["exam", "flashcards", "mindmap"])
        names = [st["step"] for st in plan["steps"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("flashcards", names)
        self.assertIn("mindmap", names)

    def test_cli_modes(self):
        _, out = run_sv("modes", "--mode", "exam,flashcards")
        self.assertIn("sv-assessment", json.dumps(out))
        code, _ = run_sv("modes", "--mode", "nonsense", check=False)
        self.assertNotEqual(code, 0)


class CliTests(unittest.TestCase):
    def test_doctor_runs(self):
        _, out = run_sv("doctor")
        self.assertIn("python", json.dumps(out).lower())

    def test_status(self):
        course = CourseFixture.fresh()
        _, out = run_sv("status", course)
        self.assertEqual(out["course"], "cs201")

    def test_show_and_missing_page(self):
        course = CourseFixture.fresh(with_artifacts=False)
        sid = source_ids(course)["Lecture4_hashing.pptx"]
        _, out = run_sv("show", course, sid, 2)
        self.assertIn("Load factor", out["text"])
        code, _ = run_sv("show", course, sid, 99, check=False)
        self.assertNotEqual(code, 0)

    def test_ingest_nothing_readable_fails_cleanly(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "x.doc").write_bytes(b"\xd0\xcf\x11\xe0")
        code, out = run_sv("ingest", tmp / "course", tmp / "x.doc", check=False)
        self.assertNotEqual(code, 0)
        self.assertIn("error", out)


class DocsExamplesTests(unittest.TestCase):
    def test_bundled_agent_copies_match_agents(self):
        """references/agents/ is what the skill reads when uploaded without its agents; it must equal .claude/agents."""
        root = Path(__file__).resolve().parents[1] / ".claude"
        agents = sorted((root / "agents").glob("sv-*.md"))
        copies = root / "skills" / "studyvisual" / "references" / "agents"
        self.assertEqual([a.name for a in agents], sorted(c.name for c in copies.glob("*.md")))
        for a in agents:
            self.assertEqual(a.read_bytes(), (copies / a.name).read_bytes(), a.name)

    def test_reference_examples_match_tested_fixtures(self):
        """references/examples/ is what agents read; it must be the artifact set the tests validate."""
        ex = ROOT / ".claude" / "skills" / "studyvisual" / "references" / "examples"
        fixtures = sorted(p.name for p in ARTIFACTS.glob("*.json"))
        self.assertEqual(sorted(p.name for p in ex.glob("*.json")), fixtures)
        for name in fixtures:
            self.assertEqual((ex / name).read_bytes(), (ARTIFACTS / name).read_bytes(), name)

    def test_agent_files_exist_with_frontmatter(self):
        agents = ROOT / ".claude" / "agents"
        for name in ["source-ingestion", "source-reconciliation", "academic-summarizer", "mindmap", "assessment",
                     "flashcard", "visual-explainer", "localization", "quality-assurance"]:
            text = (agents / f"sv-{name}.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith(f"---\nname: sv-{name}\n"), name)
            self.assertIn("\ndescription: ", text.split("---")[1])
            self.assertIn("\ntools: ", text.split("---")[1])


class LegacyArxivisualTests(unittest.TestCase):
    """The original pipeline must keep working next to Studyvisual."""

    def test_skill_and_agents_still_present(self):
        self.assertTrue((ROOT / ".claude/skills/arxivisual/SKILL.md").exists())
        for a in ("arxiv-section-analyzer", "arxiv-viz-planner", "arxiv-manim-generator", "arxiv-visual-qa", "arxiv-translator"):
            self.assertTrue((ROOT / f".claude/agents/{a}.md").exists(), a)

    def test_pdf_sections_parses_fixture_pdf(self):
        sys.path.insert(0, str(AXV_SCRIPTS))
        try:
            import pdf_sections
        finally:
            sys.path.remove(str(AXV_SCRIPTS))
        data = (CourseFixture.inputs() / "Algorithms_textbook_chapter2.pdf").read_bytes()
        res = pdf_sections.parse_pdf_bytes(data)
        self.assertTrue(res["sections"])
        self.assertIn("Quicksort", json.dumps(res))

    def test_example_scene_passes_static_validator(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, str(AXV_SCRIPTS / "validate_scene.py"),
                            str(ROOT / ".claude/skills/arxivisual/references/example_scene.py"), "--lang", "en"],
                           capture_output=True, text=True, encoding="utf-8", env=env)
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
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, str(AXV_SCRIPTS / "build_reader.py"), str(tmp), "--lang", "en"],
                           capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        html = next(tmp.rglob("*.html")).read_text(encoding="utf-8")
        self.assertIn("A Test Paper", html)


if __name__ == "__main__":
    unittest.main()
