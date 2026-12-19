"""Manim engine for `sv.py video --engine manim` (and `--engine auto` when Manim is installed).

Two ways in:
  render_plan_manim  animates any storyboard plan in the Studyvisual style (scripts/manim/sv_style.PlanScene):
                     dark background, bold heading, outlined boxes and arrows that build up with the narration
  render_scenes      renders hand-written `<lang>/scenes/scene_<n>.py` (sv-manim-generator) after validation

The engine (scripts/manim: axv_runtime, render.py, validate_scene.py, extract_frames.py) is the arXivisual one,
bundled here and extended to Sorani and Kurmanji with offline narration. Scenes are written by the
sv-manim-generator agent from the storyboard plans. Manim needs Python 3.10-3.13 with `manim` and
`manim-voiceover` (and LaTeX for MathTex); point --python (or SV_MANIM_PYTHON) at that interpreter when the one
running sv.py is newer.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent / "manim"


_PY_CACHE: dict = {}


def manim_python(python: str | None = None) -> tuple[str, str | None]:
    """Return (interpreter, problem). problem is None when manim and manim-voiceover import there."""
    exe = python or os.environ.get("SV_MANIM_PYTHON") or sys.executable
    if exe in _PY_CACHE:
        return _PY_CACHE[exe]
    _PY_CACHE[exe] = res = _probe(exe)
    return res


def _probe(exe: str) -> tuple[str, str | None]:
    try:
        r = subprocess.run([exe, "-c", "import manim, manim_voiceover, sys; print(sys.version_info[:2])"],
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return exe, f"cannot run {exe}: {e}"
    if r.returncode:
        return exe, (f"{exe} has no manim/manim-voiceover. Use Python 3.10-3.13: `py -3.12 -m venv .venv-manim`, "
                     f"`.venv-manim\\Scripts\\pip install manim manim-voiceover`, then pass --python "
                     f".venv-manim\\Scripts\\python.exe (or set SV_MANIM_PYTHON)")
    return exe, None


def _json_run(cmd: list[str], timeout: int) -> tuple[int, dict]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, env=env)
    except subprocess.TimeoutExpired:
        return 1, {"ok": False, "error": f"timed out after {timeout}s"}
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, {"ok": False, "error": (r.stderr or r.stdout).strip()[-2000:]}


def scene_files(course_root: Path, lang: str, only: list[int] | None) -> list[Path]:
    d = course_root / lang / "scenes"
    out = []
    for p in sorted(d.glob("scene_*.py")) if d.exists() else []:
        tail = p.stem.split("_", 1)[1]
        if tail.isdigit() and (not only or int(tail) in only):
            out.append(p)
    return sorted(out, key=lambda p: int(p.stem.split("_", 1)[1]))


def render_scenes(course_dir: Path, lang: str, tts: str = "system", voice: str | None = None,
                  only: list[int] | None = None, overwrite: bool = False, python: str | None = None,
                  quality: str = "m", timeout: int = 900) -> dict:
    root = Path(course_dir)
    scenes = scene_files(root, lang, only)
    if not scenes:
        return {"ok": False, "error": f"no Manim scenes in {root / lang / 'scenes'} (the sv-manim-generator agent "
                                      f"writes scene_<n>.py from {lang}/plans/<n>.json)"}
    exe, problem = manim_python(python)
    if problem:
        return {"ok": False, "error": problem}
    results, failed = [], 0
    for sc in scenes:
        out = root / lang / "videos" / f"{sc.stem}.mp4"
        entry = {"scene": f"{lang}/scenes/{sc.name}", "video": f"{lang}/videos/{out.name}"}
        if out.exists() and not overwrite:
            entry.update(status="kept", note="a video already exists; pass --overwrite to replace it")
            results.append(entry)
            continue
        rc, val = _json_run([exe, str(ENGINE / "validate_scene.py"), str(sc), "--lang", lang], 300)
        errs = [i for i in val.get("issues", []) if i.get("severity") == "error"] if isinstance(val, dict) else []
        if rc or errs:
            entry.update(status="invalid", issues=errs or [val])
            results.append(entry)
            failed += 1
            continue
        cmd = [exe, str(ENGINE / "render.py"), str(sc), "--lang", lang, "--tts", tts, "--quality", quality,
               "--timeout", str(timeout)]
        if voice:
            cmd += ["--voice", voice]
        rc, res = _json_run(cmd, timeout + 60)
        if rc or not res.get("ok"):
            entry.update(status="error", error=res.get("error"))
            failed += 1
        else:
            entry.update(status="made", tts=res.get("tts"), captions=res.get("captions"), notes=res.get("notes", []))
        results.append(entry)
    return {"ok": failed == 0, "engine": "manim", "lang": lang, "python": exe, "videos": results,
            "made": sum(r["status"] == "made" for r in results), "failed": failed}


def render_plan_manim(plan: dict, out_mp4: Path, lang: str, tts: str = "none", voice: str | None = None,
                      sources: list[str] | None = None, python: str | None = None, quality: str = "m",
                      burn_captions: bool = True, timeout: int = 1800, sources_heading: str = "Sources") -> dict:
    """Animate one plan with PlanScene. Writes out_mp4 (+ .vtt). Raises RuntimeError on failure."""
    import tempfile
    exe, problem = manim_python(python)
    if problem:
        raise RuntimeError(problem)
    out_mp4 = Path(out_mp4)
    lang_dir = out_mp4.parent.parent
    with tempfile.TemporaryDirectory(prefix="sv-plan-") as td:
        pfile = Path(td) / "plan.json"
        data = dict(plan, _source_labels=list(sources or []), _sources_heading=sources_heading)
        pfile.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        cmd = [exe, str(ENGINE / "render.py"), "--plan", str(pfile), "--name", out_mp4.stem, "--lang-dir",
               str(lang_dir), "--lang", lang, "--narration", plan.get("narration_lang") or lang, "--tts", tts,
               "--quality", quality, "--timeout", str(timeout)]
        if voice:
            cmd += ["--voice", voice]
        os.environ["SV_BURN"] = "1" if burn_captions else "0"
        rc, res = _json_run(cmd, timeout + 60)
    if rc or not res.get("ok"):
        raise RuntimeError(res.get("error") or "Manim render failed")
    produced = lang_dir / "videos" / f"{out_mp4.stem}.mp4"
    if produced.resolve() != out_mp4.resolve():
        produced.replace(out_mp4)
    secs = 0.0
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(out_mp4)], capture_output=True, text=True, timeout=60)
        secs = round(float(r.stdout.strip() or 0), 1)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return {"engine": "manim", "seconds": secs, "captions": res.get("captions"), "beats": len(plan.get("beats") or []),
            "tts": res.get("tts"), "notes": res.get("notes", [])}


__all__ = ["render_scenes", "render_plan_manim", "manim_python", "scene_files", "ENGINE"]
