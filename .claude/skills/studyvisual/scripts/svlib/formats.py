"""Readers for every other file type a course can come in.

Each reader returns the same shape as the core readers in extract.py. Locators stay honest:
- paged formats (e-books, XPS, converted Office/Apple/OpenDocument files) cite PDF pages;
- spreadsheets cite a sheet and row range ("sheet:Data:1-60");
- code and data files cite line ranges ("lines 1-80");
- notebooks cite cells ("cell 4");
- subtitles and transcripts cite time ranges ("time:00:02:00-00:04:00").

Optional tools, never required: LibreOffice (legacy and non-Microsoft office files), FFmpeg (subtitle tracks
inside videos), faster-whisper or openai-whisper (local transcription of audio/video).
"""
from __future__ import annotations

import csv
import email
import email.policy
import html
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

from .extract import (DOCX_BLOCK_CHARS, KNOWN_UNSUPPORTED, ExtractionError, _blocks_from_paragraphs, _summary, _unit,
                      extract_pdf, extract_text)

# ----------------------------------------------------------------------------- extension tables

PYMUPDF_DOC_EXT = {".epub": "ebook", ".mobi": "ebook", ".fb2": "ebook", ".xps": "xps", ".oxps": "xps",
                   ".cbz": "comic", ".svg": "svg"}
# LibreOffice converts these to PDF (document/presentation families) or XLSX (spreadsheets).
LO_DOCUMENT_EXT = {".doc", ".dot", ".rtf", ".odt", ".ott", ".fodt", ".wpd", ".wps", ".pages", ".abw", ".lwp",
                   ".sxw", ".hwp", ".pub", ".vsd", ".vsdx", ".odg", ".fodg"}
LO_PRESENTATION_EXT = {".ppt", ".pps", ".pot", ".odp", ".otp", ".fodp", ".key", ".sxi"}
LO_SPREADSHEET_EXT = {".xls", ".xlsb", ".xlt", ".numbers", ".fods", ".sxc", ".ots"}
XLSX_EXT = {".xlsx", ".xlsm", ".xltx", ".xltm"}
ODF_NATIVE_EXT = {".odt": "document", ".odp": "presentation", ".ods": "spreadsheet"}
CSV_EXT = {".csv", ".tsv", ".tab"}
HTML_EXT = {".html", ".htm", ".xhtml", ".shtml"}
MHT_EXT = {".mht", ".mhtml"}
EMAIL_EXT = {".eml"}
NOTEBOOK_EXT = {".ipynb"}
SUBTITLE_EXT = {".srt", ".vtt", ".sbv"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma", ".amr"}
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".m4v", ".mpg", ".mpeg", ".3gp"}
ARCHIVE_EXT = {".zip", ".tar", ".tgz", ".tbz2", ".txz", ".gz", ".bz2", ".xz"}
PROSE_TEXT_EXT = {".tex", ".bib", ".rst", ".org", ".adoc", ".asciidoc", ".textile", ".wiki", ".rtx", ".nfo"}
CODE_LANG = {
    ".py": "Python", ".pyw": "Python", ".java": "Java", ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++",
    ".cxx": "C++", ".hpp": "C++", ".hh": "C++", ".cs": "C#", ".js": "JavaScript", ".mjs": "JavaScript",
    ".cjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go",
    ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".swift": "Swift", ".kt": "Kotlin", ".kts": "Kotlin",
    ".scala": "Scala", ".m": "MATLAB/Objective-C", ".r": "R", ".jl": "Julia", ".lua": "Lua", ".dart": "Dart",
    ".pl": "Perl", ".hs": "Haskell", ".ml": "OCaml", ".fs": "F#", ".ex": "Elixir", ".erl": "Erlang",
    ".clj": "Clojure", ".lisp": "Lisp", ".scm": "Scheme", ".rkt": "Racket", ".pas": "Pascal", ".f90": "Fortran",
    ".f": "Fortran", ".for": "Fortran", ".cob": "COBOL", ".asm": "Assembly", ".s": "Assembly", ".vhd": "VHDL",
    ".vhdl": "VHDL", ".v": "Verilog", ".sv": "SystemVerilog", ".sql": "SQL", ".sh": "Shell", ".bash": "Shell",
    ".zsh": "Shell", ".ps1": "PowerShell", ".bat": "Batch", ".cmd": "Batch", ".vb": "Visual Basic",
    ".pro": "Prolog", ".sas": "SAS", ".do": "Stata", ".nb": "Mathematica", ".wl": "Mathematica", ".mat": None,
    ".css": "CSS", ".scss": "SCSS", ".json": "JSON", ".jsonl": "JSON", ".geojson": "JSON", ".xml": "XML",
    ".yaml": "YAML", ".yml": "YAML", ".toml": "TOML", ".ini": "INI", ".cfg": "config", ".conf": "config",
    ".properties": "config", ".env.example": "config", ".log": "log", ".gradle": "Gradle", ".cmake": "CMake",
    ".mk": "Make", ".dockerfile": "Dockerfile", ".proto": "Protocol Buffers", ".graphql": "GraphQL",
    ".sol": "Solidity", ".ino": "Arduino", ".qml": "QML", ".glsl": "GLSL", ".hlsl": "HLSL", ".cu": "CUDA",
}
CODE_LANG = {k: v for k, v in CODE_LANG.items() if v}
CODE_NAMES = {"makefile": "Make", "dockerfile": "Dockerfile", "cmakelists.txt": "CMake", "readme": None}
EXTRA_IMAGE_EXT = {".gif", ".jp2", ".jpx", ".j2k", ".pnm", ".pbm", ".pgm", ".ppm", ".pam", ".psd", ".jxr"}

KNOWN_UNSUPPORTED_MORE = KNOWN_UNSUPPORTED  # defined in extract.py (no circular import)

LINE_BLOCK = 80          # lines per code unit
SHEET_ROWS = 60          # rows per spreadsheet unit
SUBTITLE_WINDOW = 120.0  # seconds per transcript unit


def handled_extensions() -> set[str]:
    return (set(PYMUPDF_DOC_EXT) | LO_DOCUMENT_EXT | LO_PRESENTATION_EXT | LO_SPREADSHEET_EXT | XLSX_EXT
            | set(ODF_NATIVE_EXT) | CSV_EXT | HTML_EXT | MHT_EXT | EMAIL_EXT | NOTEBOOK_EXT | SUBTITLE_EXT
            | AUDIO_EXT | VIDEO_EXT | PROSE_TEXT_EXT | set(CODE_LANG) | EXTRA_IMAGE_EXT)


def _doc(fmt: str, units: list[dict], title: str, warnings: list[str], meta: dict | None = None,
         outline: list | None = None) -> dict:
    return {"format": fmt, "units": units, "outline": outline or [], "title": title,
            "metadata": meta or {}, "extraction": _summary(units, warnings)}


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1254", "cp1256", "latin-1"):
        try:
            txt = raw.decode(enc)
            if enc == "utf-16" and not raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return txt
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


# ----------------------------------------------------------------------------- PyMuPDF document types

def extract_pymupdf_doc(path: Path, ocr: str = "auto", **_) -> dict:
    fmt = PYMUPDF_DOC_EXT[path.suffix.lower()]
    data = extract_pdf(path, ocr=ocr)
    data["format"] = fmt
    data["metadata"]["family"] = "document"
    w = data["extraction"]["warnings"]
    if fmt == "ebook":
        w.insert(0, "e-book pages are laid out by PyMuPDF at a fixed page size; the page numbers differ from an "
                    "e-reader's, but they are stable for this file")
    if fmt == "comic":
        w.insert(0, "comic book archive: pages are images and need OCR")
    return data


# ----------------------------------------------------------------------------- LibreOffice conversion

def find_soffice() -> str | None:
    for name in ("soffice", "libreoffice", "soffice.exe"):
        p = shutil.which(name)
        if p:
            return p
    for cand in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                 r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                 "/Applications/LibreOffice.app/Contents/MacOS/soffice",
                 "/usr/bin/soffice", "/usr/lib/libreoffice/program/soffice", "/opt/libreoffice/program/soffice"):
        if os.path.exists(cand):
            return cand
    return None


def lo_convert(path: Path, target: str, work_dir: Path | None = None, timeout: int = 240) -> Path:
    """Convert with LibreOffice in headless mode, using a private profile so a running LibreOffice is not
    disturbed. Macros are not run. Returns the converted file inside work_dir."""
    soffice = find_soffice()
    if not soffice:
        raise ExtractionError(f"{path.suffix} files need LibreOffice (free) to be read: install it from "
                              f"libreoffice.org, or export the file as PDF")
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="sv-lo-"))
    work.mkdir(parents=True, exist_ok=True)
    job = Path(tempfile.mkdtemp(prefix="job-", dir=work))
    src = job / f"input{path.suffix.lower()}"  # plain ASCII name: avoids quoting/encoding problems
    shutil.copyfile(path, src)
    profile = (job / "profile").resolve().as_uri()
    cmd = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--nologo",
           "--nodefault", "--nolockcheck", "--convert-to", target, "--outdir", str(job), str(src)]
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as e:
        raise ExtractionError(f"LibreOffice took longer than {timeout} s to convert the file") from e
    out = job / f"input.{target.split(':')[0]}"
    if not out.exists() or out.stat().st_size == 0:
        raise ExtractionError("LibreOffice could not convert this file; it may be damaged, password-protected "
                              "or in a version LibreOffice does not read. Export it as PDF instead")
    final = work / f"{job.name}.{target.split(':')[0]}"
    shutil.move(str(out), final)
    shutil.rmtree(job, ignore_errors=True)
    return final


OLE_EXT = {".doc", ".dot", ".ppt", ".pps", ".pot", ".xls", ".xlt", ".vsd", ".pub", ".wps", ".hwp", ".sxw", ".sxi",
           ".sxc", ".lwp"}
ZIP_CONTAINER_EXT = {".odt", ".ott", ".odp", ".otp", ".ods", ".ots", ".odg", ".pages", ".key", ".numbers", ".vsdx",
                     ".xlsb"}


def check_container(path: Path) -> None:
    """LibreOffice imports anything it cannot parse as plain text, so check the file really is what its
    extension says before converting it."""
    ext = path.suffix.lower()
    with open(path, "rb") as fh:
        head = fh.read(512)
    if ext in OLE_EXT and ext not in (".lwp", ".sxw", ".sxi", ".sxc", ".hwp") and \
            (not head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1") or path.stat().st_size < 1536):
        raise ExtractionError(f"not a real {ext} file (no Office header); it may be damaged or renamed")
    if ext in ZIP_CONTAINER_EXT and not zipfile.is_zipfile(path):
        raise ExtractionError(f"not a real {ext} file (not a ZIP package); it may be damaged or renamed")
    if ext == ".rtf" and not head.lstrip().startswith(b"{\\rtf"):
        raise ExtractionError("not a real .rtf file")


def extract_via_pdf(path: Path, ocr: str = "auto", work_dir: Path | None = None, family: str = "document",
                    **_) -> dict:
    ext = path.suffix.lower()
    check_container(path)
    pdf = lo_convert(path, "pdf", work_dir)
    data = extract_pdf(pdf, ocr=ocr)
    if data["extraction"]["units_with_text"] == 0 and ext in (".odt", ".odp", ".rtf"):
        # LibreOffice rendered nothing readable: the plain reader still gets the text (without pages).
        native = extract_rtf_native(path) if ext == ".rtf" else extract_odf_native(path)
        if native["extraction"]["units_with_text"]:
            native["extraction"]["warnings"].insert(0, "the LibreOffice conversion had no text; read the file "
                                                       "directly instead")
            os.remove(pdf)
            return native
    if data["extraction"]["units_with_text"] == 0 and not any(u["status"] == "ocr_needed" for u in data["units"]):
        os.remove(pdf)
        raise ExtractionError("LibreOffice opened the file but found no text in it; it may be damaged or not a "
                              f"real {ext} file")
    data["format"] = path.suffix.lower().lstrip(".")
    data["metadata"]["family"] = family
    data["metadata"]["converted_with"] = "LibreOffice"
    data["converted_pdf"] = str(pdf)
    data["extraction"]["warnings"].insert(0, "converted to PDF with LibreOffice; page numbers are those of the "
                                             "converted PDF, which may differ slightly from the original layout")
    if data["title"] in ("input", "") or data["title"].startswith("input"):
        data["title"] = path.stem
    return data


# ----------------------------------------------------------------------------- spreadsheets

_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_XR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _col_index(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]*", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n


def _xlsx_sheets(path: Path) -> list[tuple[str, list[list[str]]]]:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{_X}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_X}t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {}
        if "xl/_rels/workbook.xml.rels" in names:
            for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(f"{_PR}Relationship"):
                tgt = r.get("Target", "")
                rels[r.get("Id")] = tgt.lstrip("/") if tgt.startswith("/") else "xl/" + tgt
        out = []
        for i, sh in enumerate(wb.iter(f"{_X}sheet")):
            target = rels.get(sh.get(f"{_XR}id")) or f"xl/worksheets/sheet{i + 1}.xml"
            if target not in names:
                continue
            rows = []
            for row in ET.fromstring(z.read(target)).iter(f"{_X}row"):
                cells: dict[int, str] = {}
                for c in row.iter(f"{_X}c"):
                    t, v = c.get("t"), c.find(f"{_X}v")
                    if t == "s" and v is not None and (v.text or "").isdigit() and int(v.text) < len(shared):
                        val = shared[int(v.text)]
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{_X}t"))
                    elif t == "b" and v is not None:
                        val = "TRUE" if v.text == "1" else "FALSE"
                    else:
                        val = v.text if v is not None and v.text is not None else ""
                    if val.strip():
                        cells[_col_index(c.get("r", "A")) if c.get("r") else len(cells) + 1] = val.strip()
                if cells:
                    width = max(cells)
                    rows.append([cells.get(k, "") for k in range(1, width + 1)])
                else:
                    rows.append([])
            out.append((sh.get("name") or f"Sheet{i + 1}", rows))
    return out


_T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_TX = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_OO = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_DR = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
_PRES = "{urn:oasis:names:tc:opendocument:xmlns:presentation:1.0}"


def _odf_text(el) -> str:
    """Text of an ODF element, honouring <text:s/>, <text:tab/> and <text:line-break/>."""
    parts = [el.text or ""]
    for ch in el:
        tag = ch.tag
        if tag == f"{_TX}s":
            parts.append(" " * int(ch.get(f"{_TX}c", "1")))
        elif tag == f"{_TX}tab":
            parts.append("\t")
        elif tag == f"{_TX}line-break":
            parts.append("\n")
        else:
            parts.append(_odf_text(ch))
        parts.append(ch.tail or "")
    return "".join(parts)


def _ods_sheets(path: Path) -> list[tuple[str, list[list[str]]]]:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("content.xml"))
    out = []
    for tbl in root.iter(f"{_T}table"):
        rows = []
        for row in tbl.iter(f"{_T}table-row"):
            vals = []
            for c in row:
                if c.tag not in (f"{_T}table-cell", f"{_T}covered-table-cell"):
                    continue
                txt = "\n".join(_odf_text(p) for p in c.iter(f"{_TX}p")).strip()
                rep = min(int(c.get(f"{_T}number-columns-repeated", "1")), 200)
                vals.extend([txt] * (rep if txt else min(rep, 1)))
            while vals and not vals[-1]:
                vals.pop()
            rep_rows = min(int(row.get(f"{_T}number-rows-repeated", "1")), 1 if not vals else 50)
            rows.extend([vals] * rep_rows)
        while rows and not rows[-1]:
            rows.pop()
        out.append((tbl.get(f"{_T}name") or f"Sheet{len(out) + 1}", rows))
    return out


def _sheet_units(sheets: list[tuple[str, list[list[str]]]]) -> list[dict]:
    units = []
    for name, rows in sheets:
        numbered = [(i + 1, r) for i, r in enumerate(rows) if any(x.strip() for x in r)]
        if not numbered:
            continue
        header = numbered[0]
        for k in range(0, len(numbered), SHEET_ROWS):
            chunk = numbered[k:k + SHEET_ROWS]
            lines = [" | ".join(r) for _, r in chunk]
            if k and header[1]:
                lines.insert(0, "[" + " | ".join(header[1]) + "]")  # repeat the header row for context
            a, b = chunk[0][0], chunk[-1][0]
            n = len(units) + 1
            units.append(_unit(n, f"sheet:{name}:{a}-{b}", "sheet", "\n".join(lines), heading=name, section=name))
    return units


def extract_spreadsheet(path: Path, work_dir: Path | None = None, **_) -> dict:
    ext = path.suffix.lower()
    warnings = ["spreadsheet: citations use sheet and row ranges; formulas show their last saved values"]
    try:
        if ext in XLSX_EXT:
            sheets = _xlsx_sheets(path)
        elif ext == ".ods":
            sheets = _ods_sheets(path)
        else:
            check_container(path)
            sheets = _xlsx_sheets(lo_convert(path, "xlsx:Calc MS Excel 2007 XML", work_dir))
            warnings.append("converted to XLSX with LibreOffice")
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise ExtractionError(f"cannot read the spreadsheet ({type(e).__name__}: {e}); the file may be damaged") from e
    units = _sheet_units(sheets)
    if not units:
        units = [_unit(1, "sheet:-:1-1", "sheet", "", status="empty")]
    outline, seen = [], set()
    for u in units:
        if u["heading"] not in seen:
            seen.add(u["heading"])
            outline.append({"level": 1, "title": u["heading"], "page": u["page"]})
    return _doc(ext.lstrip("."), units, path.stem, warnings,
                {"family": "spreadsheet", "sheets": [n for n, _ in sheets]}, outline)


def extract_csv(path: Path, **_) -> dict:
    text = _decode(path.read_bytes())
    sample = text[:20000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() in (".tsv", ".tab") else csv.excel
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    units = _sheet_units([(path.stem, rows)])
    if not units:
        units = [_unit(1, f"sheet:{path.stem}:1-1", "sheet", "", status="empty")]
    return _doc(path.suffix.lower().lstrip("."), units, path.stem,
                ["table: citations use row ranges"], {"family": "spreadsheet", "rows": len(rows)})


# ----------------------------------------------------------------------------- OpenDocument without LibreOffice

def extract_odf_native(path: Path, **_) -> dict:
    """Plain reading of .odt/.odp content.xml (used when LibreOffice is not installed)."""
    family = ODF_NATIVE_EXT[path.suffix.lower()]
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("content.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as e:
        raise ExtractionError(f"cannot read the OpenDocument file ({type(e).__name__}: {e})") from e
    body = root.find(f"{_OO}body")
    if family == "presentation":
        units = []
        for i, pg in enumerate(body.iter(f"{_DR}page")):
            if pg.find(f".//{_PRES}notes") is not None:
                for notes in pg.findall(f".//{_PRES}notes"):
                    notes.clear()
            paras = [_odf_text(p).strip() for p in pg.iter(f"{_TX}p")]
            paras = [p for p in paras if p]
            units.append(_unit(i + 1, f"slide {i + 1}", "slide", "\n".join(paras), heading=paras[0] if paras else "",
                               status="ok" if paras else "empty"))
        title = next((u["heading"] for u in units if u["heading"]), path.stem)
        return _doc("odp", units, title, ["read without LibreOffice: slide text only, no layout"],
                    {"family": "presentation", "slides": len(units)})
    paras = []
    for el in body.iter():
        if el.tag == f"{_TX}h":
            paras.append((f"Heading {el.get(f'{_TX}outline-level', '1')}", _odf_text(el)))
        elif el.tag == f"{_TX}p":
            paras.append(("", _odf_text(el)))
    units, outline, title = _blocks_from_paragraphs(paras, "block")
    return _doc("odt", units, title or path.stem,
                ["read without LibreOffice: no fixed pages, citations use block numbers (¶ n)"],
                {"family": "document"}, outline)


def extract_rtf_native(path: Path, **_) -> dict:
    """Minimal RTF reader (used when LibreOffice is not installed): text and \\uN escapes, no tables."""
    raw = path.read_bytes().decode("latin-1")
    if not raw.startswith("{\\rtf"):
        raise ExtractionError("not an RTF file")
    out, i, depth, skip_depth = [], 0, 0, None
    destinations = ("fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer",
                    "listtable", "listoverridetable", "rsidtbl", "generator", "xmlnstbl", "themedata",
                    "datastore", "latentstyles", "colorschememapping")
    while i < len(raw):
        ch = raw[i]
        if ch == "{":
            depth += 1
            i += 1
            m = re.match(r"\\\*?\\?([a-z]+)", raw[i:i + 40])
            if skip_depth is None and (raw[i:i + 2] == "\\*" or (m and m.group(1) in destinations)):
                skip_depth = depth
            continue
        if ch == "}":
            if skip_depth == depth:
                skip_depth = None
            depth -= 1
            i += 1
            continue
        if ch == "\\":
            m = re.match(r"\\([a-z]+)(-?\d+)? ?|\\'([0-9a-f]{2})|\\(.)", raw[i:], re.I)
            if not m:
                i += 1
                continue
            i += m.end()
            if skip_depth is not None:
                continue
            word, num, hexv, sym = m.groups()
            if hexv:
                out.append(bytes([int(hexv, 16)]).decode("cp1252", errors="replace"))
            elif sym:
                out.append({"~": " ", "_": "-", "-": ""}.get(sym, sym if sym in "\\{}" else ""))
            elif word in ("par", "line", "sect", "page"):
                out.append("\n")
            elif word == "tab":
                out.append("\t")
            elif word == "u" and num:
                out.append(chr(int(num) % 65536))
                if raw[i:i + 1] == "?":
                    i += 1
                elif raw[i:i + 4].startswith("\\'"):
                    i += 4
            continue
        if skip_depth is None and ch not in "\r\n":
            out.append(ch)
        i += 1
    text = "".join(out)
    paras = [("", p) for p in re.split(r"\n\s*\n|\n", text)]
    units, outline, title = _blocks_from_paragraphs(paras, "block")
    return _doc("rtf", units, title or path.stem,
                ["RTF read without LibreOffice: text only, citations use block numbers (¶ n)"], {"family": "document"},
                outline)


# ----------------------------------------------------------------------------- HTML, MHT, e-mail

class _HTMLText(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer", "iframe"}
    BLOCK = {"p", "div", "li", "tr", "br", "section", "article", "blockquote", "pre", "dd", "dt", "figcaption",
             "table", "ul", "ol", "header", "main", "aside", "td", "th"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paras: list[tuple[str, str]] = []
        self.buf: list[str] = []
        self.skip = 0
        self.head_level = None
        self.pre = 0
        self.title = ""
        self._in_title = False

    def flush(self, style=""):
        text = "".join(self.buf)
        text = text if self.pre else re.sub(r"[ \t\r\f\v]+", " ", text)
        text = "\n".join(ln.rstrip() for ln in text.split("\n")).strip("\n")
        if text.strip():
            self.paras.append((style, text if self.pre else text.strip()))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self.skip += 1
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.flush()
            self.head_level = int(tag[1])
        elif tag in self.BLOCK:
            self.flush()
            if tag == "pre":
                self.pre += 1
            if tag in ("td", "th"):
                self.buf.append("")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if re.fullmatch(r"h[1-6]", tag) and self.head_level:
            self.flush(f"Heading {min(self.head_level, 3)}")
            self.head_level = None
        elif tag in self.BLOCK:
            self.flush()
            if tag == "pre":
                self.pre = max(0, self.pre - 1)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if not self.skip:
            self.buf.append(data)


def _html_doc(markup: str, title_fallback: str, fmt: str, warnings: list[str]) -> dict:
    p = _HTMLText()
    try:
        p.feed(markup)
        p.close()
    except Exception as e:  # html.parser is forgiving; this is a last resort
        warnings.append(f"HTML parse problem: {e}")
    p.flush()
    units, outline, title = _blocks_from_paragraphs(p.paras, "block")
    title = html.unescape(p.title).strip() or title or title_fallback
    return _doc(fmt, units, title, ["web page: citations use block numbers (¶ n)"] + warnings,
                {"family": "document"}, outline)


def extract_html(path: Path, **_) -> dict:
    raw = path.read_bytes()
    m = re.search(rb'<meta[^>]+charset=["\']?([A-Za-z0-9_-]+)', raw[:4000], re.I)
    try:
        markup = raw.decode(m.group(1).decode()) if m else _decode(raw)
    except (LookupError, UnicodeDecodeError):
        markup = _decode(raw)
    return _html_doc(markup, path.stem, "html", [])


def _message_body(msg) -> tuple[str, str, list[str]]:
    """(kind, body, attachment names) - prefers text/html, then text/plain."""
    html_part = plain_part = None
    attachments = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.is_multipart():
            continue
        disp = (part.get_content_disposition() or "").lower()
        ctype = part.get_content_type()
        if disp == "attachment" or (part.get_filename() and ctype not in ("text/html", "text/plain")):
            attachments.append(part.get_filename() or ctype)
            continue
        try:
            content = part.get_content()
        except Exception:
            payload = part.get_payload(decode=True) or b""
            content = _decode(payload)
        if ctype == "text/html" and html_part is None:
            html_part = content
        elif ctype == "text/plain" and plain_part is None:
            plain_part = content
    if html_part is not None:
        return "html", html_part, attachments
    return "plain", plain_part or "", attachments


def extract_mht(path: Path, **_) -> dict:
    msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    kind, body, _att = _message_body(msg)
    if kind != "html":
        raise ExtractionError("no HTML page found inside the .mht file")
    return _html_doc(body, path.stem, "mht", [])


def extract_eml(path: Path, **_) -> dict:
    msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    subject = str(msg.get("subject") or path.stem)
    header = f"From: {msg.get('from', '')}\nDate: {msg.get('date', '')}\nSubject: {subject}"
    kind, body, attachments = _message_body(msg)
    warnings = ["e-mail: citations use block numbers (¶ n)"]
    if attachments:
        warnings.append("attachments are not read from the e-mail; save them and add them as files: "
                        + ", ".join(attachments[:10]))
    if kind == "html":
        d = _html_doc(body, subject, "email", [])
        paras = [("", header)] + [("", u["text"]) for u in d["units"]]
    else:
        paras = [("", header)] + [("", b) for b in re.split(r"\n\s*\n", body)]
    units, outline, _t = _blocks_from_paragraphs(paras, "block")
    return _doc("email", units, subject, warnings, {"family": "document", "attachments": attachments}, outline)


# ----------------------------------------------------------------------------- code, data, notebooks, LaTeX

def code_language(path: Path) -> str | None:
    name = path.name.lower()
    if name in CODE_NAMES:
        return CODE_NAMES[name]
    return CODE_LANG.get(path.suffix.lower())


def extract_code(path: Path, **_) -> dict:
    text = _decode(path.read_bytes()).replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    units = []
    i = 0
    while i < len(lines):
        j = min(i + LINE_BLOCK, len(lines))
        # Prefer to end a block at a blank line or a top-level line, so functions are not cut in half.
        if j < len(lines):
            for k in range(j, max(i + LINE_BLOCK // 2, i + 1), -1):
                if not lines[k - 1].strip() or (k < len(lines) and lines[k] and not lines[k][0].isspace()):
                    j = k
                    break
        chunk = "\n".join(lines[i:j])
        n = len(units) + 1
        units.append(_unit(n, f"lines {i + 1}-{j}", "block", chunk, heading=path.name,
                           status="ok" if chunk.strip() else "empty"))
        i = j
    if not units:
        units = [_unit(1, "lines 1-1", "block", "", status="empty")]
    lang = code_language(path) or "text"
    return _doc("code", units, path.name, [f"{lang} source/data file: citations use line ranges"],
                {"family": "code", "language": lang, "lines": len(lines)})


def extract_prose(path: Path, **_) -> dict:
    """LaTeX, BibTeX, reStructuredText, Org, AsciiDoc...: paragraph blocks; LaTeX sectioning becomes headings."""
    data = extract_text(path)
    if path.suffix.lower() == ".tex":
        text = _decode(path.read_bytes())
        paras = []
        for block in re.split(r"\n\s*\n", text):
            b = block.strip()
            m = re.match(r"^\\(chapter|section|subsection|subsubsection)\*?\{(.+?)\}\s*$", b, re.S)
            if m:
                lvl = {"chapter": 1, "section": 1, "subsection": 2, "subsubsection": 3}[m.group(1)]
                paras.append((f"Heading {lvl}", m.group(2)))
            elif re.match(r"^\\title\{(.+?)\}", b):
                paras.append(("Title", re.match(r"^\\title\{(.+?)\}", b).group(1)))
            else:
                paras.append(("", b))
        units, outline, title = _blocks_from_paragraphs(paras, "block")
        data.update(units=units, outline=outline, title=title or path.stem,
                    extraction=_summary(units, ["LaTeX source: citations use block numbers (¶ n); math stays as written"]))
    data["format"] = path.suffix.lower().lstrip(".")
    data["metadata"]["family"] = "document"
    return data


def extract_notebook(path: Path, **_) -> dict:
    try:
        nb = json.loads(_decode(path.read_bytes()))
    except json.JSONDecodeError as e:
        raise ExtractionError(f"the notebook is not valid JSON ({e})") from e
    lang = ((nb.get("metadata") or {}).get("kernelspec") or {}).get("language") or \
           ((nb.get("metadata") or {}).get("language_info") or {}).get("name") or "Python"
    units, outline, heading = [], [], ""
    for i, cell in enumerate(nb.get("cells", []), 1):
        src = cell.get("source", "")
        src = "".join(src) if isinstance(src, list) else str(src)
        kind = cell.get("cell_type", "code")
        parts = [src]
        if kind == "markdown":
            m = re.search(r"^(#{1,3})\s+(.+)$", src, re.M)
            if m:
                heading = m.group(2).strip()
                outline.append({"level": len(m.group(1)), "title": heading, "page": len(units) + 1})
        elif kind == "code":
            outs = []
            for o in cell.get("outputs", []) or []:
                t = o.get("text") or (o.get("data") or {}).get("text/plain")
                if t:
                    outs.append("".join(t) if isinstance(t, list) else str(t))
            if outs:
                parts.append("Output:\n" + "\n".join(outs)[:2000])
        text = "\n".join(p for p in parts if p.strip())
        if not text.strip():
            continue
        units.append(_unit(i, f"cell {i}", "cell", text, heading=heading,
                           warnings=[] if kind != "code" else [f"{lang} code cell"]))
    if not units:
        units = [_unit(1, "cell 1", "cell", "", status="empty")]
    title = next((o["title"] for o in outline), path.stem)
    return _doc("notebook", units, title, ["Jupyter notebook: citations use cell numbers"],
                {"family": "code", "language": lang, "cells": len(nb.get("cells", []))}, outline)


# ----------------------------------------------------------------------------- subtitles, audio, video

_TS = r"(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}"


def _secs(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    parts = [float(p) for p in parts]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def _hms(s: float) -> str:
    s = int(s)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def parse_subtitles(text: str) -> list[tuple[float, float, str]]:
    cues = []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.split("\n") if l.strip()]
        for k, l in enumerate(lines):
            m = re.match(rf"\s*({_TS})\s*(?:-->|,)\s*({_TS})", l)
            if m:
                body = " ".join(lines[k + 1:])
                body = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", body).strip()  # <i>, <c.colour>, {\an8}
                if body:
                    cues.append((_secs(m.group(1)), _secs(m.group(3)), html.unescape(body)))
                break
    # Auto-captions repeat the previous line: drop exact repeats.
    out = []
    for c in cues:
        if not out or c[2] != out[-1][2]:
            out.append(c)
    return out


def _segment_units(cues: list[tuple[float, float, str]], status: str = "ok", warning: str = "") -> list[dict]:
    units, cur, start = [], [], None
    for a, b, txt in cues:
        if start is None:
            start = a
        cur.append((b, txt))
        if b - start >= SUBTITLE_WINDOW:
            n = len(units) + 1
            units.append(_unit(n, f"time:{_hms(start)}-{_hms(b)}", "segment", " ".join(t for _, t in cur),
                               status=status, warnings=[warning] if warning else []))
            cur, start = [], None
    if cur:
        n = len(units) + 1
        units.append(_unit(n, f"time:{_hms(start)}-{_hms(cur[-1][0])}", "segment", " ".join(t for _, t in cur),
                           status=status, warnings=[warning] if warning else []))
    return units


def extract_subtitles(path: Path, **_) -> dict:
    cues = parse_subtitles(_decode(path.read_bytes()))
    if not cues:
        raise ExtractionError("no timed captions found in the subtitle file")
    units = _segment_units(cues)
    return _doc("subtitles", units, path.stem, ["transcript: citations use time ranges"],
                {"family": "transcript", "cues": len(cues), "duration": _hms(cues[-1][1])})


def _ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def _embedded_subtitles(path: Path) -> list[tuple[float, float, str]]:
    ff = _ffmpeg()
    if not ff:
        return []
    try:
        r = subprocess.run([ff, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:s:0", "-f", "srt", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    except (subprocess.TimeoutExpired, OSError):
        return []
    return parse_subtitles(r.stdout.decode("utf-8", errors="replace")) if r.returncode == 0 else []


def _transcribe(path: Path) -> tuple[list[tuple[float, float, str]], str]:
    """Local speech-to-text with faster-whisper or openai-whisper, when the user installed one."""
    model_name = os.environ.get("SV_WHISPER_MODEL", "small")
    try:
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel(model_name, device="auto", compute_type="int8")
        segments, info = model.transcribe(str(path), vad_filter=True)
        return [(s.start, s.end, s.text.strip()) for s in segments if s.text.strip()], f"faster-whisper {model_name}"
    except ImportError:
        pass
    try:
        import whisper  # type: ignore
        model = whisper.load_model(model_name)
        res = model.transcribe(str(path))
        return [(s["start"], s["end"], s["text"].strip()) for s in res.get("segments", []) if s["text"].strip()], \
            f"openai-whisper {model_name}"
    except ImportError:
        return [], ""


def transcriber_available() -> str | None:
    import importlib.util
    for mod in ("faster_whisper", "whisper"):
        if importlib.util.find_spec(mod):
            return mod
    return None


def extract_media(path: Path, **_) -> dict:
    ext = path.suffix.lower()
    fmt = "video" if ext in VIDEO_EXT else "audio"
    for sib in (path.with_suffix(".srt"), path.with_suffix(".vtt")):
        if sib.exists():
            raise ExtractionError(f"use the subtitle file next to it ({sib.name}); it is read on its own")
    if fmt == "video":
        cues = _embedded_subtitles(path)
        if cues:
            return _doc("video", _segment_units(cues), path.stem,
                        ["text from the subtitle track inside the video; citations use time ranges"],
                        {"family": "transcript", "transcript": "embedded subtitles", "duration": _hms(cues[-1][1])})
    if transcriber_available():
        try:
            cues, engine = _transcribe(path)
        except Exception as e:
            raise ExtractionError(f"transcription failed ({type(e).__name__}: {e})") from e
        if not cues:
            raise ExtractionError("no speech was recognised in the recording")
        units = _segment_units(cues, status="transcribed",
                               warning="automatic transcript; check it against the recording")
        return _doc(fmt, units, path.stem, [f"transcribed locally with {engine}; citations use time ranges"],
                    {"family": "transcript", "transcript": engine, "duration": _hms(cues[-1][1])})
    raise ExtractionError(f"{fmt} needs a transcript: add the lecture's subtitles (.srt/.vtt) next to it, or "
                          "install a local transcriber (pip install faster-whisper; it downloads a speech model on "
                          "first use)")


# ----------------------------------------------------------------------------- archives

MAX_ARCHIVE_FILES = 5000
MAX_ARCHIVE_BYTES = 2 * 1024 ** 3
MAX_RATIO = 200


def is_archive(path: Path) -> bool:
    name = path.name.lower()
    return path.suffix.lower() in ARCHIVE_EXT or name.endswith((".tar.gz", ".tar.bz2", ".tar.xz"))


def _safe_member(name: str) -> str | None:
    name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return None
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    if any(p.startswith(("__MACOSX", "._")) for p in parts) or parts[-1] in ("Thumbs.db", ".DS_Store"):
        return None
    return "/".join(parts)


def unpack_archive(path: Path, dest: Path) -> tuple[list[tuple[Path, str]], list[str]]:
    """Unpack into dest without trusting member names. Returns [(file, name inside archive)], warnings."""
    import bz2
    import gzip
    import lzma
    import tarfile
    dest.mkdir(parents=True, exist_ok=True)
    out, warnings, total = [], [], 0

    def write(name: str, data_iter, size: int) -> None:
        nonlocal total
        safe = _safe_member(name)
        if safe is None:
            warnings.append(f"skipped unsafe or system entry '{name}'")
            return
        if len(out) >= MAX_ARCHIVE_FILES or total + size > MAX_ARCHIVE_BYTES:
            warnings.append(f"skipped '{name}': archive limits reached ({MAX_ARCHIVE_FILES} files / 2 GB)")
            return
        target = (dest / safe).resolve()
        if dest.resolve() not in target.parents:
            warnings.append(f"skipped unsafe entry '{name}'")
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        written = 0
        with open(target, "wb") as fh:
            for chunk in data_iter:
                written += len(chunk)
                if total + written > MAX_ARCHIVE_BYTES:
                    break
                fh.write(chunk)
        total += written
        out.append((target, safe))

    def chunks(fh):
        while True:
            b = fh.read(1 << 20)
            if not b:
                return
            yield b

    low = path.name.lower()
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    if info.flag_bits & 0x1:
                        warnings.append(f"skipped encrypted entry '{info.filename}'")
                        continue
                    if info.compress_size and info.file_size / max(info.compress_size, 1) > MAX_RATIO \
                            and info.file_size > 50 * 1024 ** 2:
                        warnings.append(f"skipped '{info.filename}': suspicious compression ratio")
                        continue
                    name = info.filename
                    if not (info.flag_bits & 0x800):  # not flagged UTF-8: often cp437 holding cp1254/cp1256 bytes
                        try:
                            raw = name.encode("cp437")
                            for enc in ("utf-8", "cp1254", "cp1256"):
                                try:
                                    name = raw.decode(enc)
                                    break
                                except UnicodeDecodeError:
                                    continue
                        except UnicodeEncodeError:
                            pass
                    with z.open(info) as fh:
                        write(name, chunks(fh), info.file_size)
        elif tarfile.is_tarfile(path):
            with tarfile.open(path) as t:
                for m in t:
                    if not m.isfile():
                        if m.issym() or m.islnk():
                            warnings.append(f"skipped link '{m.name}'")
                        continue
                    fh = t.extractfile(m)
                    if fh is not None:
                        write(m.name, chunks(fh), m.size)
        elif low.endswith((".gz", ".bz2", ".xz")):
            opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}[Path(low).suffix]
            with opener(path, "rb") as fh:
                write(Path(path.name).stem, chunks(fh), 0)
        else:
            raise ExtractionError("not a readable archive")
    except (zipfile.BadZipFile, OSError, EOFError, lzma.LZMAError) as e:
        raise ExtractionError(f"cannot open the archive ({type(e).__name__}: {e})") from e
    return out, warnings


# ----------------------------------------------------------------------------- content sniffing

def sniff(path: Path) -> str | None:
    """Real type from the file's content, for wrong or missing extensions. Returns an extension or None."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(8192)
    except OSError:
        return None
    if head.startswith(b"%PDF"):
        return ".pdf"
    if head.startswith(b"{\\rtf"):
        return ".rtf"
    if head.startswith(b"\xd0\xcf\x11\xe0"):  # OLE2: legacy Office; LibreOffice sorts out which one
        return ".doc"
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                if "mimetype" in names:
                    mt = z.read("mimetype").decode("ascii", "ignore").strip()
                    return {"application/epub+zip": ".epub",
                            "application/vnd.oasis.opendocument.text": ".odt",
                            "application/vnd.oasis.opendocument.presentation": ".odp",
                            "application/vnd.oasis.opendocument.spreadsheet": ".ods"}.get(mt, ".zip")
                if "word/document.xml" in names:
                    return ".docx"
                if "ppt/presentation.xml" in names:
                    return ".pptx"
                if "xl/workbook.xml" in names:
                    return ".xlsx"
                if any(n.endswith(".iwa") for n in names) or "Index/Document.iwa" in names:
                    return ".pages"
                return ".zip"
        except zipfile.BadZipFile:
            return None
    for sig, ext in ((b"\x89PNG", ".png"), (b"\xff\xd8\xff", ".jpg"), (b"GIF8", ".gif"), (b"II*\x00", ".tif"),
                     (b"MM\x00*", ".tif"), (b"BM", ".bmp"), (b"ID3", ".mp3"), (b"fLaC", ".flac"),
                     (b"OggS", ".ogg"), (b"\x1a\x45\xdf\xa3", ".mkv"), (b"\x1f\x8b", ".gz"),
                     (b"BZh", ".bz2"), (b"\xfd7zXZ", ".xz"), (b"7z\xbc\xaf", ".7z"), (b"Rar!", ".rar")):
        if head.startswith(sig):
            return ext
    if head[4:8] == b"ftyp":
        return ".m4a" if head[8:11] == b"M4A" else ".mp4"
    if head[:4] == b"RIFF" and head[8:12] in (b"WAVE", b"AVI ", b"WEBP"):
        return {b"WAVE": ".wav", b"AVI ": ".avi", b"WEBP": ".webp"}[head[8:12]]
    if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return None
    txt = _decode(head).lstrip().lower()
    if txt.startswith(("<!doctype html", "<html")):
        return ".html"
    if re.match(r"^(mime-version|from|received|return-path|delivered-to):", txt) and "\nsubject:" in txt:
        return ".eml"
    if txt.startswith("webvtt") or re.match(rf"^\d+\s*\n{_TS}\s*-->", txt):
        return ".vtt" if txt.startswith("webvtt") else ".srt"
    if txt.startswith(("{", "[")) and '"cells"' in txt and '"nbformat"' in txt:
        return ".ipynb"
    return ".txt"
