"""Extract text with page-level provenance: core readers (PDF, DOCX, PPTX, TXT/MD, images) here,
every other format in formats.py; extract() picks the reader, by extension and then by content.

Every extractor returns the same shape (see schemas/extracted.schema.json):

    {"format", "units": [{"page", "label", "kind", "heading", "section", "text", "lang", "status", "warnings"}],
     "outline", "title", "metadata", "extraction": {"status", "warnings", ...}}

`page` is the citation locator: the PDF page (1-based), the slide number for PPTX, and the block
number for DOCX/TXT (shown as "¶ n", because those formats have no fixed pages). Nothing invents a
page number that the file does not have.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from .textutil import clean_text, detect_language

PDF_EXT = {".pdf", ".ai"}  # Illustrator files are PDF-compatible
DOCX_EXT = {".docx", ".docm", ".dotx", ".dotm"}
PPTX_EXT = {".pptx", ".pptm", ".ppsx", ".ppsm", ".potx", ".potm"}
TEXT_EXT = {".txt", ".md", ".markdown", ".text"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
CORE_EXT = PDF_EXT | DOCX_EXT | PPTX_EXT | TEXT_EXT | IMAGE_EXT
# Kept for callers that only want the core formats; the full list is formats.handled_extensions().
SUPPORTED = CORE_EXT
KNOWN_UNSUPPORTED: dict[str, str] = {
    ".7z": "7-Zip archive: extract it first and give the folder",
    ".rar": "RAR archive: extract it first and give the folder",
    ".msg": "Outlook .msg: save the e-mail as .eml or print it to PDF",
    ".djvu": "DjVu: convert it to PDF (e.g. DjVuLibre ddjvu -format=pdf)",
    ".ps": "PostScript: convert it to PDF (e.g. Ghostscript ps2pdf)",
    ".eps": "EPS: convert it to PDF (e.g. Ghostscript ps2pdf)",
    ".heic": "HEIC photo: export it as JPEG or PNG",
    ".heif": "HEIF photo: export it as JPEG or PNG",
    ".azw": "Kindle file: convert it to EPUB or PDF (e.g. Calibre)",
    ".azw3": "Kindle file: convert it to EPUB or PDF (e.g. Calibre)",
    ".chm": "CHM help file: decompile or print it to PDF",
}
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}

DOCX_BLOCK_CHARS = 1800  # DOCX/TXT text is cut into numbered blocks of about this size


class ExtractionError(Exception):
    pass


def _unit(page: int, label: str, kind: str, text: str, heading: str = "", section: str = "",
          status: str = "ok", warnings: list | None = None) -> dict:
    # Collapse runs of spaces inside a line but keep leading indentation (code blocks).
    text = "\n".join(re.sub(r"(?<=\S)[ \t]+", " ", ln).rstrip()
                     for ln in clean_text(text or "").replace("\t", "    ").splitlines()).strip("\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return {"page": page, "label": label, "kind": kind, "heading": heading.strip()[:200],
            "section": section.strip()[:200], "text": text, "chars": len(text),
            "lang": detect_language(text) if text else "und", "status": status, "warnings": warnings or []}


def _summary(units: list[dict], extra_warnings: list[str]) -> dict:
    total = len(units)
    ok = sum(1 for u in units if u["status"] in ("ok", "ocr", "transcribed"))
    warnings = list(extra_warnings)
    needs = [u["page"] for u in units if u["status"] == "ocr_needed"]
    errs = [u["page"] for u in units if u["status"] == "error"]
    empty = [u["page"] for u in units if u["status"] == "empty"]
    if needs:
        warnings.append(f"{len(needs)} unit(s) have no text layer and need OCR: {_ranges(needs)}")
    if errs:
        warnings.append(f"{len(errs)} unit(s) could not be read: {_ranges(errs)}")
    if empty:
        warnings.append(f"{len(empty)} empty unit(s): {_ranges(empty)}")
    status = "ok" if ok == total and not errs else ("failed" if ok == 0 else "partial")
    return {"status": status, "units_total": total, "units_with_text": ok,
            "ocr_units": sum(1 for u in units if u["status"] == "ocr"), "warnings": warnings}


def _ranges(nums: list[int]) -> str:
    out, start, prev = [], None, None
    for n in sorted(nums):
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(f"{start}" if start == prev else f"{start}-{prev}")
            start = prev = n
    if start is not None:
        out.append(f"{start}" if start == prev else f"{start}-{prev}")
    return ", ".join(out)


# ------------------------------------------------------------------------- OCR

def ocr_available() -> tuple[bool, str]:
    """PyMuPDF OCR needs the Tesseract program and its language data."""
    if not shutil.which("tesseract") and not os.environ.get("TESSDATA_PREFIX"):
        return False, "Tesseract is not installed (optional). Install it to read scanned pages."
    return True, ""


def ocr_languages() -> str:
    """Tesseract languages to use: English, Arabic, Turkish and Kurdish (Sorani ckb, Kurmanji kmr), limited to
    the language data that is installed (asking for a missing one makes Tesseract fail)."""
    want = ["eng", "ara", "tur", "ckb", "kmr"]
    try:
        out = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=20)
        have = {ln.strip() for ln in (out.stdout + out.stderr).splitlines()}
        got = [w for w in want if w in have]
        if got:
            return "+".join(got)
    except (OSError, subprocess.SubprocessError):
        pass
    return "eng+ara+tur"


def _ocr_page(page, langs: str | None) -> str:
    langs = langs or ocr_languages()
    tp = page.get_textpage_ocr(language=langs, dpi=300, full=True)
    return page.get_text("text", textpage=tp)


# ------------------------------------------------------------------------- PDF

ARABIC_RE = re.compile(r"[\u0600-\u06ff]")


def _mismapped_arabic_script(text: str) -> bool:
    """Arabic-script text with unassigned or Hebrew-block code points between letters: shaped glyphs (e.g. the
    joined forms of Kurdish ێ ڵ, which have no Unicode presentation forms) written without a proper ToUnicode map."""
    if not ARABIC_RE.search(text):
        return False
    odd = sum(1 for ch in text if "\u0590" <= ch <= "\u05ff" or unicodedata.category(ch) in ("Cn", "Co"))
    return odd > 0

def extract_pdf(path: Path, ocr: str = "auto", ocr_langs: str | None = None, **_) -> dict:
    """PDF (and every format PyMuPDF opens: XPS, EPUB, MOBI, FB2, CBZ, SVG) page by page."""
    opened: list = []
    try:
        return _extract_paged(path, ocr, ocr_langs, opened)
    finally:
        for d in opened:  # release the file: Windows cannot move or delete a file that is still open
            d.close()


def _extract_paged(path: Path, ocr: str, ocr_langs: str, opened: list) -> dict:
    try:
        import pymupdf
    except ImportError as e:  # pragma: no cover - doctor reports this
        raise ExtractionError("PDF input needs PyMuPDF: pip install pymupdf") from e
    # MuPDF prints repair messages on stdout, which would corrupt our JSON output: collect them instead.
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    pymupdf.TOOLS.reset_mupdf_warnings()
    try:
        doc = pymupdf.open(str(path))
        opened.append(doc)
    except Exception as e:
        raise ExtractionError(f"cannot open PDF ({type(e).__name__}: {e}); the file may be damaged") from e
    warnings: list[str] = []
    mw = "\n".join(l for l in pymupdf.TOOLS.mupdf_warnings().splitlines() if l.strip() and not l.startswith("..."))
    if mw:
        warnings.append("PDF structure problems: " + "; ".join(dict.fromkeys(mw.splitlines()))[:300])
    if doc.needs_pass:
        raise ExtractionError("the PDF is password-protected; remove the password and try again")
    if getattr(doc, "is_repaired", False):
        warnings.append("PyMuPDF had to repair this file; some pages may be missing or incomplete")

    can_ocr, why = ocr_available()
    toc = []
    try:
        toc = doc.get_toc(simple=True)
    except Exception:
        pass
    outline = [{"level": lvl, "title": clean_text(t).strip(), "page": p} for lvl, t, p in toc if p and p > 0]

    def section_at(pno: int) -> str:
        cur = ""
        for item in outline:
            if item["page"] <= pno and item["level"] <= 2:
                cur = item["title"]
        return cur

    # Body font size, to find a page heading (largest short line above body size).
    units: list[dict] = []
    landscape = 0
    for i in range(doc.page_count):
        pno = i + 1
        try:
            page = doc[i]
            if page.rect.width > page.rect.height:
                landscape += 1
            d = page.get_text("dict", flags=0)
            lines = []
            for b in d.get("blocks", []):
                if b.get("type") != 0:
                    continue
                for ln in b.get("lines", []):
                    spans = [s for s in ln.get("spans", []) if s.get("text", "").strip()]
                    if not spans:
                        continue
                    txt = clean_text("".join(s["text"] for s in ln["spans"])).rstrip()
                    size = max(s["size"] for s in spans)
                    lines.append((txt, size, ln["bbox"][1]))
            text = page.get_text("text")
            has_images = bool(page.get_images(full=False))
        except Exception as e:
            units.append(_unit(pno, f"p. {pno}", "page", "", status="error", warnings=[f"{type(e).__name__}: {e}"]))
            continue
        heading = ""
        if lines:
            sizes = Counter(round(s) for _, s, _ in lines)
            body = sizes.most_common(1)[0][0]
            cand = [(s, -y, t) for t, s, y in lines if s >= body + 1.5 and 2 < len(t) <= 120]
            if cand:
                heading = max(cand)[2]
            elif lines and len(lines[0][0]) <= 90:
                heading = ""
        status, uw = "ok", []
        if len(text.strip()) < 20:  # little or no text layer
            if has_images and ocr != "off" and can_ocr:
                try:
                    ocr_text = _ocr_page(page, ocr_langs)
                    if len(ocr_text.strip()) > len(text.strip()):
                        text = ocr_text
                        status, uw = "ocr", ["text recognised by OCR; check it against the original page"]
                except Exception as e:
                    if not text.strip():
                        status, uw = "ocr_needed", [f"OCR failed: {e}"]
            elif has_images and not text.strip():
                status, uw = "ocr_needed", [why or "OCR disabled (--ocr off)"]
            elif has_images:
                uw = ["little text on a page with pictures; OCR could find more"]
            elif not text.strip():
                status = "empty"
        if "�" in text and text.count("�") > 0.01 * max(len(text), 1):
            uw.append("many characters could not be decoded (font without Unicode map); text may be garbled")
        elif _mismapped_arabic_script(text):
            uw.append("some letters could not be decoded: this PDF's fonts map them to wrong characters (common for "
                      "Kurdish and Persian letters such as ێ ڵ ڕ in PDFs from some programs). Quotes from this page may "
                      "not match; the original DOCX, or a PDF exported by Word or LibreOffice, gives correct text")
        units.append(_unit(pno, f"p. {pno}", "page", text, heading, section_at(pno), status, uw))

    meta = doc.metadata or {}
    title = (meta.get("title") or "").strip()
    if len(title) < 4 or re.search(r"microsoft (word|powerpoint)|untitled|\.(docx?|pptx?|tex)$", title, re.I):
        title = next((u["heading"] for u in units if u["heading"]), "") or path.stem
    n = max(doc.page_count, 1)
    avg_chars = sum(u["chars"] for u in units) / n
    return {
        "format": "pdf",
        "units": units,
        "outline": outline,
        "title": title,
        "metadata": {"author": meta.get("author") or "", "pages": doc.page_count,
                     "landscape_share": round(landscape / n, 2), "avg_chars_per_page": round(avg_chars),
                     "producer": meta.get("producer") or "", "creator": meta.get("creator") or ""},
        "extraction": _summary(units, warnings),
    }


# ------------------------------------------------------------------------- DOCX

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_paragraphs(path: Path) -> list[tuple[str, str]]:
    """(style, text) for body paragraphs and table rows, in order. Uses python-docx when present."""
    try:
        import docx  # python-docx
        d = docx.Document(str(path))
        out = []
        body = d.element.body
        for child in body.iterchildren():
            tag = child.tag.split("}")[-1]
            if tag == "p":
                p = docx.text.paragraph.Paragraph(child, d)
                out.append(((p.style.name if p.style is not None else "") or "", p.text))
            elif tag == "tbl":
                t = docx.table.Table(child, d)
                for row in t.rows:
                    cells = []
                    for c in row.cells:
                        if c.text.strip() and (not cells or cells[-1] != c.text.strip()):
                            cells.append(c.text.strip())
                    if cells:
                        out.append(("Table", " | ".join(cells)))
        return out
    except ImportError:
        pass
    # Standard-library fallback.
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    out = []
    for p in root.iter(f"{_W}p"):
        style = p.find(f"{_W}pPr/{_W}pStyle")
        st = style.get(f"{_W}val", "") if style is not None else ""
        out.append((st, "".join(t.text or "" for t in p.iter(f"{_W}t"))))
    return out


def _heading_level(style: str, text: str) -> int | None:
    m = re.match(r"(?:heading|başlık|عنوان)\s*(\d)", style or "", re.I)
    if m:
        return int(m.group(1))
    if (style or "").lower() == "title":
        return 0
    return None


def _blocks_from_paragraphs(paras: list[tuple[str, str]], kind: str) -> tuple[list[dict], list[dict], str]:
    """Group paragraphs into numbered blocks that never cross a heading."""
    units, outline = [], []
    title, heading, section = "", "", ""
    buf: list[str] = []
    first_para = 1
    para_no = 0

    def flush():
        nonlocal buf, first_para
        text = "\n\n".join(x for x in buf if x.strip())
        if text.strip():
            n = len(units) + 1
            units.append(_unit(n, f"¶ {n}", kind, text, heading, section))
        buf = []
        first_para = para_no + 1

    for style, text in paras:
        para_no += 1
        text = text.strip()
        lvl = _heading_level(style, text)
        if lvl is not None and text:
            flush()
            if lvl == 0 and not title:
                title = text
            else:
                heading = text
                if lvl <= 1:
                    section = text
                outline.append({"level": max(lvl, 1), "title": text, "page": len(units) + 1})
            continue
        if not text:
            continue
        if sum(len(x) for x in buf) + len(text) > DOCX_BLOCK_CHARS and buf:
            flush()
        buf.append(text)
    flush()
    return units, outline, title


def extract_docx(path: Path, **_) -> dict:
    try:
        paras = _docx_paragraphs(path)
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise ExtractionError(f"cannot read DOCX ({type(e).__name__}: {e}); the file may be damaged") from e
    units, outline, title = _blocks_from_paragraphs(paras, "block")
    warnings = ["DOCX has no fixed pages: citations use block numbers (¶ n)"]
    return {"format": "docx", "units": units, "outline": outline, "title": title or path.stem,
            "metadata": {"paragraphs": len(paras)}, "extraction": _summary(units, warnings)}


# ------------------------------------------------------------------------- PPTX (standard library)

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _slide_order(z: zipfile.ZipFile) -> list[str]:
    try:
        pres = ET.fromstring(z.read("ppt/presentation.xml"))
        rels = ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels.iter(f"{_PKG_REL}Relationship")}
        order = []
        for sid in pres.iter(f"{_P}sldId"):
            t = targets.get(sid.get(f"{_R}id"))
            if t:
                order.append(t.lstrip("/") if t.startswith("/") else "ppt/" + t)
        if order:
            return order
    except (KeyError, ET.ParseError):
        pass
    names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
    return sorted(names, key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))


def _shape_paragraphs(el) -> list[str]:
    out = []
    for p in el.iter(f"{_A}p"):
        t = "".join(r.text or "" for r in p.iter(f"{_A}t")).strip()
        if t:
            out.append(t)
    return out


def extract_pptx(path: Path, **_) -> dict:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise ExtractionError(f"cannot read PPTX ({e}); the file may be damaged") from e
    units, outline = [], []
    with z:
        for n, name in enumerate(_slide_order(z), 1):
            try:
                root = ET.fromstring(z.read(name))
            except (KeyError, ET.ParseError) as e:
                units.append(_unit(n, f"slide {n}", "slide", "", status="error", warnings=[str(e)]))
                continue
            title, body = "", []
            for sp in root.iter(f"{_P}sp"):
                ph = sp.find(f".//{_P}nvPr/{_P}ph")
                paras = _shape_paragraphs(sp)
                if ph is not None and ph.get("type") in ("title", "ctrTitle") and not title:
                    title = " ".join(paras)
                else:
                    body.extend(paras)
            for tbl in root.iter(f"{_A}tbl"):
                for tr in tbl.iter(f"{_A}tr"):
                    cells = [" ".join(_shape_paragraphs(tc)) for tc in tr.iter(f"{_A}tc")]
                    if any(cells):
                        body.append(" | ".join(cells))
            notes = ""
            rel_name = name.replace("slides/", "slides/_rels/") + ".rels"
            if rel_name in z.namelist():
                rels = ET.fromstring(z.read(rel_name))
                for r in rels.iter(f"{_PKG_REL}Relationship"):
                    if r.get("Type", "").endswith("/notesSlide"):
                        target = "ppt/" + r.get("Target").replace("../", "")
                        if target in z.namelist():
                            notes = "\n".join(_shape_paragraphs(ET.fromstring(z.read(target))))
            text = "\n".join(([title] if title else []) + body)
            if notes.strip():
                text += "\n\n[Speaker notes] " + notes
            status = "ok" if text.strip() else "empty"
            warns = [] if text.strip() else ["slide has no text (maybe only pictures)"]
            units.append(_unit(n, f"slide {n}", "slide", text, title, title, status, warns))
            if title:
                outline.append({"level": 1, "title": title, "page": n})
    first_title = next((u["heading"] for u in units if u["heading"]), path.stem)
    return {"format": "pptx", "units": units, "outline": outline, "title": first_title,
            "metadata": {"slides": len(units)}, "extraction": _summary(units, [])}


# ------------------------------------------------------------------------- TXT / MD

def extract_text(path: Path, **_) -> dict:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp1254", "cp1256", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    paras: list[tuple[str, str]] = []
    for block in re.split(r"\n\s*\n", text):
        b = block.strip()
        m = re.match(r"^(#{1,3})\s+(.*)$", b)
        if m and "\n" not in b:
            paras.append((f"Heading {len(m.group(1))}", m.group(2)))
        else:
            paras.append(("", b))
    units, outline, title = _blocks_from_paragraphs(paras, "block")
    return {"format": "text", "units": units, "outline": outline, "title": title or path.stem,
            "metadata": {}, "extraction": _summary(units, ["plain text has no pages: citations use block numbers (¶ n)"])}


# ------------------------------------------------------------------------- images

def extract_image(path: Path, ocr: str = "auto", ocr_langs: str | None = None, **_) -> dict:
    can_ocr, why = ocr_available()
    if ocr == "off" or not can_ocr:
        u = _unit(1, "image", "image", "", status="ocr_needed", warnings=[why or "OCR disabled (--ocr off)"])
        return {"format": "image", "units": [u], "outline": [], "title": path.stem, "metadata": {},
                "extraction": _summary([u], [])}
    import pymupdf
    try:
        img = pymupdf.open(str(path))
        pdf = pymupdf.open("pdf", img.convert_to_pdf())
        text = _ocr_page(pdf[0], ocr_langs)
        u = _unit(1, "image", "image", text, status="ocr" if text.strip() else "ocr_needed",
                  warnings=["text recognised by OCR; check it against the original image"])
    except Exception as e:
        u = _unit(1, "image", "image", "", status="error", warnings=[f"OCR failed: {e}"])
    return {"format": "image", "units": [u], "outline": [], "title": path.stem, "metadata": {},
            "extraction": _summary([u], [])}


def _with_ext(path: Path, ext: str, work_dir: Path | None) -> Path:
    """A copy of the file with the extension its content shows, for readers that go by extension."""
    import tempfile
    d = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="sv-sniff-"))
    d.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="sniff-", dir=d)) / f"file{ext}"
    shutil.copyfile(path, tmp)
    return tmp


def _reader(ext: str, name: str = ""):
    from . import formats as F
    if ext in PDF_EXT:
        return extract_pdf, {}
    if ext in DOCX_EXT:
        return extract_docx, {}
    if ext in PPTX_EXT:
        return extract_pptx, {}
    if ext in TEXT_EXT:
        return extract_text, {}
    if ext in IMAGE_EXT or ext in F.EXTRA_IMAGE_EXT:
        return extract_image, {}
    if ext in F.PYMUPDF_DOC_EXT:
        return F.extract_pymupdf_doc, {}
    if ext in F.XLSX_EXT or ext in F.LO_SPREADSHEET_EXT or ext == ".ods":
        return F.extract_spreadsheet, {}
    if ext in (".odt", ".odp"):
        if F.find_soffice():
            return F.extract_via_pdf, {"family": "presentation" if ext == ".odp" else "document"}
        return F.extract_odf_native, {}
    if ext == ".rtf":
        return (F.extract_via_pdf, {"family": "document"}) if F.find_soffice() else (F.extract_rtf_native, {})
    if ext in F.LO_DOCUMENT_EXT:
        return F.extract_via_pdf, {"family": "document"}
    if ext in F.LO_PRESENTATION_EXT:
        return F.extract_via_pdf, {"family": "presentation"}
    if ext in F.CSV_EXT:
        return F.extract_csv, {}
    if ext in F.HTML_EXT:
        return F.extract_html, {}
    if ext in F.MHT_EXT:
        return F.extract_mht, {}
    if ext in F.EMAIL_EXT:
        return F.extract_eml, {}
    if ext in F.NOTEBOOK_EXT:
        return F.extract_notebook, {}
    if ext in F.SUBTITLE_EXT:
        return F.extract_subtitles, {}
    if ext in F.AUDIO_EXT or ext in F.VIDEO_EXT:
        return F.extract_media, {}
    if ext in F.PROSE_TEXT_EXT:
        return F.extract_prose, {}
    if ext in F.CODE_LANG or name.lower() in F.CODE_NAMES:
        return F.extract_code, {}
    return None, {}


def extract(path: Path, ocr: str = "auto", work_dir: Path | None = None) -> dict:
    """Read any supported file. Unknown or wrong extensions are resolved from the file's content."""
    from . import formats as F
    path = Path(path)
    ext = path.suffix.lower()
    fn, kw = _reader(ext, path.name)
    if fn is not None:
        # The content wins when it clearly names another binary format (a .docx saved as .pdf, ...).
        real = F.sniff(path)
        # Ambiguous signatures (.txt, .zip, OLE ".doc" = any legacy Office file, ".pages" = any iWork file) never override.
        if real and real not in (".txt", ".zip", ".doc", ".pages") and real != ext and _reader(real)[0] not in (None, fn):
            data = extract(_with_ext(path, real, work_dir), ocr=ocr, work_dir=work_dir)
            data["extraction"]["warnings"].insert(0, f"the file is really {real} despite its {ext} extension")
            return data
        try:
            return fn(path, ocr=ocr, work_dir=work_dir, **kw)
        except ExtractionError as first:
            real = F.sniff(path)
            # Plain-text fallback only for text-like names: garbage bytes in a ".doc" must fail, not become text.
            if real and real != ext and (real != ".txt" or ext in F.PROSE_TEXT_EXT) and _reader(real)[0] is not None:
                data = extract(_with_ext(path, real, work_dir), ocr=ocr, work_dir=work_dir)
                data["extraction"]["warnings"].insert(0, f"the file is really {real} despite its {ext} extension")
                return data
            raise first
    if F.is_archive(path):
        raise ExtractionError("archives are unpacked by `sv.py ingest`, which then reads each file inside")
    if ext in KNOWN_UNSUPPORTED:
        raise ExtractionError(KNOWN_UNSUPPORTED[ext])
    real = F.sniff(path)
    if real and real != ext and _reader(real)[0] is not None:
        data = extract(_with_ext(path, real, work_dir), ocr=ocr, work_dir=work_dir)
        data["extraction"]["warnings"].insert(0, f"read as {real} (detected from the content; the name says "
                                                 f"'{ext or 'no extension'}')")
        return data
    if real in KNOWN_UNSUPPORTED:
        raise ExtractionError(KNOWN_UNSUPPORTED[real])
    raise ExtractionError(f"unsupported format '{ext or path.name}': not a document, table, code, subtitle, "
                          f"media or archive file that Studyvisual can read")


def can_read(path: Path) -> tuple[bool, str]:
    """Quick check used when collecting input files (no extraction)."""
    from . import formats as F
    ext = path.suffix.lower()
    if path.name.lower() in SKIP_NAMES or path.name.startswith("~$"):
        return False, "system or lock file"
    if _reader(ext, path.name)[0] is not None or F.is_archive(path):
        return True, ""
    if ext in KNOWN_UNSUPPORTED:
        return False, KNOWN_UNSUPPORTED[ext]
    real = F.sniff(path)
    if real in KNOWN_UNSUPPORTED:
        return False, KNOWN_UNSUPPORTED[real]
    if real and (_reader(real)[0] is not None or real in F.ARCHIVE_EXT):
        return True, ""
    return False, f"unsupported binary format '{ext or path.name}'"
