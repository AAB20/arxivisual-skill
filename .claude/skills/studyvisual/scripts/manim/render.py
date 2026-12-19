"""Render one generated scene to MP4 (Studyvisual copy of the arXivisual engine).

Usage:
    python render.py <scene_file.py> --lang ar|en|tr|ckb|kmr [--narration L] [--quality m] [--voice V]
                      [--tts system|none|edge|gemini]

--tts system (default) uses this computer's offline voices; none makes a silent video (captions only).
edge and gemini send the narration text online (Microsoft / Google): use them only when the user asks.
--tts gemini needs GEMINI_API_KEY; --voice then takes a Gemini voice name (Kore, Charon, ...).
Sorani and Kurmanji have no Edge or Gemini voice and fall back to system, then none.
The scene's subtitles are written next to the video as <stem>.vtt (the study page shows them).

The scene file must live in <out>/<id>/<lang>/scenes/. The video is copied to
<out>/<id>/<lang>/videos/<scene_file_stem>.mp4 and the voiceover cache is
<out>/<id>/<lang>/voice_cache/ (shared across retries, so re-renders are cheap).

Plans without a hand-written scene are animated in the Studyvisual style (sv_style.PlanScene):
    python render.py --plan <plan.json> --name <stem> --lang-dir <out>/<id>/<lang> --lang en [...]
writes <lang-dir>/videos/<stem>.mp4. SV_BURN=1 puts the narration on screen when the video is silent.

Prints JSON: {"ok": true, "video": "..."} or {"ok": false, "error": "<last lines of the traceback>"}.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LANGS = ["en", "ar", "tr", "ckb", "kmr"]


def srt_to_vtt(srt: str) -> str:
    """Manim writes the voiceover subtitles as SRT; browsers want WebVTT."""
    body = re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", srt.replace("\r\n", "\n").strip())
    return "WEBVTT\n\n" + body + "\n"


def tool_dirs() -> list[str]:
    """venv Scripts/bin (ffmpeg copied there) and TinyTeX, in case they are not on PATH yet."""
    dirs = [str(Path(sys.executable).parent)]
    appdata = os.environ.get("APPDATA")
    if appdata:
        dirs.append(str(Path(appdata) / "TinyTeX" / "bin" / "windows"))
    dirs.append(str(Path.home() / ".TinyTeX" / "bin" / "x86_64-linux"))
    dirs.append(str(Path.home() / "Library" / "TinyTeX" / "bin" / "universal-darwin"))
    return [d for d in dirs if Path(d).is_dir()]


def scene_env(lang: str, narration: str | None, voice: str | None, cache_dir: Path, tts: str = "system") -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(HERE), str(HERE.parent), env.get("PYTHONPATH", "")])   # + svlib
    env["PATH"] = os.pathsep.join(tool_dirs() + [env.get("PATH", "")])
    env["AXV_LANG"] = lang
    env["AXV_NARRATION"] = narration or lang
    env["AXV_CACHE_DIR"] = str(cache_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    env["AXV_TTS"] = tts
    if voice:
        env["AXV_VOICE"] = voice
    return env


def find_scene_class(src: str) -> str:
    m = re.search(r"^class\s+(\w+)\s*\(([^)]*Scene[^)]*)\)\s*:", src, re.M)
    if not m:
        raise SystemExit(json.dumps({"ok": False, "error": "No Scene subclass in file."}))
    return m.group(1)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("scene_file", nargs="?")
    ap.add_argument("--plan", help="storyboard plan JSON to animate with sv_style.PlanScene (no scene file)")
    ap.add_argument("--name", help="with --plan: video file stem")
    ap.add_argument("--lang-dir", help="with --plan: the course's <lang> folder")
    ap.add_argument("--lang", required=True, choices=LANGS)
    ap.add_argument("--narration", choices=LANGS)
    ap.add_argument("--voice")
    ap.add_argument("--tts", choices=["system", "none", "edge", "gemini"], default=os.environ.get("AXV_TTS", "system"))
    ap.add_argument("--quality", default="m", choices=["l", "m", "h"])
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()

    if args.plan:
        if not (args.name and args.lang_dir):
            print(json.dumps({"ok": False, "error": "--plan needs --name and --lang-dir"}))
            sys.exit(2)
        lang_dir = Path(args.lang_dir).resolve()
    elif args.scene_file:
        lang_dir = Path(args.scene_file).resolve().parent.parent
    else:
        print(json.dumps({"ok": False, "error": "give a scene file or --plan"}))
        sys.exit(2)
    videos = lang_dir / "videos"
    cache = lang_dir / "voice_cache"
    videos.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="axv-render-") as media:
        if args.plan:
            scene_path = Path(media) / f"{args.name}.py"
            scene_path.write_text("from sv_style import PlanScene\n\n\nclass StudyVideo(PlanScene):\n"
                                  f"    PLAN = {str(Path(args.plan).resolve())!r}\n", encoding="utf-8")
        else:
            scene_path = Path(args.scene_file).resolve()
        scene = find_scene_class(scene_path.read_text(encoding="utf-8"))
        cmd = [sys.executable, "-m", "manim", "render", f"-q{args.quality}", "--format=mp4",
               f"--media_dir={Path(media) / 'out'}", "--disable_caching", str(scene_path), scene]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=args.timeout, cwd=str(scene_path.parent), stdin=subprocess.DEVNULL,
                               env=scene_env(args.lang, args.narration, args.voice, cache, args.tts))
        except subprocess.TimeoutExpired:
            print(json.dumps({"ok": False, "error": f"Render timed out after {args.timeout}s."}))
            sys.exit(1)

        mp4s = sorted((Path(media) / "out").rglob("*.mp4"), key=lambda p: p.stat().st_size, reverse=True)
        mp4s = [p for p in mp4s if "partial_movie_files" not in p.parts]
        if r.returncode != 0 or not mp4s:
            tail = "\n".join((r.stderr or r.stdout or "").strip().splitlines()[-30:])
            print(json.dumps({"ok": False, "error": tail}, ensure_ascii=False))
            sys.exit(1)

        dest = videos / f"{scene_path.stem}.mp4"
        shutil.copyfile(mp4s[0], dest)
        srt = mp4s[0].with_suffix(".srt")
        if srt.exists() and srt.stat().st_size:
            dest.with_suffix(".vtt").write_text(srt_to_vtt(srt.read_text(encoding="utf-8", errors="replace")),
                                                encoding="utf-8")
    tts = args.tts
    notes = [ln.split("] ", 1)[1] for ln in (r.stderr or "").splitlines() if ln.startswith("[axv] ")]
    print(json.dumps({"ok": True, "video": str(dest), "scene_class": scene, "tts": tts,
                      "captions": dest.with_suffix(".vtt").name if dest.with_suffix(".vtt").exists() else None,
                      "notes": notes}, ensure_ascii=False))


if __name__ == "__main__":
    main()
