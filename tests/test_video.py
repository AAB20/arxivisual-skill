"""Built-in video maker (sv.py video): storyboard checks, LaTeX-to-text, rendering in English and Sorani (RTL),
captions, kept videos, refused citations, and the videos in the study page. Rendering tests need ffmpeg."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import run_sv
from svlib.evidence import Course
from svlib.video import check_plan, latex_to_text, media_seconds, pick_voice

HAS_FFMPEG = bool(shutil.which("ffmpeg"))
QUOTE = "The average running time of quicksort is O(n log n)."
LECTURE = ("# Lecture 3: Quicksort\n\nQuicksort is a divide and conquer algorithm. It picks a pivot element and "
           "partitions the array.\n\n" + QUOTE + " In the worst case it takes O(n^2) time.\n")


def make_course(root: Path) -> tuple[Path, str]:
    src = root / "in"
    src.mkdir()
    (src / "lecture3.md").write_text(LECTURE, encoding="utf-8")
    course = root / "course"
    run_sv("ingest", course, src, "--title", "Algorithms", "--lang", "en")
    sid = json.loads((course / "sources" / "source-index.json").read_text(encoding="utf-8"))["sources"][0]["source_id"]
    return course, sid


def en_plan(sid: str) -> dict:
    return {"n": 1, "topic_id": "t-quicksort", "concept_name": "Quicksort", "title": "Quicksort", "lang": "en",
            "narration_lang": "en", "citations": [{"source_id": sid, "page": 1, "quote": QUOTE}],
            "beats": [
                {"order": 1, "narration": "Quicksort sorts by splitting a list around one element.",
                 "on_screen": [{"kind": "text", "content": "Quicksort"}], "duration_seconds": 3},
                {"order": 2, "narration": "On average the running time is n log n.",
                 "on_screen": [{"kind": "math", "content": "T(n) = O(n \\log n)"},
                               {"kind": "shape", "content": "two halves"},
                               {"kind": "text", "content": "Average case"}], "duration_seconds": 3}]}


def ckb_plan(sid: str) -> dict:
    return {"n": 1, "topic_id": "t-quicksort", "concept_name": "Quicksort", "title": "ڕیزکردنی خێرا", "lang": "ckb",
            "narration_lang": "ckb", "citations": [{"source_id": sid, "page": 1, "quote": QUOTE}],
            "beats": [
                {"order": 1, "narration": "ڕیزکردنی خێرا لیستێک بە دابەشکردنی ڕیز دەکات.",
                 "on_screen": [{"kind": "text", "content": "ڕیزکردنی خێرا"}], "duration_seconds": 3},
                {"order": 2, "narration": "سەرەتا پیڤۆتێک هەڵدەبژێرین.",
                 "on_screen": [{"kind": "text", "content": "پیڤۆتێک هەڵبژێرە"}], "duration_seconds": 3}]}


def write_plan(course: Path, lang: str, n: int, plan: dict) -> None:
    d = course / lang / "plans"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{n}.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")


def frame_png(mp4: Path, at: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", str(mp4), "-frames:v", "1", str(out)],
                   check=True, stdin=subprocess.DEVNULL)
    return out


def text_columns(png: Path) -> tuple[float, float]:
    """Share of white (text) pixels in the outer left and right quarters of the upper body area of a frame.
    Headings are centred and box borders run edge to edge, so only where the text starts tells the direction."""
    import pymupdf
    pix = pymupdf.Pixmap(str(png))
    w, h, n = pix.width, pix.height, pix.n
    left = right = 0
    data = pix.samples
    for y in range(int(h * 0.12), int(h * 0.75), 4):
        for x in range(0, w, 4):
            i = (y * w + x) * n
            if min(data[i], data[i + 1], data[i + 2]) > 200:
                if x < w // 4:
                    left += 1
                elif x > w * 3 // 4:
                    right += 1
    total = max(1, left + right)
    return left / total, right / total


class LatexText(unittest.TestCase):
    def test_common_latex_becomes_readable_text(self):
        self.assertEqual(latex_to_text(r"\frac{a}{b}"), "a/b")
        self.assertEqual(latex_to_text(r"O(n \log n)"), "O(n log n)")
        self.assertEqual(latex_to_text(r"x^{2} + y_1"), "x² + y₁")
        self.assertEqual(latex_to_text(r"\sqrt{n}"), "√n")
        self.assertIn("α", latex_to_text(r"\alpha \le \beta"))
        self.assertIn("≤", latex_to_text(r"\alpha \le \beta"))
        self.assertEqual(latex_to_text(r"T(n) = 2T\left(\frac{n}{2}\right) + O(n)"), "T(n) = 2T(n/2) + O(n)")
        self.assertEqual(latex_to_text(r"\text{softmax}(QK^T)"), "softmax(QKᵀ)")


class PlanChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.course_dir, cls.sid = make_course(Path(cls.tmp.name))
        cls.course = Course(cls.course_dir)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_good_plan_passes(self):
        errors, warns = check_plan(en_plan(self.sid), self.course, {"t-quicksort"})
        self.assertEqual(errors, [])
        self.assertEqual(warns, [])

    def test_invented_quote_and_empty_narration_are_refused(self):
        plan = en_plan(self.sid)
        plan["citations"][0]["quote"] = "Quicksort always runs in linear time."
        plan["beats"][1]["narration"] = " "
        errors, _ = check_plan(plan, self.course, None)
        self.assertTrue(any("citation" in e for e in errors), errors)
        self.assertTrue(any("no narration" in e for e in errors), errors)

    def test_missing_citations_and_unknown_topic_warn(self):
        plan = en_plan(self.sid)
        plan.pop("citations")
        errors, warns = check_plan(plan, self.course, {"t-other"})
        self.assertEqual(errors, [])
        self.assertTrue(any("citations" in w for w in warns))
        self.assertTrue(any("topic map" in w for w in warns))

    def test_no_kurdish_or_unknown_voices_are_invented(self):
        self.assertEqual(pick_voice("none", "en", None), (None, None))
        v, why = pick_voice("edge", "ckb", None)
        self.assertIsNone(v)
        self.assertTrue(why)


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg not installed")
class Rendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.course, cls.sid = make_course(cls.root)
        write_plan(cls.course, "en", 1, en_plan(cls.sid))
        bad = en_plan(cls.sid)
        bad["citations"][0]["quote"] = "Invented sentence that is not in the lecture."
        write_plan(cls.course, "en", 2, bad)
        write_plan(cls.course, "ckb", 1, ckb_plan(cls.sid))
        cls.en_code, cls.en = run_sv("video", cls.course, "--engine", "slides", "--lang", "en", check=False)
        cls.ckb_code, cls.ckb = run_sv("video", cls.course, "--engine", "slides", "--lang", "ckb", check=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_english_video_is_made_with_captions(self):
        made = {v["n"]: v for v in self.en["videos"]}
        self.assertEqual(made[1]["status"], "made", made[1])
        mp4 = self.course / "en" / "videos" / "scene_1.mp4"
        self.assertTrue(mp4.exists())
        secs = media_seconds(mp4)
        self.assertGreater(secs, 5.5)
        self.assertLess(secs, 12)
        vtt = (self.course / "en" / "videos" / "scene_1.vtt").read_text(encoding="utf-8")
        self.assertTrue(vtt.startswith("WEBVTT"))
        self.assertEqual(vtt.count("-->"), 2)
        self.assertIn("On average the running time is n log n.", vtt)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
                                "-of", "json", str(mp4)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        streams = json.loads(probe.stdout)["streams"]
        self.assertEqual({s["codec_name"] for s in streams}, {"h264", "aac"})
        self.assertIn(1920, [s.get("width") for s in streams])

    def test_plan_with_invented_quote_is_refused(self):
        made = {v["n"]: v for v in self.en["videos"]}
        self.assertEqual(made[2]["status"], "error")
        self.assertFalse((self.course / "en" / "videos" / "scene_2.mp4").exists())
        self.assertEqual(self.en_code, 1)

    def test_sorani_video_is_right_to_left(self):
        self.assertEqual(self.ckb_code, 0, self.ckb)
        mp4 = self.course / "ckb" / "videos" / "scene_1.mp4"
        left, right = text_columns(frame_png(mp4, media_seconds(mp4) - 1, self.root / "ckb.png"))
        self.assertGreater(right, 0.8, f"Sorani text should sit on the right (left {left:.2f}, right {right:.2f})")
        vtt = (self.course / "ckb" / "videos" / "scene_1.vtt").read_text(encoding="utf-8")
        self.assertIn("ڕیزکردنی خێرا", vtt)

    def test_english_video_is_left_aligned(self):
        mp4 = self.course / "en" / "videos" / "scene_1.mp4"
        left, right = text_columns(frame_png(mp4, media_seconds(mp4) - 1, self.root / "en.png"))
        self.assertGreater(left, 0.8, f"English text should sit on the left (left {left:.2f}, right {right:.2f})")

    def test_existing_video_is_kept_without_overwrite(self):
        mp4 = self.course / "en" / "videos" / "scene_1.mp4"
        before = mp4.stat().st_mtime_ns
        _, res = run_sv("video", self.course, "--engine", "slides", "--lang", "en", "--only", "1")
        self.assertEqual(res["videos"][0]["status"], "kept")
        self.assertEqual(mp4.stat().st_mtime_ns, before)

    def test_study_page_lists_the_video_with_captions(self):
        run_sv("build", self.course)
        html = (self.course / "study.html").read_text(encoding="utf-8")
        self.assertIn("en/videos/scene_1.mp4", html)
        self.assertIn("WEBVTT", html)


if __name__ == "__main__":
    unittest.main()
