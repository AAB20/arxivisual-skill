"""Extraction, text normalisation and classification on the synthetic fixtures."""
import unittest

from helpers import CourseFixture
from svlib import textutil
from svlib.classify import classify
from svlib.extract import KNOWN_UNSUPPORTED, extract


class TextUtilTests(unittest.TestCase):
    def test_soft_hyphen_becomes_hyphen(self):
        self.assertEqual(textutil.clean_text("divide­and­conquer"), "divide-and-conquer")
        self.assertEqual(textutil.clean_text("conti­\nnues"), "continues")

    def test_ligatures(self):
        self.assertEqual(textutil.clean_text("eﬃcient ﬁle"), "efficient file")

    def test_arabic_normalisation_matches_variants(self):
        # alef variants, ta marbuta and diacritics must not break quote matching
        self.assertEqual(textutil.norm_match("الخوارزمِيّة"), textutil.norm_match("الخوارزميه"))
        self.assertEqual(textutil.norm_match("أحمد"), textutil.norm_match("احمد"))

    def test_turkish_lowercase(self):
        # İ -> i is applied; I -> ı is deliberately not (mixed English/Turkish text).
        self.assertEqual(textutil.lower_tr("İstanbul ŞEHİR"), "istanbul şehir")
        self.assertEqual(textutil.lower_tr("IT"), "it")

    def test_detect_language(self):
        self.assertEqual(textutil.detect_language("The quick brown fox jumps over the lazy dog and the cat."), "en")
        self.assertEqual(textutil.detect_language("الخوارزمية هي مجموعة من الخطوات المحددة"), "ar")
        self.assertEqual(textutil.detect_language("Yığın, son giren ilk çıkar ilkesiyle çalışan doğrusal bir veri yapısıdır."), "tr")

    def test_load_json_reports_position(self):
        import tempfile
        from pathlib import Path
        p = Path(tempfile.mkdtemp()) / "x.json"
        p.write_text('{"a": ', encoding="utf-8")
        with self.assertRaises(textutil.JsonLoadError) as cm:
            textutil.load_json(p)
        self.assertIn("line 1", str(cm.exception))

    def test_load_json_repairs_single_backslash_latex_when_lenient(self):
        import tempfile
        from pathlib import Path
        p = Path(tempfile.mkdtemp()) / "x.json"
        p.write_text('{"latex": "\\frac{a}{b} + \\alpha"}', encoding="utf-8")
        self.assertEqual(textutil.load_json(p, strict=False)["latex"], "\\frac{a}{b} + \\alpha")


class ExtractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = CourseFixture.inputs()

    def ex(self, name):
        return extract(self.inputs / name)

    def test_lecture_pdf_pages_and_formula(self):
        d = self.ex("CS201_Lecture3_slides.pdf")
        self.assertEqual(len(d["units"]), 4)
        self.assertEqual([u["label"] for u in d["units"]], ["p. 1", "p. 2", "p. 3", "p. 4"])
        self.assertIn("T(n) = 2T(n/2) + n", d["units"][1]["text"])
        self.assertIn("divide-and-conquer", d["units"][1]["text"])
        self.assertEqual(d["units"][2]["status"], "empty")          # blank slide is reported, not hidden
        self.assertEqual(d["extraction"]["status"], "partial")

    def test_arabic_pdf_text_is_logical_order(self):
        d = self.ex("محاضرة_1_الخوارزميات.pdf")
        self.assertEqual(d["units"][1]["lang"], "ar")
        self.assertIn("الخوارزمية هي مجموعة من الخطوات المحددة", d["units"][1]["text"])

    def test_turkish_pdf_keeps_dotless_i(self):
        d = self.ex("ders2_veri_yapilari.pdf")
        self.assertEqual(d["units"][1]["lang"], "tr")
        self.assertIn("Yığın", d["units"][1]["text"])

    def test_docx_blocks(self):
        d = self.ex("CS201_handout_sorting.docx")
        self.assertEqual(d["format"], "docx")
        self.assertTrue(all(u["label"].startswith("¶") for u in d["units"]))
        self.assertIn("Quicksort is defined as an O(n log n) algorithm", d["units"][0]["text"])
        self.assertTrue(any("no fixed pages" in w for w in d["extraction"]["warnings"]))

    def test_pptx_slides_in_presentation_order(self):
        d = self.ex("Lecture4_hashing.pptx")
        self.assertEqual([u["label"] for u in d["units"]], ["slide 1", "slide 2"])
        self.assertTrue(d["units"][0]["text"].startswith("Lecture 4: Hashing"))
        self.assertIn("Load factor = n / m", d["units"][1]["text"])

    def test_scanned_pdf_needs_ocr(self):
        d = self.ex("scanned_notes.pdf")
        self.assertEqual(d["units"][0]["status"], "ocr_needed")
        self.assertEqual(d["extraction"]["status"], "failed")

    def test_damaged_pdf_is_partial_not_crash(self):
        d = self.ex("broken.pdf")
        self.assertIn(d["extraction"]["status"], ("partial", "failed"))
        self.assertTrue(d["extraction"]["warnings"])

    def test_unsupported_formats_listed(self):
        self.assertIn(".rar", KNOWN_UNSUPPORTED)
        self.assertNotIn(".doc", KNOWN_UNSUPPORTED)  # read through LibreOffice since 1.0


class ClassifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = CourseFixture.inputs()

    def kind(self, name):
        return classify(name, extract(self.inputs / name))

    def test_types(self):
        expected = {
            "CS201_Lecture3_slides.pdf": "LECTURE",
            "Lecture4_hashing.pptx": "LECTURE",
            "Algorithms_textbook_chapter2.pdf": "TEXTBOOK",
            "CS201_midterm_2024.pdf": "PAST_EXAM",
            "CS201_handout_sorting.docx": "PROFESSOR_NOTES",
            "ders2_veri_yapilari.pdf": "LECTURE",
            "محاضرة_1_الخوارزميات.pdf": "LECTURE",
        }
        for name, typ in expected.items():
            with self.subTest(name=name):
                r = self.kind(name)
                self.assertEqual(r["type"], typ, r["reasons"])
                self.assertTrue(r["reasons"])

    def test_confidence_bounded_and_low_for_weak_evidence(self):
        r = self.kind("scanned_notes.pdf")          # no text: only the filename speaks
        self.assertLess(r["confidence"], 0.8)
        for name in ("CS201_midterm_2024.pdf", "Algorithms_textbook_chapter2.pdf"):
            self.assertLessEqual(self.kind(name)["confidence"], 0.95)


if __name__ == "__main__":
    unittest.main()


class QuoteMatchTests(unittest.TestCase):
    PAGE = ("Merge sort is a divide-and-conquer algorithm that splits the array into two halves.\n"
            "For the exam, remember which algorithms are stable: merge sort is stable, quicksort is not.")

    def m(self, quote, text=None):
        from svlib.evidence import find_quote
        return find_quote(text or self.PAGE, quote)[0]

    def test_exact_and_normalised(self):
        self.assertEqual(self.m("merge sort is stable, quicksort is not"), "exact")
        self.assertEqual(self.m("MERGE SORT is stable - quicksort is not"), "normalized")
        self.assertEqual(self.m("الخوارزمية هي مجموعة", "الخوارزمِيّة هي مجموعة من الخطوات"), "normalized")

    def test_fuzzy_tolerates_one_changed_word(self):
        self.assertEqual(self.m("Merge sort is a divide-and-conquer algorithm that splits the list into two halves"), "fuzzy")

    def test_reordered_words_that_flip_meaning_fail(self):
        self.assertEqual(self.m("remember which algorithms are stable: quicksort is stable, merge sort is not"), "none")

    def test_invented_sentence_fails(self):
        self.assertEqual(self.m("Merge sort was invented by Alan Turing in 1950."), "none")
