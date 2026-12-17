"""Heuristic source classification with reasons. The user (or the ingestion agent) can override it."""
from __future__ import annotations

import math
import re

from . import SOURCE_TYPES

# Filename cues in English, Turkish, Arabic and Kurdish (Sorani in Arabic script, Kurmanji in Latin script).
NAME_CUES = {
    "LECTURE": r"lecture|lec\d|slides?|week\s?\d|wk\d|ders\s?\d|ders\b|sunum|hafta|محاضر|شرائح|الأسبوع|وانە|سلاید|هەفتە|wane|hefte",
    "PROFESSOR_NOTES": r"notes?|handout|hand-out|lecture[-_ ]notes|course[-_ ]notes|ders[-_ ]not|notlar|مذكر|ملزم|ملاحظات|تێبینی|مولازمە|têbînî|notên",
    "TEXTBOOK": r"textbook|book|chapter|ch\d+|edition|\bed\b|kitap|bölüm|كتاب|الفصل|کتێب|بەش|pirtûk|beş",
    "ACADEMIC_REFERENCE": r"paper|article|journal|proceedings|arxiv|doi|reference|makale|bildiri|بحث|ورقة|مجلة|توێژینەوە|گۆڤار|lêkolîn|kovar",
    "PAST_EXAM": r"exam|midterm|final|quiz|test|past[-_ ]paper|vize|sınav|sinav|bütünleme|ara[-_ ]sınav|امتحان|اختبار|نموذج[-_ ]أسئلة|تاقیکردنەوە|ئەزموون|azmûn|ezmûn|îmtîhan",
    "SUPPLEMENTARY_MATERIAL": r"lab|assignment|homework|hw\d|exercise|worksheet|tutorial|ödev|uygulama|تمارين|واجب|ڕاهێنان|ئەرک|erk|wezîfe",
}

CONTENT_CUES = {
    "TEXTBOOK": [r"\bISBN\b", r"\bedition\b", r"all rights reserved", r"\bpreface\b", r"\bexercises\b",
                 r"\bchapter \d+\b", r"baskı", r"önsöz", r"الطبعة", r"جميع الحقوق محفوظة", r"تمارين", r"چاپی", r"ڕاهێنانەکان", r"çap"],
    "ACADEMIC_REFERENCE": [r"\babstract\b", r"\bdoi\b", r"\bet al\.", r"\breferences\b", r"\bproceedings\b",
                           r"\bjournal\b", r"\barxiv\b", r"özet", r"kaynakça", r"المستخلص", r"المراجع", r"پوختە", r"سەرچاوەکان", r"kurte", r"çavkanî"],
    "PAST_EXAM": [r"\bquestion \d+", r"\bq\d+[.)]", r"\(\d+\s*(marks?|points?|pts)\)", r"\bmarks?\b", r"time allowed",
                  r"answer (all|any)", r"\bsoru \d+", r"\bpuan\b", r"sınav süresi", r"السؤال", r"درجة|درجات", r"أجب عن", r"پرسیاری", r"نمرە", r"وەڵامی", r"pirsa \d+", r"xal"],
    "PROFESSOR_NOTES": [r"\bnote:", r"\bremember\b", r"\bin this course\b", r"\bfor the exam\b", r"\bwe will\b",
                        r"\bbu derste\b", r"\bdikkat\b", r"في هذا المقرر", r"ملاحظة", r"تێبینی", r"لەم کۆرسەدا", r"têbînî"],
    "LECTURE": [r"\blecture \d+", r"\boutline\b", r"\btoday\b", r"\bweek \d+", r"\bders \d+", r"bugün",
                r"المحاضرة", r"اليوم", r"وانەی", r"ئەمڕۆ", r"wane \d+", r"îro"],
    "SUPPLEMENTARY_MATERIAL": [r"\blab\b", r"\bassignment\b", r"\bdue date\b", r"\bsubmit\b", r"ödev", r"teslim", r"ئەرکی", r"erka"],
}


def classify(filename: str, extracted: dict) -> dict:
    scores = {t: 0.0 for t in SOURCE_TYPES}
    reasons: dict[str, list[str]] = {t: [] for t in SOURCE_TYPES}
    name = filename.lower()
    for t, pat in NAME_CUES.items():
        if re.search(pat, name, re.I):
            scores[t] += 3
            reasons[t].append(f"file name matches '{t.lower()}' cues")

    fmt = extracted.get("format")
    meta = extracted.get("metadata", {})
    units = extracted.get("units", [])
    family = meta.get("family", "")

    def cue(t: str, w: float, why: str) -> None:
        scores[t] += w
        reasons[t].append(why)

    if fmt == "pptx" or family == "presentation":
        cue("LECTURE", 4, "presentation slides")
    elif family == "transcript":
        cue("LECTURE", 2, "recorded or captioned talk")
    elif fmt == "ebook":
        cue("TEXTBOOK", 2, "e-book")
    elif fmt == "email":
        cue("PROFESSOR_NOTES", 1, "e-mail (often a course announcement)")
    elif family in ("code", "spreadsheet"):
        cue("SUPPLEMENTARY_MATERIAL", 1, f"{family} file")
    if meta.get("pages") is not None:
        pages = meta.get("pages", 0)
        if meta.get("landscape_share", 0) >= 0.6 and meta.get("avg_chars_per_page", 9999) < 1200:
            scores["LECTURE"] += 3
            reasons["LECTURE"].append("landscape pages with little text per page (exported slides)")
        if re.search(r"powerpoint|keynote|impress|beamer", (meta.get("creator", "") + " " + meta.get("producer", "")), re.I):
            scores["LECTURE"] += 2
            reasons["LECTURE"].append("created by presentation software")
        if pages >= 120:
            scores["TEXTBOOK"] += 3
            reasons["TEXTBOOK"].append(f"long document ({pages} pages)")
        elif 6 <= pages <= 40 and meta.get("avg_chars_per_page", 0) > 2500:
            scores["ACADEMIC_REFERENCE"] += 1
            reasons["ACADEMIC_REFERENCE"].append("dense mid-length document")
    if fmt in ("docx", "doc", "odt", "rtf", "pages"):
        cue("PROFESSOR_NOTES", 1, "word-processor document (often a handout)")

    sample = "\n".join(u.get("text", "") for u in units[:12])[:40000]
    for t, pats in CONTENT_CUES.items():
        hits = [p for p in pats if re.search(p, sample, re.I)]
        if hits:
            scores[t] += min(len(hits), 4) * 1.0
            reasons[t].append("content cues: " + ", ".join(_readable(h) for h in hits[:4]))

    best = max(scores, key=lambda t: scores[t])
    total = sum(scores.values())
    if scores[best] == 0:
        best, conf = "SUPPLEMENTARY_MATERIAL", 0.2
        reasons[best].append("no cues found; please confirm the type")
    else:
        # Strength of evidence (saturating) times how clearly it beats the other types.
        conf = round(min(0.95, (1 - math.exp(-scores[best] / 4)) * (scores[best] / total) + 0.1), 2)
    return {"type": best, "confidence": conf, "reasons": reasons[best],
            "scores": {k: v for k, v in scores.items() if v}, "method": "heuristic"}


def _readable(pattern: str) -> str:
    s = re.sub(r"\\[bds]\+?|\\\.", " ", pattern)
    s = re.sub(r"[()?+*\[\]|^$\\]", " ", s)
    return re.sub(r"\s+", " ", s).strip()
