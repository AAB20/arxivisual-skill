"""Deterministic cross-source analysis. It only finds *candidates*; the reconciliation agent judges them.

Outputs analysis/source-comparison.json with:
- key terms per source and a coverage matrix (which source mentions which term, on which pages),
- definition candidates (pattern-matched sentences, en/ar/tr),
- candidate conflicts: one term defined in 2+ sources with low wording overlap (never auto-resolved),
- near-duplicate passages across sources,
- formula candidates, with a `damaged` flag for broken extraction,
- code snippets,
- coverage gaps: taught but not in the textbook, textbook-only, tested-in-past-exam.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from . import SCHEMA_VERSION
from .evidence import Course
from .textutil import STOPWORDS, jaccard, lower_tr, norm_match, shingles, tokens

# "X is defined as Y", "X refers to Y", "X: the ..." and the ar/tr equivalents.
DEF_PATTERNS = [
    re.compile(r"(?P<term>[A-Z][\w\- ]{2,60}?)\s+(?:is|are)\s+(?:defined as|called|known as)\s+(?P<def>[^.]{10,300}\.)"),
    re.compile(r"(?P<term>[A-Z]?[\w\- ]{2,60}?)\s+(?:refers to|is a|is an|is the|means)\s+(?P<def>[^.]{10,300}\.)"),
    re.compile(r"(?:^|\n)\s*(?:Definition|Def\.|Tanım)\s*(?:\d+(?:\.\d+)*)?\s*[:.(]\s*(?P<def>(?P<term>[^,:.\n]{2,60}?)\s+(?:is|are|olarak)[^.\n]{10,300}\.)", re.I),
    re.compile(r"(?P<term>[\wçğıöşüÇĞİÖŞÜ\- ]{2,60}?),?\s+(?P<def>[^.]{10,300}?\s(?:olarak tanımlanır|denir|adı verilir|anlamına gelir)\.)"),
    re.compile(r"(?P<term>[؀-ۿ ]{2,50}?)\s+(?:هو|هي|هو عبارة عن|هي عبارة عن|يُعرَّف بأنه|تُعرَّف بأنها|يعرف بأنه|تعرف بأنها)\s+(?P<def>[^.\n]{10,300}[.\n])"),
]
FORMULA_HINT = re.compile(r"[=≈≤≥∑∫√∂∆πλμσθ∞→±×÷]|\b(?:log|exp|sin|cos|lim|max|min|argmax)\b|\^|_\{")
CODE_HINT = re.compile(r"(?:^\s*(?:def |class |for\s*\(|for \w+ in |while\s*\(|if\s*\(|#include|import |public |int |void |return\b|print\(|printf\(|System\.out|console\.log|SELECT |CREATE TABLE))|[;{}]\s*$", re.M)


def key_terms(text: str, top: int = 60) -> list[tuple[str, float]]:
    """Unigrams/bigrams/trigrams ranked by frequency, preferring multi-word terms."""
    toks = tokens(text)
    counts: Counter = Counter()
    for n in (1, 2, 3):
        for i in range(len(toks) - n + 1):
            gram = toks[i:i + n]
            if any(len(t) < 3 or t.isdigit() for t in gram):
                continue
            counts[" ".join(gram)] += 1
    scored = []
    for term, c in counts.items():
        n = term.count(" ") + 1
        if c < (2 if n > 1 else 3) or len(set(gram_t := term.split())) < len(gram_t):
            continue
        scored.append((term, c * (1.0 + 0.6 * (n - 1))))
    scored.sort(key=lambda x: -x[1])
    # Drop unigrams fully covered by a kept bigram with similar count.
    kept: list[tuple[str, float]] = []
    for term, s in scored:
        if any(term in k and s <= ks * 1.2 for k, ks in kept if k != term):
            continue
        kept.append((term, s))
        if len(kept) >= top:
            break
    return kept


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?؟])\s+|\n{2,}", text) if s.strip()]


def definitions(course: Course) -> list[dict]:
    out, seen = [], set()
    for sid, s in course.sources.items():
        for u in course.extracted(sid)["units"]:
            text = u["text"]
            for pat in DEF_PATTERNS:
                for m in pat.finditer(text):
                    term = re.sub(r"^(?:the|a|an|bir)\s+", "", m.group("term").strip(), flags=re.I).strip(" ,:-")
                    if not (2 <= len(term) <= 60) or len(term.split()) > 6:
                        continue
                    if lower_tr(term) in STOPWORDS:
                        continue
                    full = m.group(0).strip()
                    key = (sid, u["page"], norm_match(term))
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append({"term": term, "term_key": norm_match(term), "source_id": sid, "type": s["type"],
                                "page": u["page"], "label": u["label"], "sentence": full[:400]})
    return out


def _conflicts(defs: list[dict]) -> list[dict]:
    by_term = defaultdict(list)
    for d in defs:
        by_term[d["term_key"]].append(d)
    out = []
    for term, ds in by_term.items():
        srcs = {d["source_id"] for d in ds}
        if len(srcs) < 2:
            continue
        for i, a in enumerate(ds):
            for b in ds[i + 1:]:
                if a["source_id"] == b["source_id"]:
                    continue
                sim = jaccard(set(tokens(a["sentence"])), set(tokens(b["sentence"])))
                if sim < 0.5:
                    out.append({"term": a["term"], "similarity": round(sim, 2), "status": "candidate",
                                "note": "Different wording across sources. The reconciliation agent must decide whether "
                                        "this is a real difference in meaning, and show both definitions.",
                                "positions": [{k: x[k] for k in ("source_id", "type", "page", "label", "sentence")}
                                              for x in (a, b)]})
    return out


def _duplicates(course: Course, limit: int = 60) -> list[dict]:
    ps = course.passages()
    sh = [shingles(p["text"]) for p in ps]
    out = []
    for i in range(len(ps)):
        if not sh[i]:
            continue
        for j in range(i + 1, len(ps)):
            if ps[i]["source_id"] == ps[j]["source_id"] or not sh[j]:
                continue
            sim = jaccard(sh[i], sh[j])
            if sim >= 0.45:
                out.append({"similarity": round(sim, 2),
                            "a": {k: ps[i][k] for k in ("source_id", "page", "label")},
                            "b": {k: ps[j][k] for k in ("source_id", "page", "label")},
                            "excerpt": ps[i]["text"][:200]})
    out.sort(key=lambda d: -d["similarity"])
    return out[:limit]


def _balanced(s: str) -> bool:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return False
    return not stack


def _looks_like_code(l: str) -> bool:
    if CODE_HINT.search(l):
        return True
    words = len(l.split())
    return words <= 10 and bool(re.search(r"(//|==|!=|<=|>=|\+=|-=|\w\(.*\)|\[.*\]|:$|^\s*(return|else|elif|end)\b)", l)) \
        and not re.search(r"[.!?]\s+[A-Z]", l)


def formulas(course: Course) -> list[dict]:
    out = []
    for sid, s in course.sources.items():
        for u in course.extracted(sid)["units"]:
            for line in u["text"].split("\n"):
                l = line.strip()
                if not (3 <= len(l) <= 200) or not FORMULA_HINT.search(l) or CODE_HINT.search(l):
                    continue
                words = len(l.split())
                symbols = sum(not c.isalnum() and not c.isspace() for c in l)
                if "=" not in l and (symbols < 3 or words > 8):
                    continue
                if "=" in l and words > 8:
                    # keep only the equation inside a sentence
                    m = re.search(r"[A-Za-zΑ-ωΘθ]?\(?[\w\s()/+\-*^.,ΘθΣσλμπ√∑]*?=\s*[^.;:]*[\w)]", l)
                    if not m:
                        continue
                    l = m.group(0).strip()
                if re.search(r"(//|==|:$|\blen\(|^\s*(if|for|while|return|def)\b)", l):
                    continue
                problems = []
                if not _balanced(l):
                    problems.append("unbalanced brackets")
                if "\ufffd" in l or re.search(r"[\ue000-\uf8ff\u0180-\u024f]", l):
                    problems.append("undecodable or unexpected symbols (font without Unicode map)")
                if re.search(r"[=+\-*/^]\s*$", l) or re.match(r"^\s*[=+*/^]", l):
                    problems.append("expression cut off at the line edge")
                out.append({"source_id": sid, "page": u["page"], "label": u["label"], "text": l,
                            "damaged": bool(problems), "problems": problems})
    return out


def code_snippets(course: Course) -> list[dict]:
    """Runs of 2+ code-looking lines that start with a clear code line (def, for, #include ...)."""
    out = []
    for sid, s in course.sources.items():
        for u in course.extracted(sid)["units"]:
            block: list[str] = []
            for line in u["text"].split("\n") + [""]:
                if (block and _looks_like_code(line)) or (not block and CODE_HINT.search(line)):
                    block.append(line)
                else:
                    if len(block) >= 2:
                        out.append({"source_id": sid, "page": u["page"], "label": u["label"], "code": "\n".join(block)})
                    block = [line] if CODE_HINT.search(line) else []
    return out


def analyze(course: Course) -> dict:
    per_source_terms = {}
    df = Counter()
    for sid in course.sources:
        text = "\n".join(u["text"] for u in course.extracted(sid)["units"])
        terms = key_terms(text)
        per_source_terms[sid] = terms
        df.update({t for t, _ in terms})

    vocab = sorted({t for terms in per_source_terms.values() for t, _ in terms[:40]})
    coverage = []
    for term in vocab:
        row = {"term": term, "sources": {}}
        for sid in course.sources:
            pages = [u["page"] for u in course.extracted(sid)["units"] if term in norm_match(u["text"])]
            if pages:
                row["sources"][sid] = pages[:30]
        coverage.append(row)

    types = {sid: s["type"] for sid, s in course.sources.items()}
    taught = {"LECTURE", "PROFESSOR_NOTES"}
    books = {"TEXTBOOK", "ACADEMIC_REFERENCE"}
    gaps = []
    has_taught = any(t in taught for t in types.values())
    has_books = any(t in books for t in types.values())
    for row in coverage:
        in_types = {types[s] for s in row["sources"]}
        if has_taught and has_books and in_types & taught and not in_types & books:
            gaps.append({"term": row["term"], "kind": "taught_not_in_textbook", "sources": row["sources"]})
        elif has_taught and has_books and in_types & books and not in_types & taught:
            gaps.append({"term": row["term"], "kind": "textbook_only", "sources": row["sources"]})
        if "PAST_EXAM" in in_types and len(in_types) > 1:
            gaps.append({"term": row["term"], "kind": "appears_in_past_exam", "sources": row["sources"]})

    defs = definitions(course)
    return {
        "schema_version": SCHEMA_VERSION,
        "note": "Deterministic candidates only. Nothing here is resolved; agents judge and cite.",
        "sources": [{"source_id": sid, "filename": s["filename"], "type": s["type"], "lang": s["lang"],
                     "priority": s["priority"]} for sid, s in course.sources.items()],
        "key_terms": {sid: [t for t, _ in terms] for sid, terms in per_source_terms.items()},
        "shared_terms": sorted([t for t, c in df.items() if c >= 2], key=lambda t: -df[t])[:80],
        "coverage": coverage,
        "definitions": defs,
        "candidate_conflicts": _conflicts(defs),
        "duplicates": _duplicates(course),
        "formulas": formulas(course),
        "code_snippets": code_snippets(course),
        "gaps": gaps,
        "stats": {"sources": len(course.sources), "passages": len(course.passages()), "terms_compared": len(vocab),
                  "definitions": len(defs)},
    }
