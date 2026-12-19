"""Runtime helpers imported by every generated scene (Studyvisual copy of the arXivisual engine, with Kurdish).

Generated scenes do:

    from manim import *
    from axv_runtime import *

and then use `ltext(...)` for any human-language text, `MathTex` for math only,
`row(...)` to place text and math side by side in reading order, and
`setup_voice(self)` at the top of `construct`.

Language settings come from environment variables that render.py sets:
    AXV_LANG        on-screen language: en | ar | tr | ckb (Sorani, RTL) | kmr (Kurmanji)
    AXV_NARRATION   narration language (defaults to AXV_LANG)
    AXV_TTS         system (default: this computer's offline voices) | none (silent, captions only)
                    | edge (Microsoft, online) | gemini (Google AI Studio, online, needs GEMINI_API_KEY)
                    A language with no voice in the chosen engine falls back to system, then none.
    AXV_VOICE       optional voice override (sapi:NAME / say:NAME / espeak:CODE, an edge-tts name, or a Gemini voice)
    AXV_FONT        optional font override
    AXV_CACHE_DIR   voiceover cache directory
"""
from __future__ import annotations

import os
from functools import lru_cache

from manim import DOWN, LEFT, RIGHT, WHITE, Text, VGroup

LANG = os.environ.get("AXV_LANG", "en").lower()
NARRATION_LANG = os.environ.get("AXV_NARRATION", LANG).lower()
RTL_LANGS = ("ar", "ckb")
IS_RTL = LANG in RTL_LANGS

# Preferred fonts, first installed one wins.
_FONT_PREFS = {
    "ar": ["Noto Naskh Arabic", "Noto Sans Arabic", "Amiri", "Segoe UI", "Arial", "Tahoma", "DejaVu Sans"],
    "tr": ["Noto Sans", "Inter", "Segoe UI", "Arial", "DejaVu Sans"],
    "en": ["Noto Sans", "Inter", "Segoe UI", "Arial", "DejaVu Sans"],
    # Sorani needs ڕ ڵ ێ ۆ ە: Noto Naskh/Sans Arabic and Segoe UI have them.
    "ckb": ["Noto Naskh Arabic", "Noto Sans Arabic", "Segoe UI", "Tahoma", "Arial", "DejaVu Sans"],
    "kmr": ["Noto Sans", "Inter", "Segoe UI", "Arial", "DejaVu Sans"],
}

# Characters per line before wrapping. Arabic glyphs are wider at the same size.
_WRAP = {"ar": 28, "ckb": 28, "tr": 34, "kmr": 34, "en": 36}
# Arabic reads small at the same point size, so scale it up a bit.
_SIZE_SCALE = {"ar": 1.15, "ckb": 1.15, "tr": 1.0, "kmr": 1.0, "en": 1.0}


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


# Arrows, math operators, check marks, sub/superscripts: Noto Sans and the Arabic fonts lack most of them and Pango
# does not fall back by itself inside Manim (they came out as empty boxes), so these runs get a symbol font.
_SYMBOL_RE = _re.compile(r"[\u2070-\u209f\u2100-\u2bff\u27c0-\u27ff\u2900-\u2aff]+")
# Arabic-script fonts also lack the Latin-1 superscripts (n² came out as a box on Arabic screens).
_SYMBOL_RE_RTL = _re.compile(r"[\u00b2\u00b3\u00b9\u2070-\u209f\u2100-\u2bff\u27c0-\u27ff\u2900-\u2aff]+")
_SYMBOL_FONTS = ["Segoe UI Symbol", "DejaVu Sans", "Noto Sans Symbols 2", "Noto Sans Math", "Cambria Math",
                 "Apple Symbols"]


@lru_cache(maxsize=None)
def symbol_font() -> str | None:
    installed = _installed_fonts()
    return next((f for f in _SYMBOL_FONTS if f in installed), None)


def _with_symbol_spans(escaped: str) -> str:
    """Wrap symbol runs of already-escaped markup in a span with the symbol font."""
    f = symbol_font()
    if not f:
        return escaped
    return (_SYMBOL_RE_RTL if IS_RTL else _SYMBOL_RE).sub(lambda m: f'<span font_family="{f}">{m.group(0)}</span>', escaped)


def _one_line(text: str, common: dict, kwargs: dict):
    global _ARABIC_RE
    if _ARABIC_RE is None:
        import re

        _ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
    if (_SYMBOL_RE_RTL if IS_RTL else _SYMBOL_RE).search(text) and symbol_font() \
            and not (IS_RTL and _ARABIC_RE.search(text)):
        from xml.sax.saxutils import escape

        from manim import MarkupText

        t = MarkupText(_with_symbol_spans(escape(text)), **common, **kwargs)
        if t.submobjects:
            return t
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
        t = MarkupText(_with_symbol_spans(escape("⁧" + body + "⁩")), **common, **kwargs)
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


def _say(msg: str) -> None:
    import sys

    print(f"[axv] {msg}", file=sys.stderr)


def system_voice_id() -> str | None:
    """Offline voice for the narration language (svlib.video.pick_voice), or None."""
    try:
        from svlib.video import pick_voice
    except Exception:
        return None
    v = os.environ.get("AXV_VOICE")
    voice, _ = pick_voice("system", NARRATION_LANG, v if v and ":" in v else None)
    return voice


@lru_cache(maxsize=None)
def tts_engine() -> str:
    """AXV_TTS: system (default, offline), none (silent), edge (online) or gemini (online, needs GEMINI_API_KEY).

    Online engines are used only when asked for. A language the engine cannot speak (no Edge or Gemini voice for
    Sorani or Kurmanji) falls back to an offline voice, and without one to a silent track."""
    engine = os.environ.get("AXV_TTS", "system").lower()
    if engine == "gemini":
        from gemini_tts_service import api_key

        if not api_key():
            _say("AXV_TTS=gemini but GEMINI_API_KEY is not set; using this computer's voices.")
            engine = "system"
        elif NARRATION_LANG not in ("en", "ar", "tr"):
            _say(f"Gemini voices are not set up for '{NARRATION_LANG}'; using this computer's voices.")
            engine = "system"
    if engine == "edge" and NARRATION_LANG not in _VOICES and not os.environ.get("AXV_VOICE"):
        _say(f"no Edge voice for '{NARRATION_LANG}'; using this computer's voices.")
        engine = "system"
    if engine == "system" and not system_voice_id():
        _say(f"no offline voice for '{NARRATION_LANG}' on this computer; the video is silent (captions only).")
        engine = "none"
    return engine if engine in ("edge", "gemini", "system", "none") else "none"


def setup_voice(scene) -> None:
    """Attach the speech service (edge-tts or Gemini TTS). Call first thing in construct()."""
    cache_dir = os.environ.get("AXV_CACHE_DIR")
    if cache_dir:
        # One cache per scene class: manim-voiceover rewrites cache.json on every line, so two
        # renders sharing one index (two at a time, or a render next to a dry run) corrupt it.
        from pathlib import Path

        cache_dir = str(Path(cache_dir) / type(scene).__name__)
        _repair_cache_index(Path(cache_dir) / "cache.json")
    engine = tts_engine()
    if engine in ("system", "none"):
        from sv_tts_service import SilentService, SystemTTSService

        scene.set_speech_service(SystemTTSService(voice=system_voice_id(), cache_dir=cache_dir) if engine == "system"
                                 else SilentService(cache_dir=cache_dir))
        return
    if engine == "gemini":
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
    "RTL_LANGS",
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
