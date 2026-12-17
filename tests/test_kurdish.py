"""Kurdish support: Sorani (ckb, Arabic script, right-to-left) and Kurmanji (kmr, Latin script).
Language detection, quote matching across Arabic/Kurdish letter variants, the study page in both dialects,
citation labels, the exam-prediction guard and the interface translations."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from helpers import SV_SCRIPTS, run_sv
from svlib import LANGS, RTL_LANGS
from svlib.exports import loc_label
from svlib.extract import extract
from svlib.formats import find_soffice
from svlib.textutil import detect_language, norm_match
from svlib.validate import PREDICTION_RE

import make_fixtures

SORANI_PAGES = [
    "<h1>وانەی ٣: ئەلگۆریتمەکانی ڕیزکردن</h1><p>زانستی کۆمپیوتەر · هەفتەی سێیەم</p>",
    "<h2>ڕیزکردنی تێکەڵکردن</h2><p>ڕیزکردنی تێکەڵکردن ئەلگۆریتمێکی دابەشکردن و زاڵبوونە کە لیستەکە دەکاتە دوو نیوە، "
    "هەر نیوەیەک بە شێوەی گەڕاوە ڕیز دەکات و پاشان ئەنجامەکان تێکەڵ دەکات.</p>"
    "<p>کاتی جێبەجێکردنی لە هەموو حاڵەتەکاندا O(n log n)ە.</p>",
]
KURMANJI_PAGES = [
    "<h1>Wane 3: Algorîtmayên rêzkirinê</h1><p>Zanista komputerê · Hefteya sêyem</p>",
    "<h2>Rêzkirina tevlihevkirinê</h2><p>Rêzkirina tevlihevkirinê algorîtmayeke parvekirin û serketinê ye ku lîsteyê "
    "dike du nîv, her nîvî bi awayekî vegerî rêz dike û paşê encaman tevlihev dike.</p>"
    "<p>Dema xebatê di hemû rewşan de O(n log n) e.</p>",
]


def sorani_docx(path: Path) -> Path:
    """A Sorani handout as Word writes it: title paragraph, then one paragraph per block."""
    import docx
    d = docx.Document()
    d.add_heading("وانەی ٣: ئەلگۆریتمەکانی ڕیزکردن", 1)
    d.add_paragraph("ڕیزکردنی تێکەڵکردن ئەلگۆریتمێکی دابەشکردن و زاڵبوونە کە لیستەکە دەکاتە دوو نیوە، هەر نیوەیەک "
                    "بە شێوەی گەڕاوە ڕیز دەکات و پاشان ئەنجامەکان تێکەڵ دەکات.")
    d.add_paragraph("کاتی جێبەجێکردنی لە هەموو حاڵەتەکاندا O(n log n)ە.")
    d.save(str(path))
    return path


class DetectionTests(unittest.TestCase):
    def test_five_languages(self):
        cases = {
            "ckb": "ڕیزکردن ڕێگایەکە بۆ ڕێکخستنی توخمەکانی لیستێک بە پێی کلیلەکانیان.",
            "ar": "ترتيب العناصر حسب مفاتيحها هو أساس كثير من الخوارزميات.",
            "kmr": "Rêzkirin rêbazek e ku hêmanên lîsteyê li gorî mifteyên wan rêz dike.",
            "tr": "Sıralama, bir listenin öğelerini anahtarlarına göre düzenleme işlemidir.",
            "en": "Sorting arranges the elements of a list by their keys.",
        }
        for want, text in cases.items():
            self.assertEqual(detect_language(text), want, text)

    def test_letter_variants_match(self):
        # Kurdish keyboards type ک/ی, Arabic ones ك/ي; PDFs may write ە as ه. All are the same letter for matching.
        self.assertEqual(norm_match("کتێبی ڕیزکردن"), norm_match("كتێبي ڕيزكردن"))
        self.assertEqual(norm_match("وانەی سێیەم"), norm_match("وانهی سێیهم"))


class LabelAndTextTests(unittest.TestCase):
    def test_interface_translations_complete(self):
        i18n = SV_SCRIPTS / "i18n"
        en = json.loads((i18n / "en.json").read_text(encoding="utf-8"))
        self.assertEqual(set(LANGS), {"en", "ar", "tr", "ckb", "kmr"})
        for lang in LANGS:
            d = json.loads((i18n / f"{lang}.json").read_text(encoding="utf-8"))
            self.assertEqual(set(d), set(en), lang)
            for k, v in en.items():
                self.assertEqual(set(re.findall(r"\{\w+\}", v)), set(re.findall(r"\{\w+\}", d[k])), (lang, k))

    def test_citation_labels(self):
        self.assertEqual(loc_label("ckb", "p. 4", 4), "لاپەڕە 4")
        self.assertEqual(loc_label("ckb", "sheet:Grades:1-60", 1), "Grades، ڕیزەکانی 1–60")
        self.assertEqual(loc_label("kmr", "slide 2", 2), "slayt 2")
        self.assertEqual(loc_label("kmr", "lines 10-20", 1), "rêz 10–20")

    def test_exam_prediction_guard(self):
        for claim in ("ئەم بابەتە لە تاقیکردنەوەدا بێگومان دێت", "مامۆستا دەپرسێت",
                      "ev mijar di azmûnê de bê guman tê", "mamoste wê bipirse"):
            self.assertTrue(PREDICTION_RE.search(claim), claim)
        for fine in ("ئەم پرسیارە لە تاقیکردنەوەی ساڵی ڕابردوودا هاتبوو", "ev pirs di azmûna sala çûyî de hebû"):
            self.assertFalse(PREDICTION_RE.search(fine), fine)

    def test_rtl_languages(self):
        self.assertEqual(set(RTL_LANGS), {"ar", "ckb"})


class KurdishCourseTests(unittest.TestCase):
    """Ingest a Sorani PDF and a Kurmanji PDF, cite both, validate, build the page in each dialect."""

    @classmethod
    def setUpClass(cls):
        tmp = Path(tempfile.mkdtemp(prefix="sv-kurdish-"))
        inp = tmp / "in"
        inp.mkdir()
        sorani_docx(inp / "وانەی_٣_ڕیزکردن.docx")
        make_fixtures._pdf(inp / "wane3_rezkirin.pdf", KURMANJI_PAGES)
        cls.course = tmp / "course"
        _, cls.rep = run_sv("ingest", cls.course, inp, "--course-id", "kurd", "--lang", "ckb")
        idx = json.loads((cls.course / "sources" / "source-index.json").read_text(encoding="utf-8"))
        cls.by_name = {s["filename"]: s for s in idx["sources"]}
        cls.ckb = cls.by_name["وانەی_٣_ڕیزکردن.docx"]
        cls.kmr = cls.by_name["wane3_rezkirin.pdf"]

    def test_languages_detected_and_classified(self):
        self.assertEqual(self.ckb["lang"], "ckb")
        self.assertEqual(self.kmr["lang"], "kmr")
        self.assertEqual(self.ckb["type"], "LECTURE")   # "وانە" = lecture (the file name wins over "handout")
        self.assertEqual(self.kmr["type"], "LECTURE")   # "wane" = lecture
        _, out = run_sv("show", self.course, self.ckb["source_id"], 1)
        out = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        self.assertIn("ڕیزکردنی تێکەڵکردن", out)

    def test_cite_validate_and_build_both_dialects(self):
        s1, s2 = self.ckb["source_id"], self.kmr["source_id"]
        cards = {"schema_version": "1.0", "lang": "ckb", "cards": [
            {"id": "K1", "format": "qa", "front": "ڕیزکردنی تێکەڵکردن چ جۆرە ئەلگۆریتمێکە؟",
             "back": "دابەشکردن و زاڵبوون.", "provenance": "source",
             # typed with Arabic ي/ك instead of Kurdish ی/ک: must still match the page
             "citations": [{"source_id": s1, "page": 1, "quote": "ئەلگۆریتمێكي دابەشكردن و زاڵبوونە"}]},
            {"id": "K2", "format": "qa", "front": "Dema xebatê çi ye?", "back": "O(n log n)", "provenance": "source",
             "citations": [{"source_id": s2, "page": 2, "quote": "Dema xebatê di hemû rewşan de O(n log n) e"}]},
            {"id": "K3", "format": "qa", "front": "داهێنراو", "back": "x", "provenance": "source",
             "citations": [{"source_id": s1, "page": 1, "quote": "ڕیزکردنی بڵقی خێراترین ئەلگۆریتمە"}]}]}
        (self.course / "flashcards").mkdir(exist_ok=True)
        (self.course / "flashcards" / "flashcards.json").write_text(json.dumps(cards, ensure_ascii=False),
                                                                     encoding="utf-8")
        _, rep = run_sv("validate", self.course, check=False)
        fc = rep["artifacts"]["flashcards"]
        self.assertEqual(fc["excluded"], ["K3"], fc)

        run_sv("build", self.course, "--export", "html")
        page = (self.course / "study.html").read_text(encoding="utf-8")
        self.assertIn('<html lang="ckb" dir="rtl"', page)
        self.assertIn("کارتی فێربوون", page)          # Sorani tab name
        data = json.loads(re.search(r'<script[^>]*id="sv-data"[^>]*>(.*?)</script>', page, re.S).group(1))
        self.assertEqual(data["lang"], "ckb")

        run_sv("build", self.course, "--lang", "kmr", "--export", "html")
        page_k = (self.course / "study.kmr.html").read_text(encoding="utf-8")
        self.assertIn('<html lang="kmr" dir="ltr"', page_k)
        self.assertIn("Kartên fêrbûnê", page_k)
        self.assertIn("Kurdî (Kurmancî)", (self.course / "study.html").read_text(encoding="utf-8")
                      + page_k)

    def test_markdown_and_pdf_export_in_sorani(self):
        summ = {"schema_version": "1.0", "lang": "ckb", "quick": [
            {"id": "Q1", "topic_id": "T1", "heading": "ڕیزکردنی تێکەڵکردن", "provenance": "source",
             "text": "لیستەکە دەکاتە دوو نیوە، هەر نیوەیەک ڕیز دەکات و پاشان تێکەڵیان دەکات.",
             "citations": [{"source_id": self.ckb["source_id"], "page": 1, "quote": "لیستەکە دەکاتە دوو نیوە"}]}]}
        (self.course / "summaries").mkdir(exist_ok=True)
        (self.course / "summaries" / "summaries.json").write_text(json.dumps(summ, ensure_ascii=False), encoding="utf-8")
        _, md = run_sv("export", self.course, "--format", "md", "--lang", "ckb")
        self.assertTrue(md["written"], md)
        _, out = run_sv("export", self.course, "--format", "pdf", "--lang", "ckb", check=False)
        text = json.dumps(out, ensure_ascii=False)
        made = [p for p in self.course.rglob("*.pdf") if "sources" not in p.parts]
        if not made:   # no Arabic-script font on this machine: the reason must be reported
            self.assertIn("font", text)
        else:
            import pymupdf
            with pymupdf.open(made[0]) as d:
                self.assertTrue(any(ch in "".join(p.get_text() for p in d) for ch in "ڕێۆە"))


class SoraniPdfTests(unittest.TestCase):
    @unittest.skipUnless(find_soffice(), "LibreOffice not installed")
    def test_pdf_from_word_or_libreoffice_reads_exactly(self):
        tmp = Path(tempfile.mkdtemp(prefix="sv-ckb-pdf-"))
        from svlib.formats import lo_convert
        pdf = lo_convert(sorani_docx(tmp / "s.docx"), "pdf", tmp / "work")
        d = extract(pdf)
        text = " ".join(u["text"] for u in d["units"])
        self.assertIn("ڕیزکردنی تێکەڵکردن ئەلگۆریتمێکی دابەشکردن و زاڵبوونە", text)
        self.assertEqual(d["units"][0]["lang"], "ckb")
        self.assertFalse(any("could not be decoded" in w for u in d["units"] for w in u["warnings"]))

    def test_pdf_with_broken_letter_mapping_is_flagged(self):
        # PyMuPDF's HTML writer stores the joined forms of ێ/ڵ without a proper Unicode map, like some PDF makers.
        tmp = Path(tempfile.mkdtemp(prefix="sv-ckb-bad-"))
        pdf = make_fixtures._pdf(tmp / "bad.pdf", SORANI_PAGES, rtl=True)
        d = extract(pdf)
        self.assertEqual(d["units"][1]["lang"], "ckb")
        self.assertTrue(any("could not be decoded" in w for w in d["units"][1]["warnings"]), d["units"][1])


if __name__ == "__main__":
    unittest.main()
