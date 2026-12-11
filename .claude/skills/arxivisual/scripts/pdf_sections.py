"""Split a PDF (paper, thesis, academic report) into titled sections.

Used by fetch_paper.py for local PDFs, PDF URLs, and arXiv papers without an HTML version.

    parse_pdf_bytes(data) -> {"title", "authors", "abstract", "sections", "source_lang", "doc_type", "pages"}

How headings are found:
- Each text line gets its font size and boldness from PyMuPDF. The body size is the most common size.
- A line is a heading candidate when it is short and styled (larger than body, all bold, or ALL CAPS),
  or when its text is a well-known section name (Introduction, Giriş, المقدمة, ...).
- The top level is picked by numbering scheme, in this order: chapters ("Chapter 3", "3. BÖLÜM",
  "الفصل الثالث"), then "3 Method" / "3. Method", then Roman "III. METHOD" (IEEE), then font size.
  Numbered headings must form an increasing sequence, which drops numbered list items.
- Lower-level headings become "### title" lines inside the section text.
- Table-of-contents pages, dot-leader lines, running headers/footers and page numbers are removed.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

MAX_SECTION_CHARS = 40000

_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "­": ""}
_AR_PRES = re.compile(r"[ﭐ-﷿ﹰ-﻿]")
_ARABIC = re.compile(r"[؀-ۿ]")
_LATIN = re.compile(r"[A-Za-zÀ-ɏ]")

# ---------------------------------------------------------------- vocabulary
_ABSTRACT = r"abstract|summary|executive summary|özet|öz|extended abstract|genişletilmiş özet|الملخص|ملخص|المستخلص|مستخلص|ملخص البحث|ملخص الدراسة"
_SKIP = (r"references|bibliography|works cited|acknowledg(e)?ments?|table of contents|contents|list of (figures|tables|abbreviations|symbols)"
         r"|abbreviations|nomenclature|declaration|dedication|approval|curriculum vitae|cv|vita|index|author biograph(y|ies)"
         r"|kaynaklar|kaynakça|teşekkür|içindekiler|şekiller listesi|çizelgeler listesi|tablolar listesi|simgeler ve kısaltmalar"
         r"|kısaltmalar|özgeçmiş|beyan|etik beyan|onay|onay sayfası|tez onay|önsöz"
         r"|المراجع|قائمة المراجع|المصادر|المصادر والمراجع|شكر|شكر وتقدير|الشكر والتقدير|إهداء|الإهداء|الإقرار|إقرار"
         r"|فهرس|الفهرس|فهرس المحتويات|المحتويات|قائمة الأشكال|قائمة الجداول|قائمة المختصرات|السيرة الذاتية")
_KNOWN = (_ABSTRACT + "|" + _SKIP +
          r"|introduction|background|preliminaries|related work|literature review|motivation|methods?|methodology|approach"
          r"|experiments?|experimental (setup|results)|evaluations?|results|results and discussion|discussion|analysis"
          r"|conclusions?|conclusion and future work|conclusions and future work|future work|limitations|recommendations"
          r"|appendix( [a-z0-9]+)?|appendices|case study|implementation|system design|problem statement|objectives"
          r"|giriş|genel bilgiler|literatür|literatür taraması|kaynak özetleri|materyal ve yöntem|yöntem|bulgular"
          r"|tartışma|sonuç|sonuçlar|sonuç ve öneriler|öneriler|ekler|ek [a-z0-9]+"
          r"|مقدمة|المقدمة|الإطار النظري|الدراسات السابقة|منهجية البحث|المنهجية|منهج الدراسة|النتائج|مناقشة النتائج"
          r"|المناقشة|الخاتمة|الخلاصة|التوصيات|النتائج والتوصيات|الملاحق|ملحق")
ABSTRACT_RE = re.compile(rf"^(?:{_ABSTRACT})$", re.I)
SKIP_RE = re.compile(rf"^(?:{_SKIP})$", re.I)
KNOWN_RE = re.compile(rf"^(?:{_KNOWN})$", re.I)
INLINE_ABSTRACT_RE = re.compile(r"^\s*(abstract|özet|الملخص|ملخص|المستخلص)\s*[—–:\-.]\s*(\S.*)$", re.I | re.S)
TOC_WORD_RE = re.compile(r"^(table of contents|contents|içindekiler|المحتويات|فهرس المحتويات|الفهرس|list of (figures|tables)"
                         r"|şekiller listesi|tablolar listesi|çizelgeler listesi|قائمة الأشكال|قائمة الجداول)$", re.I)
DOT_LEADER_RE = re.compile(r"(\.\s?){4,}\s*[\divxlc]+\s*$", re.I)
ENDS_WITH_PAGE_RE = re.compile(r"\s[\divxlc]{1,4}\s*$", re.I)

_AR_ORDINALS = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر",
                "الحادي عشر", "الثاني عشر"]
_TR_ORDINALS = ["birinci", "ikinci", "üçüncü", "dördüncü", "beşinci", "altıncı", "yedinci", "sekizinci", "dokuzuncu", "onuncu"]
_EN_ORDINALS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
CHAPTER_RE = re.compile(
    r"^(?:(?:chapter|bölüm|kısım|part|الفصل|الباب)\s+(?P<n1>\d+|[ivxlc]+|[٠-٩]+|\w+(?: عشر)?)"
    r"|(?P<n2>\d+)\.?\s*bölüm"
    r"|(?P<n3>" + "|".join(_TR_ORDINALS) + r")\s+bölüm)\b\s*[:.\-–—]?\s*(?P<rest>.*)$", re.I)
NUM_RE = re.compile(r"^(?P<n>\d{1,2})(?P<sub>(?:\.\d{1,2})*)\.?\s+(?P<rest>\S.*)$")
ROMAN_RE = re.compile(r"^(?P<n>[IVX]{1,5})\.\s+(?P<rest>\S.*)$")
LETTER_RE = re.compile(r"^(?P<n>[A-H])\.\s+(?P<rest>[A-Z]\S.*)$")


def _roman(s: str) -> int:
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
    s = s.lower()
    total = 0
    for i, ch in enumerate(s):
        v = vals.get(ch, 0)
        total += -v if i + 1 < len(s) and vals.get(s[i + 1], 0) > v else v
    return total


def _chapter_number(m: re.Match) -> int | None:
    raw = (m.group("n1") or m.group("n2") or m.group("n3") or "").strip().lower()
    if not raw:
        return None
    if raw.isdigit():
        return int(raw)
    if re.fullmatch(r"[٠-٩]+", raw):
        return int(raw.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
    if re.fullmatch(r"[ivxlc]+", raw):
        return _roman(raw)
    for table in (_AR_ORDINALS, _TR_ORDINALS, _EN_ORDINALS):
        if raw in table:
            return table.index(raw) + 1
    return None


def clean_text(s: str) -> str:
    for k, v in _LIGATURES.items():
        s = s.replace(k, v)
    if _AR_PRES.search(s):  # Arabic presentation forms -> base letters
        s = _AR_PRES.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)), s)
    return s


def _norm_title(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip(" .:-–—*")
    return s


def _low(s: str) -> str:
    """Lowercase that maps Turkish İ to i (Python gives i + combining dot)."""
    return s.lower().replace("i̇", "i")


def _is_upper(s: str) -> bool:
    letters = [c for c in s if c.isalpha() and _LATIN.match(c)]
    return len(letters) >= 4 and all(c.isupper() for c in letters)


# ---------------------------------------------------------------- line extraction

def _lines(doc) -> list[dict]:
    """All text lines with page, size, bold flag, block id; headers/footers and TOC pages removed."""
    raw: list[dict] = []
    for pno, page in enumerate(doc):
        height = page.rect.height
        d = page.get_text("dict", flags=0)
        for bno, block in enumerate(d.get("blocks", [])):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                if abs(line.get("dir", (1, 0))[1]) > 0.1:  # rotated text, e.g. the arXiv side stamp
                    continue
                spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                if not spans:
                    continue
                text = clean_text("".join(s["text"] for s in line["spans"])).strip()
                if not text:
                    continue
                chars = sum(len(s["text"].strip()) for s in spans)
                size = sum(s["size"] * len(s["text"].strip()) for s in spans) / max(chars, 1)
                bold = all((s.get("flags", 0) & 16) or "bold" in s.get("font", "").lower() for s in spans)
                italic = all((s.get("flags", 0) & 2) or re.search(r"italic|oblique|-it$", s.get("font", ""), re.I)
                             for s in spans)
                y = line["bbox"][1]
                raw.append({"page": pno, "block": (pno, bno), "text": text, "size": round(size, 1),
                            "bold": bool(bold), "italic": bool(italic), "y": y, "edge": y < height * 0.08 or y > height * 0.92})
    if not raw:
        return raw

    # Running headers/footers: same text (digits masked) at the page edge on many pages.
    n_pages = max(l["page"] for l in raw) + 1
    key = lambda t: re.sub(r"\d+", "#", t.lower())
    edge_counts = Counter(key(l["text"]) for l in raw if l["edge"])
    repeated = {k for k, c in edge_counts.items() if c >= max(3, n_pages * 0.3)}
    lines = [l for l in raw if not (l["edge"] and (key(l["text"]) in repeated or re.fullmatch(r"[\d\sivxlcIVXLC\-–—/|]+", l["text"])))]

    # Table-of-contents pages.
    toc_pages = set()
    by_page: dict[int, list[dict]] = {}
    for l in lines:
        by_page.setdefault(l["page"], []).append(l)
    for p, pl in by_page.items():
        has_word = any(TOC_WORD_RE.match(_norm_title(l["text"])) for l in pl[:6])
        paged = sum(1 for l in pl if DOT_LEADER_RE.search(l["text"]) or ENDS_WITH_PAGE_RE.search(l["text"]))
        if (has_word and paged >= 4) or (len(pl) >= 8 and paged >= 0.6 * len(pl)):
            toc_pages.add(p)
    return [l for l in lines if l["page"] not in toc_pages and not DOT_LEADER_RE.search(l["text"])]


def _merge_heading_lines(lines: list[dict]) -> list[dict]:
    """Join a numbering-only line with the title line after it ("3" + "Method", "CHAPTER 2" + "BACKGROUND")."""
    out: list[dict] = []
    i = 0
    while i < len(lines):
        l = dict(lines[i])
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if nxt and nxt["page"] == l["page"] and len(nxt["text"]) <= 100 and (
            re.fullmatch(r"\d{1,2}(\.\d{1,2})*\.?|[IVX]{1,5}\.?", l["text"])
            or (CHAPTER_RE.match(l["text"]) and not CHAPTER_RE.match(l["text"]).group("rest").strip()
                and (nxt["bold"] or nxt["size"] >= l["size"] - 0.5 or _is_upper(nxt["text"])))
        ):
            l["text"] = f"{l['text']} {nxt['text']}"
            l["bold"] = l["bold"] or nxt["bold"]
            l["size"] = max(l["size"], nxt["size"])
            i += 2
        else:
            i += 1
        out.append(l)
    return out


# ---------------------------------------------------------------- heading classification

def _classify(l: dict, body: float) -> dict | None:
    t = l["text"].strip()
    if len(t) > 120 or len(t) < 2 or t.endswith((",", ";")):
        return None
    styled = l["size"] >= body + 0.8 or l["bold"] or _is_upper(t)
    name = _norm_title(t)
    m = CHAPTER_RE.match(name)
    if m and (styled or l["size"] >= body):
        n = _chapter_number(m)
        if n:
            return {"kind": "chapter", "n": n, "level": 0, "title": _norm_title(m.group("rest")) or name, "full": name}
    m = NUM_RE.match(name)
    if m and styled and re.match(r"[^\W\d_]", m.group("rest")) and len(m.group("rest")) >= 3:
        level = 1 + m.group("sub").count(".")
        return {"kind": "num", "n": int(m.group("n")), "sub": m.group("sub"), "level": level,
                "title": _norm_title(m.group("rest")), "full": name}
    m = ROMAN_RE.match(name)
    if m and (styled or _is_upper(m.group("rest"))):
        return {"kind": "roman", "n": _roman(m.group("n")), "level": 1, "title": _norm_title(m.group("rest")), "full": name}
    m = LETTER_RE.match(name)
    if m and (styled or l.get("italic")) and len(name) <= 80:
        return {"kind": "letter", "n": ord(m.group("n")) - 64, "level": 2, "title": _norm_title(m.group("rest")), "full": name}
    if KNOWN_RE.match(_low(name)) and (styled or len(name) <= 40):
        return {"kind": "named", "n": None, "level": 1, "title": name, "full": name}
    if styled and l["size"] >= body + 0.8 and not t.endswith(".") and len(t) <= 90 and len(t.split()) <= 14:
        return {"kind": "styled", "n": None, "level": None, "title": name, "full": name, "size": l["size"]}
    return None


def _sequence(cands: list[tuple[int, dict]], kind: str, level_ok) -> list[int]:
    """Indices of headings of `kind` whose numbers rise 1, 2, 3 ... (a gap of one is tolerated)."""
    chosen, expected = [], 1
    for idx, h in cands:
        if h["kind"] != kind or not level_ok(h):
            continue
        if h["n"] in (expected, expected + 1):
            chosen.append(idx)
            expected = h["n"] + 1
    return chosen


def detect_language(text: str) -> str:
    ar = len(_ARABIC.findall(text))
    lat = len(_LATIN.findall(text))
    if ar > 0.3 * (ar + lat):
        return "ar"
    tr = len(re.findall(r"[ğışĞİŞ]", text))
    return "tr" if lat and tr > 0.004 * lat else "en"


# ---------------------------------------------------------------- main entry

def parse_pdf_bytes(data: bytes) -> dict:
    try:
        import pymupdf
    except ImportError:
        raise SystemExit("PDF input needs PyMuPDF: pip install pymupdf")

    doc = pymupdf.open(stream=data, filetype="pdf")
    pages = doc.page_count
    lines = _merge_heading_lines(_lines(doc))
    all_text = "\n".join(l["text"] for l in lines)
    if len(all_text) < 300:
        raise SystemExit("This PDF has almost no text layer (probably a scanned document). "
                         "Run OCR on it first (e.g. ocrmypdf), then try again.")

    sizes = Counter()
    for l in lines:
        sizes[l["size"]] += len(l["text"])
    body = sizes.most_common(1)[0][0]

    cands = [(i, h) for i, l in enumerate(lines) if (h := _classify(l, body))]
    chapters = _sequence(cands, "chapter", lambda h: True)
    nums = _sequence(cands, "num", lambda h: h["level"] == 1)
    romans = _sequence(cands, "roman", lambda h: True)

    if len(chapters) >= 2:
        top, scheme = set(chapters), "chapter"
    elif len(nums) >= 2:
        top, scheme = set(nums), "num"
    elif len(romans) >= 2:
        top, scheme = set(romans), "roman"
    else:
        styled = [h["size"] for _, h in cands if h["kind"] == "styled"]
        big = max(styled) if styled else None
        top = {i for i, h in cands if h["kind"] == "styled" and big and h["size"] >= big - 0.5}
        scheme = "font"
    cand_map = dict(cands)
    # Unnumbered well-known headings are top level too: always for Abstract/References/Appendix-type
    # names, and for other names ("GİRİŞ", "Conclusion") only outside the numbered run, so a
    # "Conclusion" subsection inside chapter 3 stays a subsection.
    top_titles = {_low(cand_map[i]["title"]) for i in top}
    lo, hi = (min(top), max(top)) if top else (len(lines), -1)
    for i, h in cands:
        if h["kind"] != "named" or _low(h["title"]) in top_titles:
            continue
        name = _low(h["title"])
        if scheme == "font" or ABSTRACT_RE.match(name) or SKIP_RE.match(name) or re.match(r"^(appendix|ek|ekler|ملحق|الملاحق)", name) \
                or i < lo or (i > hi and scheme != "chapter"):
            top.add(i)
    first_top = min(top) if top else len(lines)

    def is_sub(i: int) -> bool:
        h = cand_map.get(i)
        if not h or i in top:
            return False
        if scheme == "chapter":
            return h["kind"] in ("num", "named", "styled", "letter") and i > first_top
        if scheme == "num":
            return h["kind"] == "num" and h["level"] >= 2 or h["kind"] in ("letter",)
        if scheme == "roman":
            return h["kind"] in ("letter", "num")
        return h["kind"] == "styled"

    # Walk lines; build paragraphs per block.
    pre_blocks: list[str] = []
    sections: list[dict] = []
    cur: dict | None = None
    last_block = None
    prev = None
    buf: list[str] = []

    def flush():
        nonlocal buf
        if buf:
            para = " ".join(buf)
            para = re.sub(r"(\w)- (\w)", r"\1\2", para)  # de-hyphenate line breaks
            (cur["paras"] if cur else pre_blocks).append(para)
        buf = []

    for i, l in enumerate(lines):
        if i in top:
            flush()
            h = cand_map[i]
            cur = {"title": h["title"] if h["kind"] != "named" else h["full"], "paras": []}
            sections.append(cur)
            last_block = None
            continue
        if is_sub(i):
            flush()
            (cur["paras"] if cur else pre_blocks).append("### " + cand_map[i]["full"])
            last_block = None
            continue
        # New paragraph on a new block, unless the block continues the previous line closely
        # (some PDF writers put every line in its own block).
        if l["block"] != last_block:
            close = (prev is not None and prev["page"] == l["page"]
                     and 0 <= l["y"] - prev["y"] <= 1.9 * max(l["size"], 1) and abs(l["size"] - prev["size"]) < 0.6)
            if not close:
                flush()
            last_block = l["block"]
        buf.append(l["text"])
        prev = l
    flush()

    # Title: PDF metadata if it looks real, else the biggest text on page 1.
    meta = doc.metadata or {}
    title = (meta.get("title") or "").strip()
    if len(title) < 8 or re.search(r"microsoft word|untitled|\.docx?$|\.tex$|^slide", title, re.I):
        first = [l for l in lines if l["page"] == 0 and len(l["text"]) > 3]
        if first:
            big = max(l["size"] for l in first)
            title = " ".join(l["text"] for l in first if l["size"] >= big - 0.3)[:250]
    authors = [a.strip() for a in re.split(r",|;| and |&", meta.get("author") or "") if len(a.strip()) > 2]

    # Abstract: a section named Abstract/Özet/الملخص, else an inline "Abstract—..." paragraph.
    abstract = ""
    keep: list[dict] = []
    for s in sections:
        name = _low(_norm_title(s["title"]))
        text = "\n\n".join(s["paras"]).strip()
        if ABSTRACT_RE.match(name):
            if not abstract:
                abstract = text
            continue
        if SKIP_RE.match(name) or re.match(r"^(references|bibliography|kaynaklar|المراجع)\b", name):
            continue
        keep.append({"title": s["title"], "text": text})
    if not abstract:
        for para in pre_blocks + [p for s in sections[:2] for p in s["paras"][:3]]:
            m = INLINE_ABSTRACT_RE.match(para)
            if m:
                abstract = m.group(2).strip()
                # The inline abstract can sit inside the first section; drop it from there.
                if keep:
                    keep[0]["text"] = keep[0]["text"].replace(para, "").strip()
                break

    keep = [s for s in keep if len(s["text"]) >= 200]
    if len(keep) < 2:  # no usable headings: fall back to page ranges
        keep = _page_chunks(doc)
    sections_out = []
    for n, s in enumerate(keep, 1):
        text = re.sub(r"\n{3,}", "\n\n", s["text"])
        if len(text) > MAX_SECTION_CHARS:
            text = text[:MAX_SECTION_CHARS] + "\n\n[... section truncated]"
        sections_out.append({"id": f"S{n}", "title": s["title"], "text": text, "equations": []})

    front = _low(" ".join(l["text"] for l in lines if l["page"] <= 1))
    report_words = re.search(r"\b(thesis|dissertation|report|tezi?|raporu?"
                             r"|yüksek lisans|doktora)\b|رسالة|أطروحة|تقرير|بحث تخرج|مشروع تخرج", front)
    doc_type = "report" if scheme == "chapter" or pages > 40 or report_words else "paper"
    bad = all_text.count("�")
    warnings = []
    if bad > 0.01 * len(all_text):
        warnings.append(f"{bad} characters could not be decoded (the PDF font has no Unicode map). "
                        "Text may be garbled; an OCR'd or re-exported PDF works better.")
    return {
        "title": re.sub(r"\s+", " ", title).strip() or "Untitled document",
        "authors": authors,
        "abstract": abstract or (sections_out[0]["text"][:1200] if sections_out else ""),
        "abstract_found": bool(abstract),
        "sections": sections_out,
        "source_lang": detect_language(all_text),
        "doc_type": doc_type,
        "heading_scheme": scheme if len(keep) >= 2 else "pages",
        "pages": pages,
        "warnings": warnings,
    }


def _page_chunks(doc, per: int = 4) -> list[dict]:
    out = []
    for start in range(0, doc.page_count, per):
        end = min(start + per, doc.page_count)
        text = "\n\n".join(clean_text(doc[p].get_text()).strip() for p in range(start, end)).strip()
        if len(text) >= 200:
            out.append({"title": f"Pages {start + 1}-{end}", "text": text})
    return out
