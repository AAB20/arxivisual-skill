"""Text normalization, language detection, tokenizing and similarity helpers (en / ar / tr / ckb / kmr)."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
_AR_PRES = re.compile(r"[ﭐ-﷿ﹰ-﻿]")
_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")  # harakat + tatweel
# Letters only Kurdish Sorani uses (ڕ ڵ ێ ۆ ە ڤ), and Kurmanji's Latin letters that Turkish lacks.
SORANI = re.compile(r"[ڕڵێۆەڤ]")
KURMANJI = re.compile(r"[êîûÊÎÛ]")
ARABIC = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-zÀ-ɏ]")
WORD = re.compile(r"[^\W_]+", re.U)

STOPWORDS = set("""
a an the of and or to in on for with by from as at is are was were be been being this that these those it its
into than then there their which who whom whose what when where why how can could may might must shall should will
would do does did not no yes if else also such each any all some more most other we you they he she i our your
his her them us one two using used use between both however thus hence therefore e g i e etc via per vs
bir ve ile bu şu o da de için gibi olan olarak veya ya ise her çok daha en ne ki mi mu mı mü değil var yok
olan olur olması kadar sonra önce göre ama fakat ancak hem bunu bunun buna şey
في من على إلى عن مع هو هي هذا هذه ذلك تلك التي الذي الذين أن إن كان كانت يكون لا لم لن ما ثم أو و أي كل بعض
عند بين حتى قد ف ب ل ك هل غير ضمن أيضا
و لە بە بۆ کە ئەم ئەو ئەمە ئەوە یان لەگەڵ هەر هەموو یەک دوو تر زۆر بەڵام چونکە کاتێک دەبێت دەکات هەیە نییە
لەسەر لێرەدا بەپێی وەک ئەگەر
û ji li bi ku ev ew an jî de di da ra re yê ya yên wê wî ne na heye tune her hemû yek du pir lê
çimkî gava dema eger wek tê dibe dike bo ber bin
""".split())


def clean_text(s: str) -> str:
    """Undo PDF artefacts: ligatures, soft hyphens, Arabic presentation forms, odd spaces."""
    for k, v in _LIGATURES.items():
        s = s.replace(k, v)
    # Soft hyphen: a line-break hyphenation at a line end, but some PDF writers use it for every hyphen.
    s = re.sub(r"\u00ad\s*\n\s*", "", s).replace("\u00ad", "-")
    if _AR_PRES.search(s):
        s = _AR_PRES.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)), s)
    return s.replace(" ", " ").replace("‏", "").replace("‎", "")


def lower_tr(s: str) -> str:
    """Lowercase that keeps Turkish dotted/dotless i sane (İ -> i, I -> ı is NOT applied: mixed docs)."""
    return s.replace("İ", "i").lower().replace("i̇", "i")


def norm_match(s: str) -> str:
    """Normalization used to compare a quote with page text: robust to PDF noise."""
    s = clean_text(unicodedata.normalize("NFKC", s or ""))
    s = _AR_DIACRITICS.sub("", s)
    s = re.sub(r"[أإآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه")
    # Arabic/Persian/Kurdish letter variants: the same letter is encoded differently by different PDF writers.
    s = s.replace("ی", "ي").replace("ک", "ك").replace("ە", "ه").replace("ھ", "ه").replace("\u200c", "")
    s = lower_tr(s)
    s = re.sub(r"[‘’‚‛`´]", "'", s)
    s = re.sub(r"[“”„«»]", '"', s)
    s = re.sub(r"[‐-―−]", "-", s)
    s = re.sub(r"(\w)-\s+(\w)", r"\1\2", s)  # line-break hyphenation
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str, drop_stop: bool = True) -> list[str]:
    toks = WORD.findall(norm_match(s))
    if drop_stop:
        toks = [t for t in toks if t not in STOPWORDS and len(t) > 1]
    return toks


def shingles(s: str, k: int = 3) -> set[tuple[str, ...]]:
    t = tokens(s)
    return {tuple(t[i:i + k]) for i in range(max(len(t) - k + 1, 0))}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def token_overlap(a: str, b: str) -> float:
    """Share of a's content tokens found in b."""
    ta, tb = tokens(a), set(tokens(b))
    if not ta:
        return 0.0
    return sum(1 for t in ta if t in tb) / len(ta)


def detect_language(text: str) -> str:
    """en | ar | tr | ckb | kmr by script share and letters specific to each language.
    Arabic script: Sorani Kurdish when its own letters (ڕ ڵ ێ ۆ ە) are frequent, else Arabic.
    Latin script: Turkish when ğ/ı are frequent; Kurmanji Kurdish when ê/î/û are frequent and ğ/ı are not."""
    ar = len(ARABIC.findall(text))
    lat = len(LATIN.findall(text))
    if ar + lat == 0:
        return "und"
    if ar > 0.3 * (ar + lat):
        return "ckb" if len(SORANI.findall(text)) > 0.02 * ar else "ar"
    tr_only = len(re.findall(r"[ğıĞİ]", text))
    kmr = len(KURMANJI.findall(text))
    if lat and kmr > 0.01 * lat and tr_only <= 0.002 * lat:
        return "kmr"
    tr = tr_only + len(re.findall(r"[şŞ]", text))
    return "tr" if lat and tr > 0.004 * lat else "en"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slug(s: str, fallback: str = "course") -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()[:60]
    return s or fallback


_CTRL_TO_LATEX = re.compile(r"[\x08\x0c\t\r](?=[a-zA-Z])")
_CTRL_NAMES = {"\x08": "\\b", "\x0c": "\\f", "\t": "\\t", "\r": "\\r"}


def _fix_latex(obj):
    if isinstance(obj, str):
        return _CTRL_TO_LATEX.sub(lambda m: _CTRL_NAMES[m.group(0)], obj)
    if isinstance(obj, list):
        return [_fix_latex(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _fix_latex(v) for k, v in obj.items()}
    return obj


class JsonLoadError(ValueError):
    pass


def load_json(path: Path, default=None, strict: bool = True):
    """Strict JSON load. With strict=False, also repairs single-backslash LaTeX (reported, not silent)."""
    path = Path(path)
    if not path.exists():
        if default is not None:
            return default
        raise JsonLoadError(f"{path} does not exist")
    raw = path.read_text(encoding="utf-8-sig")
    try:
        return _fix_latex(json.loads(raw))
    except json.JSONDecodeError as e:
        if strict:
            raise JsonLoadError(f"{path}: invalid JSON at line {e.lineno} col {e.colno}: {e.msg}") from e
        repaired = re.sub(r'\\(?!["\\/]|u[0-9a-fA-F]{4}|n(?![a-z]))', r"\\\\", raw)
        return _fix_latex(json.loads(repaired))


def dump_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def utf8_stdio() -> None:
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
