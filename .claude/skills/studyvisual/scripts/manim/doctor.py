"""Check that the Manim video engine (studyvisual/scripts/manim) can run here.

Usage: python doctor.py [--lang ar]
Prints a report and exits 1 if a required piece is missing.
"""
from __future__ import annotations

import argparse
import importlib
import platform
import os
import shutil
import subprocess
import sys

WIN = platform.system() == "Windows"


def _prepend_tool_dirs() -> None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from render import tool_dirs

    os.environ["PATH"] = os.pathsep.join(tool_dirs() + [os.environ.get("PATH", "")])


_prepend_tool_dirs()


def check(label: str, ok: bool, fix: str, required: bool = True) -> bool:
    mark = "OK  " if ok else ("FAIL" if required else "WARN")
    print(f"[{mark}] {label}")
    if not ok:
        print(f"       fix: {fix}")
    return ok or not required


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="en", choices=["en", "ar", "tr", "ckb", "kmr"])
    args = ap.parse_args()
    good = True

    v = sys.version_info
    good &= check(f"Python {v.major}.{v.minor}", (3, 10) <= (v.major, v.minor) <= (3, 13),
                  "Manim wheels exist for Python 3.10-3.13. Create a venv with one of those, e.g. "
                  + ("`py -3.12 -m venv .venv`" if WIN else "`uv venv -p 3.12`"))

    for mod, pip in [("manim", "manim"), ("manim_voiceover", "manim-voiceover")]:
        try:
            importlib.import_module(mod)
            ok = True
        except Exception:
            ok = False
        good &= check(f"python module {mod}", ok, f"pip install {pip}")

    good &= check("ffmpeg on PATH", bool(shutil.which("ffmpeg")),
                  "winget install Gyan.FFmpeg" if WIN else "install ffmpeg with your package manager")

    latex = shutil.which("latex") or shutil.which("pdflatex")
    good &= check("LaTeX (for MathTex)", bool(latex),
                  "winget install MiKTeX.MiKTeX  (then allow on-the-fly package installs)" if WIN
                  else "install texlive (texlive-latex-extra) or TinyTeX")

    try:
        import manimpango

        fonts = set(manimpango.list_fonts())
        if args.lang in ("ar", "ckb"):
            has = [f for f in ("Noto Naskh Arabic", "Noto Sans Arabic", "Amiri", "Segoe UI", "Arial") if f in fonts]
            check(f"Arabic-script font ({', '.join(has) or 'none'})", bool(has),
                  "Install Noto Naskh Arabic from https://fonts.google.com/noto/specimen/Noto+Naskh+Arabic",
                  required=True)
            if has and not any(f.startswith("Noto") or f == "Amiri" for f in has):
                print("       note: using a system font; Noto Naskh Arabic looks better for long text.")
        else:
            has = [f for f in ("Noto Sans", "Inter", "Segoe UI", "Arial", "DejaVu Sans") if f in fonts]
            check(f"Latin font ({', '.join(has) or 'none'})", bool(has), "Install Noto Sans")
    except Exception:
        check("font list (manimpango)", False, "pip install manim", required=False)

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        from svlib.video import system_voice
        sv = system_voice(args.lang)
    except Exception:
        sv = None
    check(f"offline {args.lang} voice for narration (--tts system): {sv or 'none'}", bool(sv),
          "without one the video is silent with captions; --tts edge (online) has en/ar/tr voices", required=False)

    try:
        out = subprocess.run([sys.executable, "-m", "edge_tts", "--list-voices"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=40)
        ok = "ar-SA-HamedNeural" in out.stdout and "tr-TR-AhmetNeural" in out.stdout
    except Exception:
        ok = False
    check("edge-tts voices reachable (optional: --tts edge, online)", ok, "pip install -U edge-tts", required=False)

    # Optional Gemini TTS (Google AI Studio): only checks that the SDK is there and a key is set.
    try:
        importlib.import_module("google.genai")
        sdk = True
    except Exception:
        sdk = False
    check("python module google-genai (optional: --tts gemini)", sdk, "pip install \"google-genai>=2.25\"",
          required=False)
    has_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    check("GEMINI_API_KEY set (optional: --tts gemini)", has_key,
          "create a key at https://aistudio.google.com/apikey and set GEMINI_API_KEY yourself", required=False)

    print("\nREADY" if good else "\nNOT READY: fix the FAIL lines above")
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
