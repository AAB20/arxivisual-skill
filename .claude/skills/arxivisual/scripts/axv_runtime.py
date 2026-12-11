"""Runtime helpers imported by every generated scene.

Generated scenes do:

    from manim import *
    from axv_runtime import *

and then use `ltext(...)` for any human-language text, `MathTex` for math only,
`row(...)` to place text and math side by side in reading order, and
`setup_voice(self)` at the top of `construct`.

Language settings come from environment variables that render.py sets:
    AXV_LANG        on-screen language: en | ar | tr
    AXV_NARRATION   narration language (defaults to AXV_LANG)
    AXV_TTS         edge (default) | gemini (Google AI Studio, needs GEMINI_API_KEY)
    AXV_VOICE       optional voice override (edge-tts name, or a Gemini voice like Kore)
    AXV_FONT        optional font override
    AXV_CACHE_DIR   voiceover cache directory
"""
from __future__ import annotations

import os
from functools import lru_cache

from manim import DOWN, LEFT, RIGHT, WHITE, Text, VGroup

LANG = os.environ.get("AXV_LANG", "en").lower()
NARRATION_LANG = os.environ.get("AXV_NARRATION", LANG).lower()
IS_RTL = LANG == "ar"

# Preferred fonts, first installed one wins.
_FONT_PREFS = {
    "ar": ["Noto Naskh Arabic", "Noto Sans Arabic", "Amiri", "Segoe UI", "Arial", "Tahoma", "DejaVu Sans"],
    "tr": ["Noto Sans", "Inter", "Segoe UI", "Arial", "DejaVu Sans"],
    "en": ["Noto Sans", "Inter", "Segoe UI", "Arial", "DejaVu Sans"],
}

# Characters per line before wrapping. Arabic glyphs are wider at the same size.
_WRAP = {"ar": 28, "tr": 34, "en": 36}
# Arabic reads small at the same point size, so scale it up a bit.
_SIZE_SCALE = {"ar": 1.15, "tr": 1.0, "en": 1.0}


@lru_cache(maxsize=None)
def _installed_fonts() -> frozenset[str]:
    try:
        import manimpango

        return frozenset(manimpango.list_fonts())
    except Exception:
        return frozenset()


@lru_cache(maxsize=None)
def font_for(lang: str = LANG) -> str:
    override = os.environ.get("AXV_FONT")
    if override:
        return override
    installed = _installed_fonts()
    prefs = _FONT_PREFS.get(lang, _FONT_PREFS["en"])
    for name in prefs:
        if name in installed:
            return name
    return prefs[-1] if not installed else prefs[0]


def wrap(s: str, width: int | None = None) -> str:
    """Greedy word wrap. Keeps explicit newlines."""
    width = width or _WRAP.get(LANG, 36)
    out_lines: list[str] = []
    for para in s.split("\n"):
        line = ""
        for word in para.split():
            if line and len(line) + 1 + len(word) > width:
                out_lines.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        out_lines.append(line)
    # Don't leave one short word alone on the last line: pull it up if it fits with some slack.
    if len(out_lines) >= 2 and " " not in out_lines[-1] and len(out_lines[-2]) + 1 + len(out_lines[-1]) <= width + 8:
        out_lines[-2:] = [f"{out_lines[-2]} {out_lines[-1]}"]
    return "\n".join(out_lines)


def ltext(s: str, size: float = 36, color=WHITE, width: int | None = None, weight: str = "NORMAL", **kwargs) -> Text:
    """Language-aware Text: right font, size scaling, and word wrap.

    Pango shapes Arabic (joined letters, right-to-left) inside Text, so never
    put Arabic in Tex/MathTex.
    """
    line_spacing = kwargs.pop("line_spacing", 0.9)
    common = dict(font=font_for(LANG), font_size=size * _SIZE_SCALE.get(LANG, 1.0), color=color, weight=weight)
    lines = [ln for ln in wrap(s, width).split("\n")]
    if len(lines) == 1:
        return _one_line(lines[0], common, kwargs)
    # Render line by line: a short line inside a multi-line Text can come out empty
    # on its own (see _one_line), and per-line rendering lets each one fall back.
    parts = [_one_line(ln, common, kwargs) for ln in lines if ln.strip()]
    group = VGroup(*parts)
    group.arrange(DOWN, aligned_edge=RIGHT if IS_RTL else LEFT, buff=0.18 * line_spacing * common["font_size"] / 36)
    return group


_ARABIC_RE = None
# A run of Latin letters/digits, allowing inner spaces and ASCII punctuation ("4 GiB", "llama.cpp / GGML").
import re as _re

# A leading "(" belongs to the run too: left outside, "(XNU)" in an RTL line came out as "XNU))".
# En/em dashes join a range like "1940s–1950s" into one run; split, it reads "1950s–1940s".
_LATIN_RUN_RE = _re.compile(r"\(?[A-Za-z0-9](?:[A-Za-z0-9 .,:/_+\-–—%()=<>×]*[A-Za-z0-9%)])?")


def _one_line(text: str, common: dict, kwargs: dict):
    global _ARABIC_RE
    if _ARABIC_RE is None:
        import re

        _ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
    if IS_RTL and _ARABIC_RE.search(text):
        # Arabic lines go through MarkupText: Text drops glyphs in several mixed cases
        # ("واجهة RKNN" came out as just "RKNN", and short words like "صح" vanish).
        # - Each Latin/number run ("4 GiB", "llama.cpp") is wrapped in LEFT-TO-RIGHT ISOLATE
        #   ... PDI so it keeps its own order (otherwise "4 GiB" shows as "GiB 4").
        # - The whole line is wrapped in RIGHT-TO-LEFT ISOLATE ... PDI, because Pango takes
        #   the paragraph direction from the first strong character ("CPU أم NPU؟").
        from xml.sax.saxutils import escape

        from manim import MarkupText

        body = _LATIN_RUN_RE.sub(lambda m: "⁦" + m.group(0) + "⁩", text.strip("⁧⁩"))
        t = MarkupText(escape("⁧" + body + "⁩"), **common, **kwargs)
        if t.submobjects:
            return t
    t = Text(text, **common, **kwargs)
    if not t.submobjects and text.strip():
        # Pango through Text sometimes returns no glyphs for short Arabic words
        # (e.g. "صح", "هدر", "أنوية"). MarkupText goes through a different path and draws them.
        from xml.sax.saxutils import escape

        from manim import MarkupText

        t = MarkupText(escape(text), **common, **kwargs)
    return t


def title_text(s: str, size: float = 44, **kwargs) -> Text:
    return ltext(s, size=size, weight="BOLD", **kwargs)


def row(*parts, buff: float = 0.3) -> VGroup:
    """Lay parts out in reading order: left-to-right, or right-to-left for Arabic.

    Pass parts in logical order (first thing read first): row(ltext("loss"), MathTex("L"))
    """
    g = VGroup(*parts)
    g.arrange(LEFT if IS_RTL else RIGHT, buff=buff)
    return g


def reading_edge():
    """Edge where a line of text starts: RIGHT for Arabic, LEFT otherwise."""
    return RIGHT if IS_RTL else LEFT


# ---------------------------------------------------------------- voiceover

_VOICES = {
    "ar": "ar-SA-HamedNeural",
    "tr": "tr-TR-AhmetNeural",
    "en": "en-US-AndrewNeural",
}


def voice_for(lang: str = NARRATION_LANG) -> str:
    return os.environ.get("AXV_VOICE") or _VOICES.get(lang, _VOICES["en"])


def tts_engine() -> str:
    """AXV_TTS: edge (default, free) or gemini (Google AI Studio; needs GEMINI_API_KEY)."""
    engine = os.environ.get("AXV_TTS", "edge").lower()
    if engine == "gemini":
        from gemini_tts_service import api_key

        if not api_key():
            import sys

            print("[axv] AXV_TTS=gemini but GEMINI_API_KEY is not set; using edge-tts.", file=sys.stderr)
            return "edge"
    return engine if engine in ("edge", "gemini") else "edge"


def setup_voice(scene) -> None:
    """Attach the speech service (edge-tts or Gemini TTS). Call first thing in construct()."""
    cache_dir = os.environ.get("AXV_CACHE_DIR")
    if cache_dir:
        # One cache per scene class: manim-voiceover rewrites cache.json on every line, so two
        # renders sharing one index (two at a time, or a render next to a dry run) corrupt it.
        from pathlib import Path

        cache_dir = str(Path(cache_dir) / type(scene).__name__)
        _repair_cache_index(Path(cache_dir) / "cache.json")
    if tts_engine() == "gemini":
        from gemini_tts_service import GEMINI_VOICES, GeminiTTSService

        # --voice may name an edge voice (ar-SA-HamedNeural); only pass it on if it is a Gemini voice.
        v = os.environ.get("AXV_VOICE")
        scene.set_speech_service(GeminiTTSService(voice=v if v in GEMINI_VOICES else None,
                                                  lang=NARRATION_LANG, cache_dir=cache_dir))
        return
    from edge_tts_service import EdgeTTSService

    scene.set_speech_service(EdgeTTSService(voice=voice_for(), cache_dir=cache_dir))


def _repair_cache_index(path) -> None:
    """Keep the first valid JSON list in a voiceover cache.json that a crash left with extra data."""
    import json

    if not path.exists():
        return
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        try:
            data, _ = json.JSONDecoder().raw_decode(raw.lstrip())
        except json.JSONDecodeError:
            data = []
        path.write_text(json.dumps(data if isinstance(data, list) else [], ensure_ascii=False, indent=2),
                        encoding="utf-8")


__all__ = [
    "LANG",
    "NARRATION_LANG",
    "IS_RTL",
    "font_for",
    "wrap",
    "ltext",
    "title_text",
    "row",
    "reading_edge",
    "voice_for",
    "tts_engine",
    "setup_voice",
]
