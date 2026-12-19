"""Built-in video maker: storyboard plans -> MP4 explainer videos, offline.

A plan is the arXivisual storyboard shape (`<course>/<lang>/plans/<n>.json`: title, beats with narration and
on-screen text/math). Each beat becomes a 1920x1080 slide drawn with PyMuPDF (so Arabic, Sorani and Turkish text is
shaped correctly without extra fonts or LaTeX); on-screen items appear one by one; the narration is shown as a caption
bar and written as WebVTT. ffmpeg joins the slides into `<course>/<lang>/videos/scene_<n>.mp4`.

Narration (`tts`):
  none    silent video with burned-in captions (default; nothing leaves the computer)
  system  the computer's own offline voices: Windows System.Speech, macOS `say`, or espeak-ng
  edge    Microsoft Edge online voices (edge-tts): sends the narration text to Microsoft; ask the user first
No engine has a Kurdish (Sorani) voice, and only espeak-ng has Kurmanji: such plans fall back to captions only.

Manim videos (the arxivisual pipeline) land in the same folder; existing videos are kept unless overwrite=True.
"""
from __future__ import annotations

import html
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import LANGS, RTL_LANGS
from .evidence import Course, verify_citation
from .textutil import load_json

W, H = 960, 540                  # slide size in points; rendered at 144 dpi -> 1920x1080
DPI = 144
FPS = 30
FADE = 0.3

EDGE_VOICES = {"en": "en-US-AndrewNeural", "ar": "ar-SA-HamedNeural", "tr": "tr-TR-AhmetNeural"}
ESPEAK_CODES = {"en": "en", "ar": "ar", "tr": "tr", "kmr": "ku"}
SAY_LOCALES = {"en": "en_", "ar": "ar_", "tr": "tr_"}
SAPI_CULTURES = {"en": "en", "ar": "ar", "tr": "tr"}

SOURCES_LABEL = {"en": "Sources", "ar": "المصادر", "tr": "Kaynaklar", "ckb": "سەرچاوەکان", "kmr": "Çavkanî"}

# ----------------------------------------------------------------------------- LaTeX -> readable text

_GREEK = {n: c for n, c in zip(
    "alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi rho sigma tau "
    "upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split(),
    "αβγδεεζηθϑικλμνξπρστυφφχψωΓΔΘΛΞΠΣΦΨΩ")}
_SYMBOLS = {
    "cdot": "·", "times": "×", "div": "÷", "pm": "±", "mp": "∓", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥",
    "neq": "≠", "ne": "≠", "approx": "≈", "equiv": "≡", "sim": "∼", "propto": "∝", "infty": "∞", "partial": "∂",
    "nabla": "∇", "sum": "∑", "prod": "∏", "int": "∫", "oint": "∮", "to": "→", "rightarrow": "→", "leftarrow": "←",
    "Rightarrow": "⇒", "Leftarrow": "⇐", "leftrightarrow": "↔", "Leftrightarrow": "⇔", "mapsto": "↦", "in": "∈",
    "notin": "∉", "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "cup": "∪", "cap": "∩", "emptyset": "∅",
    "forall": "∀", "exists": "∃", "neg": "¬", "land": "∧", "lor": "∨", "oplus": "⊕", "otimes": "⊗", "circ": "∘",
    "ldots": "…", "cdots": "⋯", "dots": "…", "log": "log", "ln": "ln", "exp": "exp", "sin": "sin", "cos": "cos",
    "tan": "tan", "max": "max", "min": "min", "arg": "arg", "lim": "lim", "det": "det", "mid": "|", "vert": "|",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "top": "ᵀ",
    "quad": "  ", "qquad": "    ", "%": "%", "{": "{", "}": "}", "_": "_", "&": "&", "#": "#",
}
_SUP = str.maketrans("0123456789+-=()niTk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵀᵏ")
_SUB = str.maketrans("0123456789+-=()aeoxijkmnt", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓᵢⱼₖₘₙₜ")


def _group(s: str, i: int) -> tuple[str, int]:
    """Return the {...} group (or single token) starting at s[i], and the index after it."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        return "", i
    if s[i] == "{":
        depth, j = 0, i
        while j < len(s):
            depth += {"{": 1, "}": -1}.get(s[j], 0)
            if depth == 0:
                return s[i + 1:j], j + 1
            j += 1
        return s[i + 1:], len(s)
    if s[i] == "\\":
        m = re.match(r"\\([A-Za-z]+|.)", s[i:])
        return m.group(0), i + len(m.group(0))
    return s[i], i + 1


def _wrap(t: str) -> str:
    return t if re.fullmatch(r"[\w.ᵀ⁰-⁹′]+", t) else f"({t})"


def latex_to_text(s: str) -> str:
    """Turn common LaTeX into readable Unicode (no LaTeX install needed). Unknown commands keep their name."""
    out, i = [], 0
    s = s.replace("\\left", "").replace("\\right", "").replace("\\displaystyle", "")
    while i < len(s):
        c = s[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", s[i:])
            name = m.group(1)
            i += len(m.group(0))
            if name in ("frac", "dfrac", "tfrac"):
                a, i = _group(s, i)
                b, i = _group(s, i)
                out.append(f"{_wrap(latex_to_text(a))}/{_wrap(latex_to_text(b))}")
            elif name == "sqrt":
                a, i = _group(s, i)
                out.append(f"√{_wrap(latex_to_text(a))}")
            elif name in ("text", "mathrm", "mathbf", "mathit", "mathcal", "mathbb", "operatorname", "textbf", "boldsymbol",
                          "mathsf", "mathtt", "hat", "bar", "vec", "tilde", "overline", "underline"):
                a, i = _group(s, i)
                inner = latex_to_text(a)
                out.append(inner + {"hat": "̂", "bar": "̄", "vec": "⃗", "tilde": "̃",
                                    "overline": "̅"}.get(name, ""))
            elif name in (",", ";", ":", "!", " "):
                out.append(" " if name != "!" else "")
            elif name == "\\":
                out.append("  ")
            elif name in _GREEK:
                out.append(_GREEK[name])
            elif name in _SYMBOLS:
                out.append(_SYMBOLS[name])
            else:
                out.append(name)
        elif c in "^_":
            a, i = _group(s, i + 1)
            t = latex_to_text(a)
            table = _SUP if c == "^" else _SUB
            conv = t.translate(table)
            if all(ch != orig or ch in "ᵀ′" for ch, orig in zip(conv, t)) or t in ("′", "ᵀ"):
                out.append(conv)
            else:
                out.append(f"{c}{_wrap(t)}" if len(t) > 1 else f"{c}{t}")
        elif c in "{}":
            i += 1
        elif c == "&":
            i += 1
        else:
            out.append(c)
            i += 1
    text = "".join(out)
    text = re.sub(r"\s*([=<>≤≥≠≈→+×·])\s*", r" \1 ", text)
    return re.sub(r"\s{2,}", " ", text).strip()


# ----------------------------------------------------------------------------- plan checks

# Beat layouts the Manim style draws (scripts/manim/sv_style.py); the slide engine uses on_screen instead.
LAYOUTS = ("title", "points", "steps", "card", "quiz", "answer", "versus", "formula", "code", "tree", "table", "sources")


def check_plan(plan, course: Course | None, topic_ids: set[str] | None) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for one storyboard plan."""
    errors, warns = [], []
    if not isinstance(plan, dict):
        return ["plan must be a JSON object"], []
    beats = plan.get("beats")
    if not isinstance(beats, list) or not beats:
        errors.append("plan has no beats")
        beats = []
    if len(beats) > 10:
        errors.append(f"{len(beats)} beats; keep a video to 3-8 beats")
    for k, b in enumerate(beats, 1):
        if not isinstance(b, dict):
            errors.append(f"beat {k} is not an object")
            continue
        if not isinstance(b.get("narration"), str) or not b["narration"].strip():
            errors.append(f"beat {k} has no narration")
        items = b.get("on_screen", [])
        if not isinstance(items, list):
            errors.append(f"beat {k}: on_screen must be a list")
            continue
        for it in items:
            if not isinstance(it, dict) or it.get("kind") not in ("text", "math", "shape", "code") or not isinstance(it.get("content"), str):
                errors.append(f"beat {k}: on_screen items are {{kind: text|math|shape|code, content: string}}")
                break
        if "layout" in b:
            if b["layout"] not in LAYOUTS:
                warns.append(f"beat {k}: unknown layout '{b['layout']}' (drawn as boxes); use one of {', '.join(LAYOUTS)}")
            elif not isinstance(b.get("data"), dict):
                errors.append(f"beat {k}: layout '{b['layout']}' needs a data object")
    if not isinstance(plan.get("title"), str) or not plan["title"].strip():
        errors.append("plan has no title")
    tid = plan.get("topic_id") or plan.get("section_id")
    if topic_ids is not None and tid and tid not in topic_ids:
        warns.append(f"topic_id '{tid}' is not in the topic map; the video will not appear under a topic")
    cits = plan.get("citations") or []
    if not cits:
        warns.append("plan has no citations; add {source_id, page, quote} for the facts the video states")
    elif course is not None:
        for c in cits:
            r = verify_citation(course, c)
            if not r["ok"]:
                errors.append(f"citation {c.get('source_id')} p.{c.get('page')}: {r.get('problem', 'quote not found')}")
    return errors, warns


# ----------------------------------------------------------------------------- slides

# Same look as the Manim style (scripts/manim/sv_style.py): black background, bold centred heading, each idea in an
# outlined box with a faint fill, one small palette.
PALETTE = [("#4FB3CC", "#0b2027"), ("#7BC062", "#13200d"), ("#E8792B", "#26150a"), ("#E8C547", "#241f0b"),
           ("#A08BE0", "#1a1626"), ("#E0574B", "#26100e")]

CSS = """
body{margin:0;color:#ffffff;font-family:sans-serif}
p{margin:0 0 14px 0}
p.h1{font-size:32px;font-weight:bold;margin:0 0 24px 0}
p.box{font-size:26px;padding:10px 18px;border:2px solid #4FB3CC;background-color:#0b2027}
p.lead{font-size:48px;font-weight:bold;margin:0 0 16px 0}
p.sub{font-size:26px;color:#A9AFB8}
p.math{font-size:32px;color:#E8C547;font-family:serif;border:2px solid #E8C547;background-color:#14120a;padding:12px}
p.cap{font-size:20px;color:#C9CED6;margin:0}
p.head{font-size:14px;color:#5F6670;margin:0}
p.src{font-size:15px;color:#A9AFB8;margin:0}
pre{font-size:19px;color:#CDEBC0;font-family:monospace;margin:0 0 14px 0;white-space:pre-wrap;
    border:2px solid #8A8F98;background-color:#0c0d0f;padding:12px}
"""


def _para(text: str, cls: str, lang: str, align: str = "start", style: str = "") -> str:
    rtl = lang in RTL_LANGS
    # MuPDF flips text-align inside dir="rtl" (left renders on the right), so "left" here means start-aligned.
    a = "center" if align == "center" else "left"
    return (f'<p class="{cls}" dir="{"rtl" if rtl else "ltr"}" lang="{lang}" style="text-align:{a};{style}">'
            f'{html.escape(text)}</p>')


def _code(text: str) -> str:
    return f'<pre dir="ltr">{html.escape(text)}</pre>'


def _math(text: str) -> str:
    return f'<p class="math" dir="ltr" style="text-align:center">⁦{html.escape(text)}⁩</p>'


def render_slide(out_png: Path, plan: dict, beat_no: int, beat_total: int, items: list[dict], lang: str,
                 caption: str | None, cap_lang: str, sources: list[str] | None = None) -> None:
    import pymupdf
    doc = pymupdf.open()
    pg = doc.new_page(width=W, height=H)
    pg.draw_rect(pg.rect, color=None, fill=(0, 0, 0))
    body = []
    texts = [it for it in items if it.get("kind") == "text"]
    boxes = 0
    for it in items:
        if it["kind"] == "math":
            body.append(_math(latex_to_text(it["content"])))
        elif it["kind"] == "code":
            body.append(_code(it["content"]))
        elif it["kind"] == "text":
            if beat_no == 1:
                body.append(_para(it["content"], "lead" if it is texts[0] else "sub", lang, "center"))
            elif it is texts[0] and len(texts) > 1:
                body.append(_para(it["content"], "h1", lang, "center"))
            else:
                line, fill = PALETTE[boxes % len(PALETTE)]
                boxes += 1
                body.append(_para(it["content"], "box", lang, style=f"border-color:{line};background-color:{fill}"))
    if sources:
        body.append(_para(f"{SOURCES_LABEL.get(lang, 'Sources')}: " + " · ".join(sources), "src", lang))
    bottom = H - 104 if caption else H - 30
    if body:
        area = pymupdf.Rect(90, 34, W - 90, bottom - 10)
        scratch = doc.new_page(width=W, height=H)          # measure first, then centre vertically
        spare, scale = scratch.insert_htmlbox(area, "".join(body), css=CSS)
        doc.delete_page(scratch.number)
        pg = doc[0]
        if scale >= 1 and spare > 0:
            area.y0 += spare / 2
        pg.insert_htmlbox(area, "".join(body), css=CSS)
    if caption:
        box = pymupdf.Rect(30, H - 98, W - 30, H - 20)
        pg.draw_rect(box, color=None, fill=(0.06, 0.07, 0.08), radius=0.12)
        pg.insert_htmlbox(box + (16, 8, -16, -6), _para(caption, "cap", cap_lang), css=CSS)
    # thin progress line
    done = W * beat_no / beat_total
    bar = pymupdf.Rect(W - done, H - 3, W, H) if lang in RTL_LANGS else pymupdf.Rect(0, H - 3, done, H)
    pg.draw_rect(bar, color=None, fill=(0.31, 0.70, 0.80))
    pg.get_pixmap(dpi=DPI).save(str(out_png))
    doc.close()


# ----------------------------------------------------------------------------- narration

def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, **kw)


def _sapi(lang: str, text_file: Path | None = None, out: Path | None = None, name: str = "") -> str | None:
    """Windows System.Speech. Finds a voice by name, else by language; speaks text_file into out when given.
    Returns the voice name, or None when there is no such voice."""
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$all=$s.GetInstalledVoices()|Where-Object{$_.Enabled};"
        "if($env:SV_TTS_NAME){$v=$all|Where-Object{$_.VoiceInfo.Name -eq $env:SV_TTS_NAME}|Select-Object -First 1}"
        "else{$v=$all|Where-Object{$_.VoiceInfo.Culture.Name -like ($env:SV_TTS_LANG+'*')}|Select-Object -First 1};"
        "if(-not $v){exit 3};"
        "if($env:SV_TTS_OUT){$s.SelectVoice($v.VoiceInfo.Name);$s.SetOutputToWaveFile($env:SV_TTS_OUT);"
        "$s.Speak([IO.File]::ReadAllText($env:SV_TTS_TEXT,[Text.Encoding]::UTF8));$s.Dispose()};"
        "[Console]::Out.Write($v.VoiceInfo.Name)")
    env = dict(os.environ, SV_TTS_LANG=SAPI_CULTURES.get(lang, lang), SV_TTS_NAME=name,
               SV_TTS_OUT=str(out or ""), SV_TTS_TEXT=str(text_file or ""))
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        return None
    r = _run([exe, "-NoProfile", "-NonInteractive", "-Command", script], env=env, timeout=300)
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def _say_voice(lang: str) -> str | None:
    r = _run(["say", "-v", "?"], timeout=30)
    for line in r.stdout.splitlines():
        m = re.match(r"^(.+?)\s+([a-z]{2}_[A-Z]{2})\s+#", line)
        if m and m.group(2).startswith(SAY_LOCALES[lang]):
            return m.group(1).strip()
    return None


def system_voice(lang: str) -> str | None:
    """Name of an offline voice for `lang`, or None."""
    if platform.system() == "Windows" and lang in SAPI_CULTURES:
        v = _sapi(lang)
        if v:
            return f"sapi:{v}"
    if platform.system() == "Darwin" and lang in SAY_LOCALES and shutil.which("say"):
        v = _say_voice(lang)
        if v:
            return f"say:{v}"
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if exe and lang in ESPEAK_CODES:
        r = _run([exe, "--voices"], timeout=30)
        if re.search(rf"\s{re.escape(ESPEAK_CODES[lang])}\s", r.stdout):
            return f"espeak:{ESPEAK_CODES[lang]}"
    return None


def edge_available() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except Exception:
        return False


def pick_voice(tts: str, lang: str, voice: str | None) -> tuple[str | None, str | None]:
    """Return (voice id, reason it is unavailable)."""
    if tts == "none":
        return None, None
    if tts == "edge":
        if not edge_available():
            return None, "edge-tts is not installed (pip install edge-tts)"
        v = voice or EDGE_VOICES.get(lang)
        return (f"edge:{v}", None) if v else (None, f"Edge has no {lang} voice")
    if tts == "system":
        if voice:
            return voice, None
        v = system_voice(lang)
        return (v, None) if v else (None, f"no offline {lang} voice on this computer")
    return None, f"unknown tts '{tts}'"


def speak(voice: str, text: str, out_dir: Path, stem: str) -> Path:
    """Synthesize `text` with a voice id from pick_voice. Returns the audio file."""
    engine, _, name = voice.partition(":")
    txt = out_dir / f"{stem}.txt"
    txt.write_text(text, encoding="utf-8")
    if engine == "edge":
        import asyncio

        import edge_tts
        out = out_dir / f"{stem}.mp3"
        comm = edge_tts.Communicate(text, name)
        if hasattr(comm, "save_sync"):
            comm.save_sync(str(out))
        else:
            asyncio.run(comm.save(str(out)))
    elif engine == "sapi":
        out = out_dir / f"{stem}.wav"
        if _sapi("", txt, out, name=name) is None:
            raise RuntimeError(f"Windows speech failed for voice {name}")
    elif engine == "say":
        out = out_dir / f"{stem}.aiff"
        r = _run(["say", "-v", name, "-o", str(out), "-f", str(txt)], timeout=300)
        if r.returncode:
            raise RuntimeError(r.stderr.strip() or "say failed")
    elif engine == "espeak":
        out = out_dir / f"{stem}.wav"
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        r = _run([exe, "-v", name, "-w", str(out), "-f", str(txt)], timeout=300)
        if r.returncode:
            raise RuntimeError(r.stderr.strip() or "espeak failed")
    else:
        raise RuntimeError(f"unknown voice '{voice}'")
    if not out.exists() or out.stat().st_size < 100:
        raise RuntimeError(f"no audio written for {stem}")
    return out


# ----------------------------------------------------------------------------- ffmpeg

def media_seconds(path: Path) -> float:
    probe = shutil.which("ffprobe")
    if probe:
        r = _run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], timeout=60)
        try:
            return float(r.stdout.strip())
        except ValueError:
            pass
    r = _run([shutil.which("ffmpeg"), "-i", str(path)], timeout=60)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    if not m:
        raise RuntimeError(f"cannot read the length of {path.name}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def _ffmpeg(args: list[str]) -> None:
    r = _run([shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", *args], timeout=900)
    if r.returncode:
        raise RuntimeError("ffmpeg: " + (r.stderr.strip().splitlines() or ["failed"])[-1])


def _vtt_time(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def silent_seconds(beat: dict) -> float:
    words = len(re.findall(r"\w+", beat.get("narration", "")))
    return max(3.0, min(20.0, max(float(beat.get("duration_seconds") or 0), words / 2.3 + 1.2)))


def render_plan(plan: dict, out_mp4: Path, lang: str, voice: str | None, burn_captions: bool = True,
                sources: list[str] | None = None) -> dict:
    """Render one plan. Returns {seconds, captions, beats}."""
    cap_lang = plan.get("narration_lang") or plan.get("lang") or lang
    beats = plan["beats"]
    with tempfile.TemporaryDirectory(prefix="sv-video-") as td:
        tmp = Path(td)
        segments, cues, t = [], [], 0.0
        for b_i, beat in enumerate(beats, 1):
            narration = beat["narration"].strip()
            audio = speak(voice, narration, tmp, f"b{b_i}") if voice else None
            dur = (media_seconds(audio) + 0.6) if audio else silent_seconds(beat)
            shown = [it for it in beat.get("on_screen", []) if it.get("kind") in ("text", "math", "code")]
            steps = max(1, len(shown)) if b_i > 1 else 1
            frames = []
            for k in range(1, steps + 1):
                png = tmp / f"b{b_i}_{k}.png"
                render_slide(png, plan, b_i, len(beats), shown if steps == 1 else shown[:k], lang,
                             narration if burn_captions else None, cap_lang,
                             sources if b_i == len(beats) else None)
                frames.append(png)
            # reveal items in the first 60% of the beat, then hold
            lst = tmp / f"b{b_i}.txt"
            per = (dur * 0.6 / steps) if steps > 1 else dur
            lines = []
            for k, png in enumerate(frames):
                d = per if k < len(frames) - 1 else dur - per * (len(frames) - 1)
                lines += [f"file '{png.as_posix()}'", f"duration {d:.3f}"]
            lines.append(f"file '{frames[-1].as_posix()}'")
            lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
            seg = tmp / f"seg{b_i}.mp4"
            vf = (f"[0:v]fps={FPS},scale=1920:1080,format=yuv420p,fade=t=in:st=0:d={FADE},"
                  f"fade=t=out:st={max(0.0, dur - FADE):.3f}:d={FADE}[v]")
            a_in = ["-i", str(audio)] if audio else ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
            _ffmpeg(["-f", "concat", "-safe", "0", "-i", str(lst), *a_in, "-filter_complex",
                     vf + f";[1:a]aresample=44100,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f}[a]",
                     "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                     "-crf", "23", "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", str(seg)])
            segments.append(seg)
            cues.append((t, t + dur, narration))
            t += dur
        joined = tmp / "all.txt"
        joined.write_text("".join(f"file '{s.as_posix()}'\n" for s in segments), encoding="utf-8")
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        _ffmpeg(["-f", "concat", "-safe", "0", "-i", str(joined), "-c", "copy", "-movflags", "+faststart", str(out_mp4)])
    vtt = out_mp4.with_suffix(".vtt")
    vtt.write_text("WEBVTT\n\n" + "\n".join(f"{i}\n{_vtt_time(a)} --> {_vtt_time(b)}\n{txt}\n"
                                            for i, (a, b, txt) in enumerate(cues, 1)), encoding="utf-8")
    return {"seconds": round(t, 1), "captions": vtt.name, "captions_lang": cap_lang, "beats": len(beats)}


# ----------------------------------------------------------------------------- course entry point

def tools_missing() -> str | None:
    if not shutil.which("ffmpeg"):
        return "ffmpeg is not installed (Windows: winget install Gyan.FFmpeg; macOS: brew install ffmpeg)"
    try:
        import pymupdf  # noqa: F401
    except Exception:
        return "PyMuPDF is not installed (pip install pymupdf)"
    return None


def source_labels(course: Course, citations: list[dict], n: int = 3) -> list[str]:
    """'lecture3.pdf · Page 2', 'slides.pptx · Slide 4', 'talk.mp3 · 00:01:20' for the closing slide."""
    out = []
    for c in citations or []:
        sid = c.get("source_id")
        fn = course.sources.get(sid, {}).get("filename", sid)
        u = course.unit(sid, c.get("page")) if isinstance(c.get("page"), int) else None
        label = f"{fn} · {u['label'] if u else c.get('page')}"
        if label not in out:
            out.append(label)
    return out[:n]


def render_any(engine: str, plan: dict, out: Path, lang: str, tts: str, voice_id: str | None, voice_arg: str | None,
               burn_captions: bool, sources: list[str] | None, python: str | None = None, quality: str = "m") -> dict:
    """Render one plan with the slide engine or, for engine 'manim', animated in the Studyvisual Manim style."""
    if engine == "manim":
        from .manimrun import render_plan_manim
        return render_plan_manim(plan, out, lang, tts, voice_arg, sources, python, quality, burn_captions,
                                 sources_heading=SOURCES_LABEL.get(lang, "Sources"))
    return dict(render_plan(plan, out, lang, voice_id, burn_captions, sources), engine="slides")


def resolve_engine(engine: str, python: str | None = None) -> tuple[str, str | None]:
    """auto -> manim when Manim is installed for `python` (or SV_MANIM_PYTHON), else slides. Returns (engine, note)."""
    if engine != "auto":
        return engine, None
    from .manimrun import manim_python
    exe, problem = manim_python(python)
    if problem:
        return "slides", "Manim is not installed, so the videos are slides (install Manim for animated videos)"
    return "manim", None


def make_videos(course_dir: Path, lang: str, tts: str = "none", voice: str | None = None, only: list[int] | None = None,
                overwrite: bool = False, burn_captions: bool = True, engine: str = "slides", python: str | None = None,
                quality: str = "m") -> dict:
    missing = tools_missing()
    if missing:
        return {"ok": False, "error": missing}
    course = Course(course_dir)
    pdir = course.root / lang / "plans"
    plans = sorted(pdir.glob("*.json"), key=lambda p: int(p.stem) if p.stem.isdigit() else 10**9) if pdir.exists() else []
    plans = [p for p in plans if p.stem.isdigit() and (not only or int(p.stem) in only)]
    if not plans:
        return {"ok": False, "error": f"no storyboard plans in {pdir} (write {lang}/plans/<n>.json first)"}
    tm = load_json(course.root / "analysis" / "topic-map.json", default={})
    topic_ids = None
    if isinstance(tm, dict) and tm.get("topics"):
        topic_ids = set()

        def walk(ts):
            for x in ts or []:
                if isinstance(x, dict):
                    topic_ids.add(x.get("id"))
                    walk(x.get("subtopics") or x.get("children"))
        walk(tm.get("topics"))
    results, failed, voices = [], 0, {}
    for p in plans:
        n = int(p.stem)
        out = course.root / lang / "videos" / f"scene_{n}.mp4"
        entry = {"n": n, "plan": f"{lang}/plans/{p.name}", "video": f"{lang}/videos/{out.name}", "warnings": []}
        if out.exists() and not overwrite:
            entry.update(status="kept", note="a video already exists (Manim or earlier run); pass --overwrite to replace it")
            results.append(entry)
            continue
        try:
            plan = load_json(p, strict=True)
        except Exception as e:
            entry.update(status="error", errors=[str(e)])
            results.append(entry)
            failed += 1
            continue
        errors, warns = check_plan(plan, course, topic_ids)
        entry["warnings"] += warns
        if errors:
            entry.update(status="error", errors=errors)
            results.append(entry)
            failed += 1
            continue
        nlang = plan.get("narration_lang") or plan.get("lang") or lang
        if (tts, nlang) not in voices:
            voices[(tts, nlang)] = pick_voice(tts, nlang, voice)
        v, why = voices[(tts, nlang)]
        if tts != "none" and not v and engine != "manim":
            entry["warnings"].append(f"{why}: captions only")
        scene = course.root / lang / "scenes" / f"scene_{n}.py"
        if engine == "manim" and scene.exists():        # a hand-written scene (sv-manim-generator) wins
            from .manimrun import render_scenes
            r = render_scenes(course.root, lang, tts=tts, voice=voice, only=[n], overwrite=True, python=python,
                              quality=quality)
            done = (r.get("videos") or [{}])[0]
            ok = r.get("ok") and done.get("status") == "made"
            entry.update(status="made" if ok else "error", engine="manim-scene",
                         **({} if ok else {"errors": [str(done.get("error") or done.get("issues") or r.get("error"))]}))
            failed += 0 if ok else 1
            results.append(entry)
            continue
        try:
            info = render_any(engine, plan, out, lang, tts, v, voice, burn_captions,
                              source_labels(course, plan.get("citations")) or None, python, quality)
        except Exception as e:
            entry.update(status="error", errors=[str(e)])
            results.append(entry)
            failed += 1
            continue
        entry.update(status="made", narration=(v or "none (captions)") if engine != "manim" else info.get("tts"), **info)
        results.append(entry)
    return {"ok": failed == 0, "lang": lang, "tts": tts, "engine": engine, "videos": results,
            "made": sum(r["status"] == "made" for r in results), "failed": failed}


__all__ = ["latex_to_text", "check_plan", "render_plan", "render_any", "resolve_engine", "make_videos", "pick_voice", "system_voice", "speak",
           "source_labels", "tools_missing", "LANGS"]
