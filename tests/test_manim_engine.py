"""The arXivisual Manim engine bundled in studyvisual/scripts/manim: Kurdish language checks in the validator,
subtitle conversion, offline/silent narration choice, and `sv.py video --engine manim` wiring.
Manim itself is not needed: the runtime is loaded against a small stand-in for the manim packages."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from helpers import SV_SCRIPTS, run_sv

ENGINE = SV_SCRIPTS / "manim"
# The Python that has Manim: SV_MANIM_PYTHON (Manim needs 3.10-3.13) or the one running the tests.
MANIM_PY = os.environ.get("SV_MANIM_PYTHON") or sys.executable
HAS_MANIM = shutil.which("ffmpeg") is not None and subprocess.run(
    [MANIM_PY, "-c", "import manim, manim_voiceover"], capture_output=True).returncode == 0

SCENE = '''from manim import *
from manim_voiceover import VoiceoverScene
from axv_runtime import *
from sv_style import *


class Scene1(VoiceoverScene):
    def construct(self):
        setup_voice(self)
        # Beat 1
        t = title_text("{title}")
        with self.voiceover(text="{n1}") as tracker:
            self.play(Write(t), run_time=tracker.duration)
        # Beat 2
        m = math_mob(r"{math}")
        with self.voiceover(text="{n2}") as tracker:
            self.play(Write(m), run_time=tracker.duration)
        # Beat 3
        with self.voiceover(text="{n3}") as tracker:
            self.play(FadeOut(t, m), run_time=tracker.duration)
'''

CKB = dict(title="ڕیزکردنی خێرا", math="O(n \\\\log n)",
           n1="ڕیزکردنی خێرا لیستێک بە دابەشکردن بۆ دوو بەش ڕیز دەکات.",
           n2="کاتی ناوەندی ئەم ڕێگایە ئێن جارانی لۆگی ئێنە.",
           n3="لە خراپترین حاڵەتدا کاتەکە چوارگۆشەیی ئێنە.")
KMR = dict(title="Rêzkirina bilez", math="O(n \\\\log n)",
           n1="Rêzkirina bilez lîsteyekê bi parvekirina wê li du beşan rêz dike.",
           n2="Dema navîn a vê rêbazê n carî logarîtma n e.",
           n3="Di rewşa herî xirab de dem çargoşeya n e.")


def write_scene(d: Path, lang: str, fields: dict) -> Path:
    p = d / lang / "scenes" / "scene_1.py"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(SCENE.format(**fields), encoding="utf-8")
    return p


def validate(path: Path, lang: str) -> dict:
    r = subprocess.run([sys.executable, str(ENGINE / "validate_scene.py"), str(path), "--lang", lang],
                       capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return json.loads(r.stdout)


# A stand-in for manim / manim_voiceover: enough for axv_runtime and sv_tts_service to import.
STUB = {
    "manim/__init__.py": "DOWN=LEFT=RIGHT=WHITE=None\nclass Text: pass\nclass VGroup: pass\n",
    "manim_voiceover/__init__.py": "",
    "manim_voiceover/services/__init__.py": "",
    "manim_voiceover/services/base.py": "class SpeechService:\n    def __init__(self, **kw):\n        self.cache_dir = kw.get('cache_dir')\n",
}


def runtime_probe(env_extra: dict, code: str) -> dict:
    with tempfile.TemporaryDirectory() as td:
        for rel, body in STUB.items():
            p = Path(td) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8",
                   PYTHONPATH=os.pathsep.join([td, str(ENGINE), str(SV_SCRIPTS)]), **env_extra)
        env.pop("AXV_VOICE", None)
        r = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True,
                           encoding="utf-8", env=env, cwd=td)
        if r.returncode:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])


class Validator(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sv-manim-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sorani_and_kurmanji_scenes_pass(self):
        self.assertTrue(validate(write_scene(self.tmp, "ckb", CKB), "ckb")["ok"])
        self.assertTrue(validate(write_scene(self.tmp, "kmr", KMR), "kmr")["ok"])

    def test_wrong_script_narration_is_an_error(self):
        bad = dict(CKB, n1="Quicksort sorts a list by splitting it into two parts.")
        codes = [i["code"] for i in validate(write_scene(self.tmp, "ckb", bad), "ckb")["issues"]]
        self.assertIn("narration-language", codes)
        bad = dict(KMR, n2=CKB["n2"])
        codes = [i["code"] for i in validate(write_scene(self.tmp, "kmr", bad), "kmr")["issues"]]
        self.assertIn("narration-language", codes)

    def test_sorani_inside_mathtex_is_an_error(self):
        bad = dict(CKB, math="کات = n")
        res = validate(write_scene(self.tmp, "ckb", bad), "ckb")
        self.assertFalse(res["ok"])
        self.assertIn("arabic-in-tex", [i["code"] for i in res["issues"]])


class Runtime(unittest.TestCase):
    def test_sorani_is_rtl_and_kurmanji_is_not(self):
        code = "import json, axv_runtime as r; print(json.dumps([r.IS_RTL, r._WRAP[r.LANG], r._SIZE_SCALE[r.LANG]]))"
        self.assertEqual(runtime_probe({"AXV_LANG": "ckb"}, code), [True, 28, 1.15])
        self.assertEqual(runtime_probe({"AXV_LANG": "kmr"}, code), [False, 34, 1.0])

    def test_online_engines_fall_back_offline_for_kurdish(self):
        code = "import json, axv_runtime as r; print(json.dumps(r.tts_engine()))"
        # No Edge voice for Sorani and no offline Sorani voice anywhere: silent with captions.
        self.assertEqual(runtime_probe({"AXV_LANG": "ckb", "AXV_TTS": "edge"}, code), "none")
        self.assertEqual(runtime_probe({"AXV_LANG": "ckb"}, code), "none")
        self.assertEqual(runtime_probe({"AXV_LANG": "en", "AXV_TTS": "none"}, code), "none")
        self.assertEqual(runtime_probe({"AXV_LANG": "en", "AXV_TTS": "edge"}, code), "edge")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_silent_service_writes_mp3_as_long_as_the_sentence(self):
        code = """
            import json, subprocess, shutil, tempfile
            from pathlib import Path
            from sv_tts_service import SilentService, reading_seconds
            d = Path(tempfile.mkdtemp())
            out = d / "a.mp3"
            text = "ڕیزکردنی خێرا لیستێک بە دابەشکردن بۆ دوو بەش ڕیز دەکات."
            SilentService().synthesize(text, out)
            r = subprocess.run([shutil.which("ffmpeg"), "-i", str(out)], capture_output=True, text=True)
            import re
            h, m, s = re.search(r"Duration: (\\d+):(\\d+):([\\d.]+)", r.stderr).groups()
            print(json.dumps([float(s), reading_seconds(text)]))
        """
        got, want = runtime_probe({"AXV_LANG": "ckb"}, code)
        self.assertAlmostEqual(got, want, delta=0.15)


class Render(unittest.TestCase):
    def test_srt_to_vtt(self):
        sys.path.insert(0, str(ENGINE))
        try:
            from render import srt_to_vtt
        finally:
            sys.path.remove(str(ENGINE))
        vtt = srt_to_vtt("1\r\n00:00:00,000 --> 00:00:02,500\r\nسڵاو\r\n")
        self.assertTrue(vtt.startswith("WEBVTT\n\n1\n00:00:00.000 --> 00:00:02.500\nسڵاو"))

    def test_render_accepts_kurdish(self):
        r = subprocess.run([sys.executable, str(ENGINE / "render.py"), "--help"], capture_output=True, text=True)
        self.assertIn("ckb", r.stdout)
        self.assertIn("kmr", r.stdout)
        self.assertIn("system", r.stdout)

    def test_render_offers_plan_mode(self):
        r = subprocess.run([sys.executable, str(ENGINE / "render.py"), "--help"], capture_output=True, text=True)
        self.assertIn("--plan", r.stdout)

    @unittest.skipUnless(HAS_MANIM, "manim and manim-voiceover not installed")
    def test_infer_picks_layouts(self):
        code = textwrap.dedent("""
            import json, sys
            sys.path.insert(0, sys.argv[1])
            from sv_style import infer
            plan = {"title": "T"}
            out = [infer({"on_screen": [{"kind": "text", "content": "Sorting"}]}, 0, plan)[0],
                   infer({"on_screen": [{"kind": "text", "content": "R"}, {"kind": "math", "content": "x^2"}]}, 1, plan)[0],
                   infer({"on_screen": [{"kind": "code", "content": "x = 1"}]}, 1, plan)[0],
                   infer({"on_screen": [{"kind": "text", "content": "H"}, {"kind": "text", "content": "a"}]}, 1, plan)[0],
                   infer({"layout": "quiz", "data": {"stem": "?"}}, 1, plan)[0]]
            print(json.dumps(out))
        """)
        r = subprocess.run([MANIM_PY, "-c", code, str(ENGINE)], capture_output=True, text=True, timeout=300)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), ["title", "formula", "code", "points", "quiz"],
                         r.stderr[-800:])

    def test_sv_video_engine_manim_without_scenes_or_manim(self):
        tmp = Path(tempfile.mkdtemp(prefix="sv-manim-"))
        try:
            src = tmp / "in"
            src.mkdir()
            (src / "notes.md").write_text("# Sorting\n\nQuicksort splits a list around a pivot.\n", encoding="utf-8")
            course = tmp / "course"
            run_sv("ingest", course, src, "--title", "T", "--lang", "ckb")
            rc, res = run_sv("video", course, "--engine", "manim", check=False)
            self.assertEqual(rc, 1)
            self.assertIn("sv-manim-generator", res["error"])
            write_scene(course, "ckb", CKB)
            if not HAS_MANIM:
                rc, res = run_sv("video", course, "--engine", "manim", check=False)
                self.assertEqual(rc, 1)
                self.assertIn("manim", res["error"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipUnless(HAS_MANIM, "manim and manim-voiceover not installed in this Python")
    def test_full_kurmanji_render(self):
        tmp = Path(tempfile.mkdtemp(prefix="sv-manim-"))
        try:
            src = tmp / "in"
            src.mkdir()
            (src / "notes.md").write_text("# Rêzkirin\n\nRêzkirina bilez.\n", encoding="utf-8")
            course = tmp / "course"
            run_sv("ingest", course, src, "--title", "T", "--lang", "kmr")
            write_scene(course, "kmr", KMR)
            rc, res = run_sv("video", course, "--engine", "manim", "--quality", "l", "--tts", "none",
                             "--python", MANIM_PY, check=False)
            self.assertEqual(res["made"], 1, res)
            self.assertTrue((course / "kmr" / "videos" / "scene_1.mp4").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
