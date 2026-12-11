"""Fetch an arXiv paper and split it into sections.

Usage:
    python fetch_paper.py <arxiv-id-or-url> [--out output_dir]
    python fetch_paper.py path/to/thesis.pdf [--id my-thesis]     # any PDF: paper, thesis, report
    python fetch_paper.py https://example.org/report.pdf

Writes <out>/<id>/paper.json (and paper.pdf for PDF input):
{
  "arxiv_id" (the folder id, also for PDFs), "kind": "arxiv|pdf", "title", "authors": [...], "abstract",
  "source": "arxiv-html|ar5iv|arxiv-pdf|pdf", "source_lang" (PDF only: en|ar|tr),
  "doc_type" (PDF only: paper|report),
  "sections": [{"id": "S1", "title": "...", "text": "... $x$ ... $$y$$ ...", "equations": ["..."]}]
}
Math is kept as LaTeX between $...$ (inline) and $$...$$ (display).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

UA = "arxivisual-skill/1.0 (+https://github.com/rajshah6/arXivisual)"
MAX_SECTION_CHARS = 15000
SKIP_TITLES = re.compile(r"^(references|bibliography|acknowledg|kaynak|المراجع|شكر)", re.I)


def parse_id(s: str) -> str:
    s = s.strip()
    m = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    m = re.search(r"([a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", s)  # old-style ids, e.g. hep-th/9901001
    if m:
        return m.group(1) + (m.group(2) or "")
    raise SystemExit(f"Not an arXiv id or URL: {s}")


def get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_metadata(arxiv_id: str) -> dict:
    data = get(f"https://export.arxiv.org/api/query?id_list={arxiv_id}")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(data)
    entry = root.find("a:entry", ns)
    if entry is None or entry.find("a:title", ns) is None:
        raise SystemExit(f"arXiv API has no entry for {arxiv_id}")
    norm = lambda t: re.sub(r"\s+", " ", t or "").strip()
    return {
        "title": norm(entry.findtext("a:title", "", ns)),
        "abstract": norm(entry.findtext("a:summary", "", ns)),
        "authors": [norm(a.findtext("a:name", "", ns)) for a in entry.findall("a:author", ns)],
    }


# ------------------------------------------------------------------ HTML path

def _math_to_tex(soup) -> None:
    """Replace MathML with $alttext$ so text keeps the LaTeX."""
    for tbl in soup.select("table.ltx_equation, table.ltx_equationgroup"):
        texs = [m.get("alttext", "") for m in tbl.find_all("math")]
        tbl.replace_with(soup.new_string("\n$$" + " \\\\ ".join(t for t in texs if t) + "$$\n"))
    for m in soup.find_all("math"):
        alt = m.get("alttext", "")
        disp = m.get("display") == "block"
        m.replace_with(soup.new_string(f"$${alt}$$" if disp else f"${alt}$"))


def _clean(soup) -> None:
    for sel in [".ltx_bibliography", ".ltx_note", "nav", "header", "footer", ".ltx_page_footer",
                ".ltx_tag_equation", "script", "style", ".ltx_authors", ".ltx_dates"]:
        for el in soup.select(sel):
            el.decompose()
    for fig in soup.select("figure"):
        cap = fig.select_one("figcaption")
        txt = cap.get_text(" ", strip=True) if cap else ""
        fig.replace_with(soup.new_string(f"\n[Figure: {txt}]\n" if txt else ""))


def _text_of(el) -> str:
    """Plain text with paragraph breaks and ### subsection headings."""
    for tag in el.find_all(["p", "h3", "h4", "h5", "h6", "li"]):
        if tag.name.startswith("h"):
            tag.insert(0, "\n\n### ")
        tag.append("\n\n")
    text = el.get_text(" ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_html(html: bytes) -> list[dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    _clean(soup)
    _math_to_tex(soup)

    sections = []
    for sec in soup.select("section.ltx_section, section.ltx_appendix"):
        h = sec.find(["h2", "h3"], class_="ltx_title")
        if h:
            for tag in h.select(".ltx_tag"):
                tag.decompose()
        title = re.sub(r"\s+", " ", h.get_text(" ", strip=True)) if h else sec.get("id", "")
        if SKIP_TITLES.match(title):
            continue
        if h:
            h.decompose()
        text = _text_of(sec)
        eqs = re.findall(r"\$\$(.+?)\$\$", text, flags=re.S)
        sections.append({
            "id": sec.get("id") or f"S{len(sections) + 1}",
            "title": title,
            "text": text[:MAX_SECTION_CHARS],
            "equations": [e.strip() for e in eqs][:30],
        })
    return sections


# ------------------------------------------------------------------- PDF path

def is_pdf_input(s: str) -> bool:
    """A local .pdf file, or a PDF URL that is not on arxiv.org."""
    if Path(s).suffix.lower() == ".pdf" and Path(s).exists():
        return True
    return bool(re.match(r"https?://", s)) and "arxiv.org" not in s and s.lower().split("?")[0].endswith(".pdf")


def make_slug(name: str, data: bytes) -> str:
    import hashlib
    import unicodedata

    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()[:50]
    return s if len(s) >= 3 else "doc-" + hashlib.sha1(data).hexdigest()[:8]


def from_pdf(src: str, slug: str | None) -> tuple[str, dict, bytes]:
    from pdf_sections import parse_pdf_bytes

    if re.match(r"https?://", src):
        data = get(src, timeout=120)
        name = Path(src.split("?")[0]).stem
    else:
        data = Path(src).read_bytes()
        name = Path(src).stem
    if not data.startswith(b"%PDF"):
        raise SystemExit(f"Not a PDF file: {src}")
    parsed = parse_pdf_bytes(data)
    return slug or make_slug(name, data), parsed, data


def write_out(out_root: str, doc_id: str, paper: dict, pdf: bytes | None = None) -> Path:
    out_dir = Path(out_root) / doc_id
    out_dir.mkdir(parents=True, exist_ok=True)
    if pdf is not None:
        (out_dir / "paper.pdf").write_bytes(pdf)
        paper["source_file"] = "paper.pdf"
    (out_dir / "paper.json").write_text(json.dumps(paper, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_dir


def report(out_dir: Path, paper: dict) -> None:
    info = {
        "paper_json": str(out_dir / "paper.json"),
        "id": paper["arxiv_id"],
        "title": paper["title"],
        "source": paper["source"],
    }
    for k in ("doc_type", "source_lang", "pages", "heading_scheme", "abstract_found", "warnings"):
        if k in paper:
            info[k] = paper[k]
    info["sections"] = [{"id": s["id"], "title": s["title"], "chars": len(s["text"]),
                         "equations": len(s["equations"])} for s in paper["sections"]]
    print(json.dumps(info, ensure_ascii=False, indent=2))


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    ap = argparse.ArgumentParser()
    ap.add_argument("paper", help="arXiv id/URL, a local .pdf file, or a URL to a PDF")
    ap.add_argument("--out", default="output")
    ap.add_argument("--id", help="output folder name for a PDF (default: from the file name)")
    args = ap.parse_args()

    if is_pdf_input(args.paper):
        doc_id, parsed, data = from_pdf(args.paper, args.id)
        paper = {"arxiv_id": doc_id, "kind": "pdf", "source": "pdf",
                 "original_name": Path(args.paper.split("?")[0]).name, **parsed}
        report(write_out(args.out, doc_id, paper, data), paper)
        return

    arxiv_id = parse_id(args.paper)
    meta = fetch_metadata(arxiv_id)

    sections, source, extra = [], None, {}
    for src, url in [("arxiv-html", f"https://arxiv.org/html/{arxiv_id}"),
                     ("ar5iv", f"https://ar5iv.labs.arxiv.org/html/{arxiv_id}")]:
        try:
            sections = parse_html(get(url))
        except Exception as e:
            print(f"[fetch] {src} failed: {e}", file=sys.stderr)
            continue
        if len(sections) >= 2:
            source = src
            break
    if not source:
        from pdf_sections import parse_pdf_bytes

        parsed = parse_pdf_bytes(get(f"https://arxiv.org/pdf/{arxiv_id}", timeout=120))
        sections, source = parsed["sections"], "arxiv-pdf"
        extra = {"source_lang": parsed["source_lang"]}

    base_id = re.sub(r"v\d+$", "", arxiv_id).replace("/", "_")
    paper = {"arxiv_id": base_id, "kind": "arxiv", **meta, "source": source, **extra, "sections": sections}
    report(write_out(args.out, base_id, paper), paper)


if __name__ == "__main__":
    main()
