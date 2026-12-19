"""Videos made straight from the study material (sv.py video --from ...): plans built from every artifact kind,
QA exclusions respected, rendering in English and Arabic, captions and titles in the study page."""
import json
import shutil
import sys
import unittest
from pathlib import Path

from helpers import CourseFixture, run_sv, save
from svlib.evidence import Course
from svlib.reader import _videos, load_artifacts
from svlib.validate import validate_course
from svlib.video import check_plan
from svlib.videogen import KINDS, plain, plans_for, screen, sentences

HAS_FFMPEG = bool(shutil.which("ffmpeg"))


def artifact_data(course: Path, lang: str = "en") -> dict:
    v = validate_course(course, lang, write=False)
    return load_artifacts(Course(course), lang, v)[0]


class TextHelpers(unittest.TestCase):
    def test_plain_and_screen(self):
        self.assertEqual(plain("**Merge** sort is $O(n \\log n)$ with `merge()`"), "Merge sort is O(n log n) with merge()")
        items = screen("The recurrence is $$T(n) = 2T(n/2) + n$$ which solves to $O(n \\log n)$.")
        self.assertEqual([i["kind"] for i in items], ["text", "math", "text"])
        self.assertEqual(items[1]["content"], "T(n) = 2T(n/2) + n")

    def test_sentences_do_not_double_punctuation(self):
        self.assertEqual(sentences(["What is it?", "a) O(n)", "", "b) x."]), "What is it? a) O(n). b) x.")
        self.assertEqual(sentences(["ما الخوارزمية؟", "مجموعة"]), "ما الخوارزمية؟ مجموعة")


class Plans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course = CourseFixture.fresh()
        cls.data = artifact_data(cls.course)
        cls.c = Course(cls.course)

    def test_every_kind_makes_valid_cited_plans(self):
        for kind in KINDS:
            plans = plans_for(self.data, kind, "en")
            self.assertTrue(plans, kind)
            for p in plans:
                errors, _ = check_plan(p, self.c, None)
                self.assertEqual(errors, [], f"{kind} {p['name']}")
                self.assertLessEqual(len(p["beats"]), 10)
                self.assertTrue(all(b["narration"] for b in p["beats"]))
        names = {p["name"] for k in KINDS for p in plans_for(self.data, k, "en")}
        for n in ("summaries-quick", "summaries-definitions", "explanations-X1", "formulas", "formulas-code",
                  "flashcards", "questions-1", "mindmap-overview"):
            self.assertIn(n, names)

    def test_quiz_shows_question_then_answer(self):
        q = plans_for(self.data, "questions", "en")[0]
        first_q = self.data["question-bank"]["questions"][0]
        self.assertIn("running time of merge sort", q["beats"][1]["narration"])
        self.assertTrue(q["beats"][2]["on_screen"][0]["content"].startswith("Answer: b)"))
        self.assertEqual(q["item_ids"][0], first_q["id"])

    def test_beats_carry_diagram_layouts(self):
        from svlib.video import LAYOUTS
        seen = set()
        for kind in KINDS:
            for p in plans_for(self.data, kind, "en"):
                for b in p["beats"]:
                    self.assertIn(b.get("layout"), LAYOUTS, f"{kind} {p['name']}")
                    self.assertIsInstance(b["data"], dict)
                    seen.add(b["layout"])
        self.assertTrue({"title", "quiz", "answer", "card", "tree", "formula", "code"} <= seen, seen)
        q = plans_for(self.data, "questions", "en")[0]
        ans = q["beats"][2]
        self.assertEqual(ans["layout"], "answer")
        self.assertEqual(ans["data"]["correct"], [self.data["question-bank"]["questions"][0]["answer"]])

    def test_comparison_narration_pairs_columns_with_their_cells(self):
        from svlib.videogen import value_columns
        c = {"columns": ["", "Merge sort", "Quicksort"], "rows": [{"label": "Worst case", "cells": ["a", "b"]}]}
        self.assertEqual(value_columns(c), ["Merge sort", "Quicksort"])
        self.assertEqual(value_columns({"columns": ["A", "B"], "rows": [{"label": "x", "cells": ["1", "2"]}]}), ["A", "B"])
        p = [p for p in plans_for(self.data, "summaries", "en") if p["name"] == "summaries-comparisons"]
        if p:
            self.assertNotIn(": —", p[0]["beats"][1]["narration"])

    def test_unknown_layout_warns_and_missing_data_fails(self):
        p = plans_for(self.data, "flashcards", "en")[0]
        p["beats"][1]["layout"] = "hologram"
        errors, warns = check_plan(p, self.c, None)
        self.assertEqual(errors, [])
        self.assertTrue(any("hologram" in w for w in warns))
        p["beats"][1]["layout"] = "card"
        p["beats"][1]["data"] = "front"
        errors, _ = check_plan(p, self.c, None)
        self.assertTrue(any("data object" in e for e in errors))

    def test_formula_and_code_items(self):
        f = plans_for(self.data, "formulas", "en")
        kinds = {it["kind"] for p in f for b in p["beats"] for it in b["on_screen"]}
        self.assertTrue({"math", "code", "text"} <= kinds)

    def test_qa_excluded_items_are_left_out(self):
        course = CourseFixture.fresh()
        save(course, "qa/qa-report.json", {"schema_version": "1.0", "findings": [
            {"artifact": "flashcards", "item_id": "FC1", "severity": "error", "problem": "wrong", "exclude": True}]})
        plans = plans_for(artifact_data(course), "flashcards", "en")
        ids = [i for p in plans for i in p["item_ids"]]
        self.assertNotIn("FC1", ids)
        self.assertTrue(ids)

    def test_arabic_plans_use_arabic_labels(self):
        ar = artifact_data(self.course, "ar")
        p = plans_for(ar, "flashcards", "ar")[0]
        self.assertRegex(p["title"], r"[؀-ۿ]")
        self.assertTrue(p["beats"][1]["on_screen"][-1]["content"].startswith("← "))


class Cli(unittest.TestCase):
    def test_bad_kind_and_engine_mix_are_refused(self):
        course = CourseFixture.fresh()
        rc, res = run_sv("video", course, "--from", "posters", check=False)
        self.assertEqual(rc, 1)
        self.assertIn("unknown --from", res["error"])
        rc, res = run_sv("video", course, "--from", "all", "--engine", "manim", "--python", sys.executable, check=False)
        if "error" in res:                     # no Manim in this Python: refused with how to install it
            self.assertEqual(rc, 1)
            self.assertIn("manim", res["error"])


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg not installed")
class Render(unittest.TestCase):
    def test_render_keep_and_study_page(self):
        course = CourseFixture.fresh()
        rc, res = run_sv("video", course, "--engine", "slides", "--from", "flashcards,questions", "--limit", "1")
        made = {v["name"]: v for v in res["videos"]}
        self.assertEqual(set(made), {"flashcards", "questions-1"})
        for name, v in made.items():
            self.assertEqual(v["status"], "made")
            self.assertTrue((course / "en" / "videos" / f"{name}.mp4").stat().st_size > 10_000)
            vtt = (course / "en" / "videos" / f"{name}.vtt").read_text(encoding="utf-8")
            self.assertTrue(vtt.startswith("WEBVTT"))
            self.assertTrue((course / "en" / "plans" / "auto" / f"{name}.json").exists())
        plan = json.loads((course / "en" / "plans" / "auto" / "flashcards.json").read_text(encoding="utf-8"))
        self.assertTrue(plan["citations"])
        rc, res = run_sv("video", course, "--engine", "slides", "--from", "flashcards")
        self.assertEqual(res["videos"][0]["status"], "kept")
        run_sv("build", course)
        self.assertIn("en/videos/flashcards.mp4", (course / "study.html").read_text(encoding="utf-8"))
        vids = _videos(Course(course), "en")
        fc = next(v for v in vids if v["src"].endswith("flashcards.mp4"))
        self.assertEqual(fc["title"], "Flashcards")
        self.assertEqual(fc["from"], "flashcards")
        self.assertIn("WEBVTT", fc["captions"])

    def test_arabic_render(self):
        course = CourseFixture.fresh()
        rc, res = run_sv("video", course, "--engine", "slides", "--lang", "ar", "--from", "flashcards")
        self.assertEqual(res["made"], 1)
        self.assertTrue((course / "ar" / "videos" / "flashcards.mp4").exists())


if __name__ == "__main__":
    unittest.main()
