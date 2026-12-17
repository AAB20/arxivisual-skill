"""Ingest -> analyze -> validate -> build on the synthetic course, plus negative validation cases."""
import csv
import json
import re
import unittest

from helpers import CourseFixture, load, run_sv, save, source_ids


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.course = CourseFixture.fresh(with_artifacts=False)

    def manifest(self):
        return load(self.course, "manifest.json")

    def test_manifest_and_index(self):
        man = self.manifest()
        self.assertEqual(man["kind"], "studyvisual-course")
        self.assertEqual(man["course_id"], "cs201")
        idx = load(self.course, "sources/source-index.json")
        names = {s["filename"] for s in idx["sources"]}
        self.assertEqual(len(names), 9)
        self.assertNotIn("old_notes.rar", names)
        for s in idx["sources"]:
            self.assertRegex(s["source_id"], r"^src-[0-9a-f]{8}$")
            self.assertTrue((self.course / "sources" / "extracted" / f"{s['source_id']}.json").exists())

    def test_limitations_are_reported(self):
        text = json.dumps(self.manifest()["limitations"], ensure_ascii=False)
        self.assertIn("scanned_notes.pdf", text)
        self.assertIn("OCR", text)

    def test_reingest_is_incremental_and_ids_stable(self):
        before = source_ids(self.course)
        _, rep = run_sv("ingest", self.course, CourseFixture.inputs())
        self.assertEqual(source_ids(self.course), before)
        self.assertEqual(len(load(self.course, "sources/source-index.json")["sources"]), 9)

    def test_user_override_wins_and_is_kept(self):
        run_sv("reclassify", self.course, "--as", "CS201_handout_sorting.docx=SUPPLEMENTARY_MATERIAL")
        idx = {s["filename"]: s for s in load(self.course, "sources/source-index.json")["sources"]}
        self.assertEqual(idx["CS201_handout_sorting.docx"]["type"], "SUPPLEMENTARY_MATERIAL")
        self.assertEqual(idx["CS201_handout_sorting.docx"]["type_source"], "user")
        # a later re-ingest must not undo the user's choice
        run_sv("ingest", self.course, CourseFixture.inputs())
        idx = {s["filename"]: s for s in load(self.course, "sources/source-index.json")["sources"]}
        self.assertEqual(idx["CS201_handout_sorting.docx"]["type"], "SUPPLEMENTARY_MATERIAL")

    def test_bad_type_is_rejected(self):
        code, out = run_sv("reclassify", self.course, "--as", "CS201_handout_sorting.docx=NOTES", check=False)
        self.assertNotEqual(code, 0)


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course = CourseFixture.fresh(with_artifacts=False)
        run_sv("analyze", cls.course)
        cls.res = load(cls.course, "analysis/source-comparison.json")
        cls.name = {v: k for k, v in source_ids(cls.course).items()}

    def test_conflicting_definitions_found_not_merged(self):
        conf = self.res["candidate_conflicts"]
        quick = [c for c in conf if "quicksort" in c["term"].lower()]
        self.assertTrue(quick, conf)
        files = {self.name[p["source_id"]] for p in quick[0]["positions"]}
        self.assertEqual(files, {"CS201_handout_sorting.docx", "Algorithms_textbook_chapter2.pdf"})
        self.assertEqual(quick[0]["status"], "candidate")      # a candidate for the agent, not a verdict

    def test_formulas_and_damage_flag(self):
        forms = self.res["formulas"]
        texts = [f["text"] for f in forms]
        self.assertTrue(any("T(n) = 2T(n/2) + n" in t for t in texts))
        self.assertTrue(any("Load factor = n / m" in t for t in texts))
        damaged = [f for f in forms if f["damaged"]]
        self.assertTrue(damaged)
        self.assertTrue(all("2T(n/2 +" in f["text"] for f in damaged))

    def test_code_is_not_a_formula(self):
        code = [c["code"] for c in self.res["code_snippets"] if "def merge_sort" in c["code"]]
        self.assertTrue(code)
        self.assertIn("\n    if len(a) <= 1:\n        return a", code[0])   # indentation survives extraction
        compile(code[0], "<snippet>", "exec")
        self.assertFalse(any("def merge_sort" in f["text"] for f in self.res["formulas"]))

    def test_duplicate_detected(self):
        files = [{self.name[d["a"]["source_id"]], self.name[d["b"]["source_id"]]} for d in self.res["duplicates"]]
        self.assertIn({"Algorithms_textbook_chapter2.pdf", "broken.pdf"}, files)

    def test_search_returns_page(self):
        _, hits = run_sv("search", self.course, "load factor buckets")
        self.assertEqual(hits[0]["filename"], "Lecture4_hashing.pptx")
        self.assertEqual(hits[0]["page"], 2)


class ValidateBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course = CourseFixture.fresh()
        cls.code, cls.val = run_sv("validate", cls.course, check=False)
        _, cls.build = run_sv("build", cls.course, "--export", "html,md,csv,anki,mindmap")

    def test_fixture_artifacts_are_valid(self):
        self.assertEqual(self.code, 0, json.dumps(self.val, indent=1)[:3000])
        for name, a in self.val["artifacts"].items():
            self.assertEqual(a["status"], "valid", (name, a["errors"]))
        c = self.val["citations"]
        self.assertGreater(c["checked"], 15)
        self.assertEqual(c["verified"], c["checked"])

    def test_outputs_exist(self):
        for rel in ("study.html", "assessments/practice-test.html", "mindmaps/mindmap.html", "mindmaps/mindmap.svg",
                    "mindmaps/mindmap.mmd", "summaries/quick-review.md", "summaries/exam-focused.md",
                    "assessments/answer-key.md", "formulas/formula-sheet.md", "flashcards/flashcards.csv",
                    "flashcards/flashcards-anki.txt", "analysis/evidence-map.json", "qa/validation-report.json"):
            with self.subTest(rel=rel):
                self.assertTrue((self.course / rel).exists())

    def study_data(self, name="study.html"):
        html = (self.course / name).read_text(encoding="utf-8")
        m = re.search(r'<script[^>]*id="sv-data"[^>]*>(.*?)</script>', html, re.S)
        return html, json.loads(m.group(1))

    def test_study_page_payload(self):
        html, data = self.study_data()
        self.assertIn('lang="en"', html)
        self.assertIn('dir="ltr"', html)
        self.assertEqual(len(data["questions"]), 10)
        self.assertEqual({q["type"] for q in data["questions"]},
                         {"mcq", "true_false", "fill_blank", "short_answer", "long_answer", "essay", "matching",
                          "calculation", "code_analysis", "practical"})
        self.assertEqual(len(data["cards"]), 6)
        self.assertTrue(data["conflicts"])
        self.assertIn("<svg", data["mindmapSvg"])
        self.assertEqual(data["mindmapFiles"]["svg"], "mindmaps/mindmap.svg")
        self.assertNotIn("</script", json.dumps(data))          # payload cannot break out of its tag

    def test_page_has_no_network_calls_except_optional_katex(self):
        html, _ = self.study_data()
        urls = set(re.findall(r'(?:src|href)="(https?://[^"]+)"', html))
        self.assertTrue(all("cdn.jsdelivr.net/npm/katex" in u for u in urls), urls)
        self.assertNotRegex(html, r"\bfetch\(|XMLHttpRequest|sendBeacon")

    def test_answer_key_separate_and_honest(self):
        key = (self.course / "assessments/answer-key.md").read_text(encoding="utf-8")
        self.assertIn("none of them predicts", key)
        self.assertIn("**Answer:** b)", key)

    def test_csv_and_anki(self):
        raw = (self.course / "flashcards/flashcards.csv").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))          # BOM so Excel opens UTF-8
        rows = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
        self.assertEqual(len(rows), 1 + 6)
        anki = (self.course / "flashcards/flashcards-anki.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(anki[0], "#separator:tab")
        body = [l for l in anki if not l.startswith("#")]
        self.assertEqual(len(body), 6)
        self.assertTrue(all(len(l.split("\t")) >= 3 for l in body))

    def test_manifest_lists_artifacts(self):
        built = load(self.course, "manifest.json")["artifacts"]
        self.assertIn("study.html", json.dumps(built))

    def test_arabic_build_is_rtl(self):
        _, rep = run_sv("build", self.course, "--lang", "ar", "--export", "html,md,mindmap")
        html, data = self.study_data("study.ar.html")
        self.assertIn('lang="ar"', html)
        self.assertIn('dir="rtl"', html)
        self.assertEqual(data["lang"], "ar")
        self.assertTrue(data["summaries"]["quick"])
        svg = (self.course / "mindmaps/mindmap.ar.svg").read_text(encoding="utf-8")
        self.assertIn('direction="rtl"', svg)
        md = (self.course / "summaries/quick-review.ar.md").read_text(encoding="utf-8")
        self.assertIn("ص 2", md)                                  # localized page label
        self.assertTrue(any("PNG skipped" in n for n in rep["notes"]))  # honest about Arabic PNG

    def test_language_without_artifacts_says_so(self):
        _, rep = run_sv("build", self.course, "--lang", "tr", "--export", "html")
        self.assertTrue(any("no study artifacts" in n for n in rep["notes"]), rep["notes"])


class NegativeValidationTests(unittest.TestCase):
    """Each broken artifact must be caught; broken items are excluded, the rest stays usable."""

    def setUp(self):
        self.course = CourseFixture.fresh()

    def edit(self, rel, fn):
        data = load(self.course, rel)
        fn(data)
        save(self.course, rel, data)

    def validate(self):
        code, rep = run_sv("validate", self.course, check=False)
        return code, rep

    def errors(self, rep, name):
        return rep["artifacts"][name]["errors"]

    def test_fabricated_citation(self):
        self.edit("assessments/question-bank.json",
                  lambda d: d["questions"][0]["citations"][0].update(quote="Merge sort was invented by Alan Turing in 1950."))
        code, rep = self.validate()
        self.assertNotEqual(code, 0)
        self.assertIn("QB1", rep["artifacts"]["question-bank"]["excluded"])
        self.assertEqual(rep["artifacts"]["question-bank"]["status"], "partial")

    def test_wrong_page_suggests_correct_one_but_does_not_fix(self):
        self.edit("flashcards/flashcards.json", lambda d: d["cards"][0]["citations"][0].update(page=2))
        _, rep = self.validate()
        msgs = " ".join(e["message"] for e in self.errors(rep, "flashcards"))
        self.assertIn("found on p. 4", msgs)
        self.assertEqual(load(self.course, "flashcards/flashcards.json")["cards"][0]["citations"][0]["page"], 2)

    def test_exam_prediction_language(self):
        self.edit("summaries/summaries.json",
                  lambda d: d["quick"][0].update(text=d["quick"][0]["text"] + " This will definitely be on the exam."))
        _, rep = self.validate()
        self.assertTrue(any(e["code"] == "exam_prediction" for e in self.errors(rep, "summaries")))

    def test_mcq_answer_not_in_options(self):
        self.edit("assessments/question-bank.json", lambda d: d["questions"][0].update(answer="z"))
        _, rep = self.validate()
        self.assertTrue(any(e["item_id"] == "QB1" and e["code"] == "answer" for e in self.errors(rep, "question-bank")))

    def test_exam_pattern_needs_past_exam(self):
        def f(d):
            q = d["questions"][3]                       # QB4 cites the textbook only
            q["origin"] = "exam_pattern"
        self.edit("assessments/question-bank.json", f)
        _, rep = self.validate()
        self.assertTrue(any(e["item_id"] == "QB4" and e["code"] == "origin" for e in self.errors(rep, "question-bank")))

    def test_source_provenance_without_citation(self):
        self.edit("summaries/summaries.json", lambda d: d["quick"][0].update(citations=[]))
        _, rep = self.validate()
        self.assertIn("Q1", rep["artifacts"]["summaries"]["excluded"])

    def test_duplicate_flashcard(self):
        self.edit("flashcards/flashcards.json", lambda d: d["cards"][1].update(front=d["cards"][0]["front"].upper()))
        _, rep = self.validate()
        self.assertIn("FC2", rep["artifacts"]["flashcards"]["excluded"])

    def test_damaged_formula_must_not_be_guessed(self):
        self.edit("formulas/formula-sheet.json", lambda d: d["formulas"][2].update(latex="T(n)=2T(n/2)"))
        _, rep = self.validate()
        self.assertIn("F3", rep["artifacts"]["formula-sheet"]["excluded"])

    def test_bad_latex_flagged(self):
        self.edit("formulas/formula-sheet.json", lambda d: d["formulas"][0].update(latex="\\frac{n}{2"))
        _, rep = self.validate()
        self.assertTrue(self.errors(rep, "formula-sheet") or rep["artifacts"]["formula-sheet"]["warnings"])

    def test_mindmap_cycle(self):
        self.edit("mindmaps/mindmap.json", lambda d: d["nodes"][1].update(parent="N1a"))
        _, rep = self.validate()
        self.assertTrue(any(e["code"] == "cycle" for e in self.errors(rep, "mindmap")))

    def test_unknown_source(self):
        self.edit("flashcards/flashcards.json", lambda d: d["cards"][0]["citations"][0].update(source_id="src-00000000"))
        _, rep = self.validate()
        self.assertIn("FC1", rep["artifacts"]["flashcards"]["excluded"])

    def test_invalid_json_makes_artifact_invalid(self):
        (self.course / "summaries/summaries.json").write_text('{"quick": [', encoding="utf-8")
        _, rep = self.validate()
        self.assertEqual(rep["artifacts"]["summaries"]["status"], "invalid")
        self.assertEqual(rep["artifacts"]["flashcards"]["status"], "valid")

    def test_schema_violation(self):
        self.edit("assessments/question-bank.json", lambda d: d["questions"][1].update(difficulty="impossible"))
        _, rep = self.validate()
        self.assertIn("QB2", rep["artifacts"]["question-bank"]["excluded"])

    def test_qa_exclusion_removes_item_from_page(self):
        def f(d):
            d["findings"].append({"artifact": "flashcards", "item_id": "FC3", "severity": "error",
                                  "problem": "answer key disagrees with source", "action": "exclude", "exclude": True})
        self.edit("qa/qa-report.json", f)
        _, rep = run_sv("build", self.course, "--export", "html")
        html = (self.course / "study.html").read_text(encoding="utf-8")
        data = json.loads(re.search(r'<script[^>]*id="sv-data"[^>]*>(.*?)</script>', html, re.S).group(1))
        self.assertNotIn("FC3", [c["id"] for c in data["cards"]])
        self.assertEqual(len(data["cards"]), 5)

    def test_excluded_items_never_reach_the_page(self):
        self.edit("assessments/question-bank.json", lambda d: d["questions"][0].update(answer="z"))
        run_sv("build", self.course, "--export", "html")
        html = (self.course / "study.html").read_text(encoding="utf-8")
        self.assertNotIn('"QB1"', html)


if __name__ == "__main__":
    unittest.main()
