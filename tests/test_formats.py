"""Every additional input format: native readers, LibreOffice conversion, video subtitles, archives, sniffing,
and an end-to-end ingest -> validate -> build with citations to sheets, line ranges and time ranges."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_sv
from svlib.exports import loc_label
from svlib.extract import ExtractionError, can_read, extract
from svlib.formats import find_soffice, transcriber_available, unpack_archive
from svlib.schemas import SCHEMAS
from svlib.validate import check_schema

import make_format_fixtures

TMP = None
FX: dict = {}
CACHE: dict = {}
HAS_LO = bool(find_soffice())
HAS_FFMPEG = bool(shutil.which("ffmpeg"))


def setUpModule():
    global TMP
    TMP = Path(tempfile.mkdtemp(prefix="sv-formats-"))
    FX.update(make_format_fixtures.build_all(TMP / "in"))


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def ex(key: str) -> dict:
    if key not in CACHE:
        CACHE[key] = extract(FX[key], work_dir=TMP / "work")
    return CACHE[key]


def texts(d: dict) -> str:
    return "\n".join(u["text"] for u in d["units"])


class SpreadsheetTests(unittest.TestCase):
    def test_xlsx_sheets_rows_and_header_repeat(self):
        d = ex("xlsx")
        labels = [u["label"] for u in d["units"]]
        self.assertEqual(labels, ["sheet:Grades:1-60", "sheet:Grades:61-71", "sheet:Topics:1-4"])
        self.assertTrue(d["units"][1]["text"].startswith("[Student | Score]"))
        self.assertIn("Ayşe | 51", d["units"][0]["text"])
        self.assertIn("أحمد", d["units"][0]["text"])
        self.assertEqual(d["metadata"]["sheets"], ["Grades", "Topics"])
        self.assertEqual([o["title"] for o in d["outline"]], ["Grades", "Topics"])
        self.assertTrue(all(u["kind"] == "sheet" for u in d["units"]))

    def test_ods_repeated_rows_are_capped(self):
        d = ex("ods")
        self.assertEqual([u["label"] for u in d["units"]], ["sheet:Complexity:1-3"])
        self.assertIn("Quicksort | O(n log n)", d["units"][0]["text"])

    def test_csv_semicolon_turkish(self):
        d = ex("csv")
        self.assertIn("Hızlı sıralama | O(n log n)", texts(d))
        self.assertEqual(d["units"][0]["label"], "sheet:karmasiklik:1-3")


class WebMailTests(unittest.TestCase):
    def test_html_skips_scripts_keeps_code_and_headings(self):
        d = ex("html")
        t = texts(d)
        self.assertEqual(d["title"], "Week 3: Sorting")
        self.assertNotIn("do not index", t)
        self.assertNotIn("Home | Courses", t)
        self.assertIn("    a[i], a[j] = a[j], a[i]", t)
        self.assertIn("Fish & chips <3", t)
        self.assertIn("Sorting", [o["title"] for o in d["outline"]])

    def test_eml_body_and_attachment_note(self):
        d = ex("eml")
        self.assertEqual(d["title"], "Midterm topics announcement")
        self.assertIn("The midterm covers hashing and sorting.", texts(d))
        self.assertTrue(any("syllabus.pdf" in w for w in d["extraction"]["warnings"]))

    def test_mht_saved_page(self):
        self.assertIn("A hash table maps keys to buckets", texts(ex("mht")))


class CodeNotebookTests(unittest.TestCase):
    def test_code_line_blocks_cover_the_file(self):
        d = ex("code")
        lines = FX["code"].read_text(encoding="utf-8").rstrip("\n").split("\n")
        ranges = [tuple(map(int, re.match(r"lines (\d+)-(\d+)", u["label"]).groups())) for u in d["units"]]
        self.assertGreater(len(ranges), 1)
        self.assertEqual(ranges[0][0], 1)
        self.assertEqual(ranges[-1][1], len(lines))
        for (a, b), (c, _d) in zip(ranges, ranges[1:]):
            self.assertEqual(c, b + 1)
        self.assertIn("    pivot = a[len(a) // 2]", texts(d))
        self.assertEqual(d["metadata"]["language"], "Python")
        # Blocks end at a blank or top-level line, so no block starts inside an indented body.
        for u in d["units"][1:]:
            self.assertFalse(u["text"][:1].isspace())

    def test_notebook_cells_and_outputs(self):
        d = ex("notebook")
        self.assertEqual([u["label"] for u in d["units"]], ["cell 1", "cell 2", "cell 3"])
        self.assertIn("Output:\n2", d["units"][1]["text"])
        self.assertEqual(d["title"], "Lab 3: Hashing")

    def test_latex_sections_become_headings(self):
        d = ex("tex")
        self.assertEqual(d["title"], "Sorting")
        self.assertEqual([o["title"] for o in d["outline"]], ["Quicksort", "Pivot"])


class TranscriptTests(unittest.TestCase):
    def test_srt_segments_dedup_and_tags(self):
        d = ex("srt")
        t = texts(d)
        self.assertEqual(t.count("Today: quicksort."), 1)
        self.assertIn("The pivot matters.", t)
        self.assertNotIn("<i>", t)
        self.assertRegex(d["units"][0]["label"], r"^time:00:00:00-\d\d:\d\d:\d\d$")
        self.assertTrue(all(u["kind"] == "segment" for u in d["units"]))

    def test_vtt_arabic_and_cue_settings(self):
        d = ex("vtt")
        self.assertIn("التجزئة تربط المفاتيح بالخانات.", texts(d))
        self.assertIn("Load factor is n/m.", texts(d))
        self.assertEqual(d["units"][0]["label"], "time:00:00:00-00:00:09")

    @unittest.skipIf(transcriber_available(), "a transcriber is installed here")
    def test_audio_without_transcriber_explains_options(self):
        with self.assertRaises(ExtractionError) as cm:
            extract(FX["wav"])
        self.assertIn(".srt", str(cm.exception))
        self.assertIn("faster-whisper", str(cm.exception))

    @unittest.skipUnless(HAS_FFMPEG and FX.get("video") is not False, "needs FFmpeg")
    def test_video_embedded_subtitle_track(self):
        if not FX.get("video"):
            self.skipTest("FFmpeg could not build the test video")
        d = ex("video")
        self.assertEqual(d["format"], "video")
        self.assertIn("Quicksort picks a pivot", texts(d))
        self.assertTrue(d["units"][0]["label"].startswith("time:00:00:00-"))


class PagedTests(unittest.TestCase):
    def test_epub_fb2_svg_through_pymupdf(self):
        for key, needle in (("epub", "Quicksort picks a pivot"), ("fb2", "A hash table maps keys"),
                            ("svg", "Pivot partition diagram")):
            with self.subTest(key):
                d = ex(key)
                self.assertIn(needle, texts(d))
                self.assertEqual(d["units"][0]["label"], "p. 1")
        self.assertTrue(any("e-book" in w for w in ex("epub")["extraction"]["warnings"]))


class NativeOfficeTests(unittest.TestCase):
    """Readers used when LibreOffice is not installed."""

    def test_rtf_native(self):
        from svlib.formats import extract_rtf_native
        d = extract_rtf_native(FX["rtf"])
        t = texts(d)
        self.assertIn("Birleştirmeli sıralama (merge sort) kararlıdır.", t)
        self.assertIn("Quicksort picks a pivot", t)
        self.assertNotIn("Times New Roman", t)
        self.assertNotIn("hidden", t)

    def test_odt_and_odp_native(self):
        from svlib.formats import extract_odf_native
        odt = extract_odf_native(FX["odt"])
        self.assertIn("Load factor is n/m.", texts(odt))
        self.assertEqual(odt["outline"][0]["title"], "Hashing")
        odp = extract_odf_native(FX["odp"])
        self.assertEqual([u["label"] for u in odp["units"]], ["slide 1", "slide 2"])
        self.assertNotIn("SPEAKER NOTE", texts(odp))


@unittest.skipUnless(HAS_LO, "LibreOffice is not installed")
class LibreOfficeTests(unittest.TestCase):
    def test_legacy_word_doc(self):
        d = ex("doc")
        self.assertEqual(d["format"], "doc")
        self.assertIn("Quicksort", texts(d))
        self.assertEqual(d["units"][0]["label"], "p. 1")
        self.assertTrue(Path(d["converted_pdf"]).exists())

    def test_legacy_powerpoint_title_slide_is_not_empty(self):
        d = ex("ppt")
        self.assertEqual(d["extraction"]["status"], "ok")
        self.assertEqual(d["units"][0]["text"], "Hash tables")
        self.assertEqual(d["metadata"]["family"], "presentation")

    def test_legacy_excel(self):
        d = ex("xls")
        self.assertEqual([u["label"] for u in d["units"]][:1], ["sheet:Grades:1-60"])
        self.assertIn("Ayşe", texts(d))

    def test_odt_via_libreoffice_has_pages(self):
        d = ex("odt_lo")
        self.assertEqual(d["format"], "odt")
        self.assertIn("Quicksort", texts(d))
        self.assertIn("pages", d["metadata"])


class SniffAndRejectTests(unittest.TestCase):
    def test_no_extension_pdf(self):
        d = ex("noext")
        self.assertEqual(d["format"], "pdf")
        self.assertTrue(any("detected from the content" in w for w in d["extraction"]["warnings"]))

    def test_wrong_extension_docx_named_pdf(self):
        d = ex("wrong_ext")
        self.assertEqual(d["format"], "docx")
        self.assertIn("Quicksort", texts(d))
        self.assertTrue(any("really .docx" in w for w in d["extraction"]["warnings"]))

    def test_plain_text_without_extension(self):
        self.assertIn("Week 2: hashing.", texts(ex("plain_noext")))

    def test_word_files_that_are_really_rtf_html_or_garbage(self):
        d = TMP / "worddoc"
        d.mkdir(exist_ok=True)
        (d / "rtf.doc").write_bytes(b"{\\rtf1\\ansi Saved as RTF by Word.\\par}")
        (d / "web.doc").write_bytes(b"<html><body><p>Saved as a web page by Word.</p></body></html>")
        (d / "junk.doc").write_bytes(b"\xd0\xcf\x11\xe0")
        self.assertIn("Saved as RTF by Word.", texts(extract(d / "rtf.doc", work_dir=TMP / "work")))
        self.assertIn("Saved as a web page by Word.", texts(extract(d / "web.doc", work_dir=TMP / "work")))
        with self.assertRaises(ExtractionError) as cm:
            extract(d / "junk.doc", work_dir=TMP / "work")
        self.assertIn("not a real .doc", str(cm.exception))

    def test_binary_and_7z_rejected_with_reason(self):
        ok, why = can_read(FX["binary"])
        self.assertFalse(ok)
        self.assertIn("unsupported", why)
        ok, why = can_read(FX["sevenzip"])
        self.assertFalse(ok)
        self.assertIn("7-Zip", why)


class ArchiveTests(unittest.TestCase):
    def test_zip_is_unpacked_safely(self):
        dest = TMP / "unz"
        files, warns = unpack_archive(FX["zip"], dest)
        names = sorted(n for _, n in files)
        self.assertEqual(names, ["notes/readme.md", "tools/setup.exe", "week1/handout.docx", "week1/lecture.pdf"])
        self.assertTrue(any("../evil.txt" in w for w in warns))
        self.assertFalse((TMP / "evil.txt").exists())
        for f, _ in files:
            self.assertIn(dest.resolve(), f.resolve().parents)

    def test_tar_links_skipped(self):
        files, warns = unpack_archive(FX["tgz"], TMP / "untar")
        self.assertEqual([n for _, n in files], ["summary.md"])
        self.assertTrue(any("link" in w for w in warns))


class LabelTests(unittest.TestCase):
    def test_new_locators_in_three_languages(self):
        cases = {"sheet:Grades:1-60": ("Grades, rows 1–60", "Grades، الصفوف 1–60", "Grades, satır 1–60"),
                 "lines 10-20": ("lines 10–20", "الأسطر 10–20", "satır 10–20"),
                 "cell 3": ("cell 3", "خلية 3", "hücre 3"),
                 "time:00:02:00-00:04:00": ("00:02:00–00:04:00",) * 3}
        for label, want in cases.items():
            for lang, w in zip(("en", "ar", "tr"), want):
                self.assertEqual(loc_label(lang, label, 1), w)


class IngestAllFormatsTests(unittest.TestCase):
    """Ingest a mixed folder, cite new locator kinds, validate and build."""

    @classmethod
    def setUpClass(cls):
        cls.inp = TMP / "mixed"
        cls.inp.mkdir()
        for key in ("zip", "xlsx", "srt", "code", "html", "notebook", "binary", "wav"):
            shutil.copy(FX[key], cls.inp)
        if HAS_LO and FX.get("doc"):
            shutil.copy(FX["doc"], cls.inp)
        cls.course = TMP / "course"
        _, cls.rep = run_sv("ingest", cls.course, cls.inp, "--course-id", "mix", "--lang", "en")
        cls.index = json.loads((cls.course / "sources" / "source-index.json").read_text(encoding="utf-8"))
        cls.by_name = {s["filename"]: s for s in cls.index["sources"]}

    def test_archive_members_become_sources(self):
        self.assertIn("week1_bundle.zip/week1/lecture.pdf", self.by_name)
        self.assertIn("week1_bundle.zip/week1/handout.docx", self.by_name)
        self.assertIn("week1_bundle.zip/notes/readme.md", self.by_name)
        rejected = json.dumps(self.rep["rejected"])
        self.assertIn("evil.txt", rejected)
        self.assertIn("setup.exe", rejected)
        self.assertIn("data.xyz", rejected)
        self.assertIn("office_hours.wav", json.dumps(self.rep["failed"]) + json.dumps(self.rep["rejected"]))

    def test_index_matches_schema(self):
        self.assertEqual(check_schema(self.index, SCHEMAS["source-index"]), [])
        for s in self.index["sources"]:
            data = json.loads((self.course / "sources" / "extracted" / f"{s['source_id']}.json").read_text(encoding="utf-8"))
            self.assertEqual(check_schema(data, SCHEMAS["extracted"]), [], s["filename"])

    @unittest.skipUnless(HAS_LO, "LibreOffice is not installed")
    def test_converted_pdf_is_kept_and_linked_with_pages(self):
        s = self.by_name["handout_legacy.doc"]
        self.assertTrue((self.course / s["converted"]).exists())
        self.assertTrue(s["link"].endswith(".pdf"))
        self.assertTrue(s["paged_link"])
        self.assertFalse((self.course / "sources" / ".work").exists())

    def test_citations_to_sheets_lines_and_times_validate_and_build(self):
        ids = {k: self.by_name[k]["source_id"] for k in ("grades.xlsx", "lecture3.srt", "sorting.py")}
        cards = {"schema_version": "1.0", "lang": "en", "cards": [
            {"id": "C1", "format": "qa", "front": "Ayşe's score in row 3?", "back": "51", "provenance": "source",
             "citations": [{"source_id": ids["grades.xlsx"], "page": 1, "quote": "Ayşe | 51"}]},
            {"id": "C2", "format": "qa", "front": "What does quicksort pick?", "back": "A pivot.",
             "provenance": "source",
             "citations": [{"source_id": ids["lecture3.srt"], "page": 1, "quote": "Quicksort picks a pivot"}]},
            {"id": "C3", "format": "qa", "front": "How is the pivot chosen in sorting.py?", "back": "The middle element.",
             "provenance": "source",
             "citations": [{"source_id": ids["sorting.py"], "page": 1, "quote": "pivot = a[len(a) // 2]"}]},
            {"id": "C4", "format": "qa", "front": "Invented", "back": "x", "provenance": "source",
             "citations": [{"source_id": ids["grades.xlsx"], "page": 1, "quote": "Ayşe | 12"}]}]}
        (self.course / "flashcards").mkdir(exist_ok=True)
        (self.course / "flashcards" / "flashcards.json").write_text(json.dumps(cards, ensure_ascii=False), encoding="utf-8")
        _, rep = run_sv("validate", self.course, check=False)
        fc = rep["artifacts"]["flashcards"]
        self.assertEqual(fc["status"], "partial")
        self.assertEqual(fc["excluded"], ["C4"])
        _, b = run_sv("build", self.course, "--export", "html")
        page = (self.course / "study.html").read_text(encoding="utf-8")
        data = json.loads(re.search(r'<script[^>]*id="sv-data"[^>]*>(.*?)</script>', page, re.S).group(1))
        self.assertEqual(data["labels"][ids["grades.xlsx"]]["1"], "sheet:Grades:1-60")
        self.assertTrue(data["labels"][ids["lecture3.srt"]]["1"].startswith("time:"))
        self.assertFalse(data["sources"][ids["grades.xlsx"]]["paged"])


if __name__ == "__main__":
    unittest.main()
