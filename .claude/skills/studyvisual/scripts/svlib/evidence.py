"""Evidence store: passages with provenance, BM25 search, and quote verification for citations."""
from __future__ import annotations

import math
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from .textutil import load_json, norm_match, tokens

PASSAGE_CHARS = 900


class Course:
    """Read-only view of an ingested course folder."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.manifest = load_json(self.root / "manifest.json", default={})
        if self.manifest.get("kind") != "studyvisual-course":
            raise SystemExit(f"{self.root} is not a Studyvisual course folder (run `sv.py ingest` first)")
        self.index = load_json(self.root / "sources" / "source-index.json")
        self.sources = {s["source_id"]: s for s in self.index["sources"]}
        self._extracted: dict[str, dict] = {}
        self._passages: list[dict] | None = None

    def extracted(self, sid: str) -> dict:
        if sid not in self._extracted:
            self._extracted[sid] = load_json(self.root / "sources" / "extracted" / f"{sid}.json")
        return self._extracted[sid]

    def unit(self, sid: str, page: int) -> dict | None:
        if sid not in self.sources:
            return None
        for u in self.extracted(sid)["units"]:
            if u["page"] == page:
                return u
        return None

    def passages(self) -> list[dict]:
        if self._passages is None:
            out = []
            for sid, s in self.sources.items():
                for u in self.extracted(sid)["units"]:
                    if not u["text"]:
                        continue
                    for k, chunk in enumerate(_chunks(u["text"]), 1):
                        out.append({"id": f"{sid}:{u['page']}:{k}", "source_id": sid, "type": s["type"],
                                    "filename": s["filename"], "page": u["page"], "label": u["label"],
                                    "heading": u.get("heading") or u.get("section") or "", "text": chunk,
                                    "ocr": u["status"] in ("ocr", "transcribed")})
            self._passages = out
        return self._passages


def _chunks(text: str) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[•\-\*▪●]\s)", text) if p.strip()]
    out, buf = [], ""
    for p in paras:
        if len(buf) + len(p) > PASSAGE_CHARS and buf:
            out.append(buf)
            buf = ""
        buf = f"{buf}\n{p}".strip()
        while len(buf) > PASSAGE_CHARS * 1.6:
            cut = buf.rfind(". ", 0, PASSAGE_CHARS)
            cut = cut + 1 if cut > PASSAGE_CHARS // 2 else PASSAGE_CHARS
            out.append(buf[:cut].strip())
            buf = buf[cut:].strip()
    if buf:
        out.append(buf)
    return out


def search(course: Course, query: str, k: int = 8, types: list[str] | None = None) -> list[dict]:
    """BM25 over passages. Source priority breaks near-ties (lecture/notes first)."""
    q = tokens(query)
    if not q:
        return []
    ps = [p for p in course.passages() if not types or p["type"] in types]
    docs = [Counter(tokens(p["text"] + " " + p["heading"])) for p in ps]
    n = len(docs)
    if not n:
        return []
    avgdl = sum(sum(d.values()) for d in docs) / n
    df = Counter(t for d in docs for t in set(d))
    k1, b = 1.4, 0.75
    prio = course.manifest.get("source_policy", {}).get("priority", {})
    scored = []
    for p, d in zip(ps, docs):
        dl = sum(d.values()) or 1
        s = 0.0
        for t in q:
            if t in d:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * d[t] * (k1 + 1) / (d[t] + k1 * (1 - b + b * dl / avgdl))
        if norm_match(query) and norm_match(query) in norm_match(p["text"]):
            s *= 1.5
        if s > 0:
            s *= 1 + 0.03 * (5 - prio.get(p["type"], 4))
            scored.append((s, p))
    scored.sort(key=lambda x: -x[0])
    return [{**p, "score": round(s, 3)} for s, p in scored[:k]]


def find_quote(text: str, quote: str) -> tuple[str, float]:
    """How well `quote` matches `text`: ('exact'|'normalized'|'fuzzy'|'none', score 0..1)."""
    if not quote or not text:
        return "none", 0.0
    if quote in text:
        return "exact", 1.0
    nq, nt = norm_match(quote), norm_match(text)
    if not nq:
        return "none", 0.0
    if nq in nt:
        return "normalized", 1.0
    # Fuzzy: best window of the page containing most of the quote's tokens in order-insensitive way.
    qt = nq.split()
    tt = nt.split()
    if len(qt) < 4:
        return "none", 0.0
    need = Counter(qt)
    w = len(qt)
    best, best_i = 0.0, 0
    window = Counter(tt[:w])
    for i in range(0, max(len(tt) - w + 1, 1)):
        if i:
            window[tt[i - 1]] -= 1
            window[tt[i + w - 1]] += 1
        hit = sum(min(c, window[t]) for t, c in need.items())
        if hit / len(qt) > best:
            best, best_i = hit / len(qt), i
        if best >= 0.999:
            break
    if best < 0.85:
        return "none", round(best, 3)
    # Word order must match too, or "A is stable, B is not" would pass for "B is stable, A is not".
    order = SequenceMatcher(None, qt, tt[best_i:best_i + w], autojunk=False).ratio()
    if order < 0.8:
        return "none", round(min(best, order), 3)
    return "fuzzy", round(min(best, order), 3)


def verify_citation(course: Course, cit: dict) -> dict:
    """Check one citation {source_id, page, quote}. Returns {ok, match, score, problem?, suggestion?}."""
    sid, page, quote = cit.get("source_id"), cit.get("page"), (cit.get("quote") or "").strip()
    if sid not in course.sources:
        return {"ok": False, "problem": f"unknown source_id '{sid}'"}
    u = course.unit(sid, page) if isinstance(page, int) else None
    if u is None:
        n = len(course.extracted(sid)["units"])
        return {"ok": False, "problem": f"{course.sources[sid]['filename']} has no unit {page} (1-{n})"}
    if not quote:
        return {"ok": False, "problem": "citation has no quote; quote the passage that supports the claim"}
    if len(quote) > 400:
        return {"ok": False, "problem": "quote longer than 400 characters; quote only the supporting sentence"}
    match, score = find_quote(u["text"], quote)
    if match != "none":
        return {"ok": True, "match": match, "score": score, "label": u["label"], "ocr": u["status"] in ("ocr", "transcribed")}
    # Look elsewhere in the same source to suggest the right page; never auto-correct.
    for other in course.extracted(sid)["units"]:
        if other["page"] != page:
            m, sc = find_quote(other["text"], quote)
            if m != "none":
                return {"ok": False, "problem": f"quote not on {u['label']}", "suggestion": {"page": other["page"],
                        "label": other["label"]}, "score": score}
    return {"ok": False, "problem": f"quote not found in {course.sources[sid]['filename']} ({u['label']})", "score": score}
