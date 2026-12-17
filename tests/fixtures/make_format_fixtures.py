"""Synthetic files in every additional format Studyvisual reads. All content is invented for tests.

LibreOffice-made files (.doc, .ppt, .odt, .odp, .xls) and the FFmpeg-made video are only built when those
tools are installed; build_all() reports what it could not build.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tarfile
import wave
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / ".claude" / "skills" / "studyvisual" / "scripts"))

import make_fixtures  # noqa: E402

QUICK = "Quicksort picks a pivot and partitions the array around it."
HASH = "A hash table maps keys to buckets with a hash function."


def _manifest(mime: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:'
            'opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
            f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/>'
            '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>')


def _zip(path: Path, files: dict[str, bytes | str], stored_first: str | None = None) -> Path:
    if stored_first == "mimetype" and "content.xml" in files:
        files["META-INF/manifest.xml"] = _manifest(files["mimetype"])
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        if stored_first:
            z.writestr(zipfile.ZipInfo(stored_first), files.pop(stored_first), compress_type=zipfile.ZIP_STORED)
        for name, data in files.items():
            z.writestr(name, data)
    return path


def rtf(path: Path) -> Path:
    # Turkish letters as \uN escapes, a heading and two paragraphs, plus a font table that must be skipped.
    body = (r"{\rtf1\ansi\deff0{\fonttbl{\f0 Times New Roman;}}{\info{\title hidden}}"
            r"\pard\b Sorting notes\b0\par\par "
            r"Quicksort picks a pivot and partitions the array around it.\par\par "
            r"Birle\u351?tirmeli s\u305?ralama (merge sort) kararl\u305?d\u305?r.\par}")
    path.write_text(body, encoding="ascii")
    return path


def odt_native(path: Path) -> Path:
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')
    content = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns}><office:body><office:text>'
               '<text:h text:outline-level="1">Hashing</text:h>'
               f'<text:p>{HASH}</text:p><text:p>Load factor<text:s/>is n/m.</text:p>'
               '</office:text></office:body></office:document-content>')
    return _zip(path, {"mimetype": "application/vnd.oasis.opendocument.text", "content.xml": content},
                stored_first="mimetype")


def odp_native(path: Path) -> Path:
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
          'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0" '
          'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"')
    frame = '<draw:frame svg:x="1cm" svg:y="2cm" svg:width="24cm" svg:height="6cm"><draw:text-box>'
    pages = "".join(f'<draw:page draw:name="p{i}">{frame}<text:p>{t}</text:p>'
                    f'</draw:text-box></draw:frame><presentation:notes>{frame}'
                    f'<text:p>SPEAKER NOTE {i}</text:p></draw:text-box></draw:frame></presentation:notes></draw:page>'
                    for i, t in enumerate(["Hash tables", HASH], 1))
    content = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns}><office:body>'
               f'<office:presentation>{pages}</office:presentation></office:body></office:document-content>')
    return _zip(path, {"mimetype": "application/vnd.oasis.opendocument.presentation", "content.xml": content},
                stored_first="mimetype")


def ods(path: Path) -> Path:
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
          'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"')
    rows = "".join(f'<table:table-row><table:table-cell><text:p>{a}</text:p></table:table-cell>'
                   f'<table:table-cell><text:p>{b}</text:p></table:table-cell></table:table-row>'
                   for a, b in [("Algorithm", "Average"), ("Quicksort", "O(n log n)"), ("Bubble sort", "O(n^2)")])
    content = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns}><office:body>'
               f'<office:spreadsheet><table:table table:name="Complexity">{rows}'
               '<table:table-row table:number-rows-repeated="1048570"><table:table-cell/></table:table-row>'
               '</table:table></office:spreadsheet></office:body></office:document-content>')
    return _zip(path, {"mimetype": "application/vnd.oasis.opendocument.spreadsheet", "content.xml": content},
                stored_first="mimetype")


def xlsx(path: Path, rows_main: int = 70) -> Path:
    shared = ["Student", "Score", "Topic", "Hash tables", "Quicksort", "Ali", "Ayşe", "أحمد"]
    sst = ('<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
           + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>")

    def sheet(rows):
        xml = []
        for r, cells in enumerate(rows, 1):
            cs = []
            for c, v in enumerate(cells):
                ref = f"{chr(65 + c)}{r}"
                if isinstance(v, str) and v in shared:
                    cs.append(f'<c r="{ref}" t="s"><v>{shared.index(v)}</v></c>')
                elif isinstance(v, str):
                    cs.append(f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>')
                else:
                    cs.append(f'<c r="{ref}"><v>{v}</v></c>')
            xml.append(f'<row r="{r}">{"".join(cs)}</row>')
        return ('<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/'
                f'spreadsheetml/2006/main"><sheetData>{"".join(xml)}</sheetData></worksheet>')

    names = ["Ali", "Ayşe", "أحمد"]
    main = [["Student", "Score"]] + [[names[i % 3], 50 + i % 50] for i in range(rows_main)]
    topics = [["Topic"], ["Hash tables"], ["Quicksort"], [f"Load factor is {0.75}"]]
    wb = ('<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          '<sheet name="Grades" sheetId="1" r:id="rId1"/><sheet name="Topics" sheetId="2" r:id="rId2"/></sheets></workbook>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
    ct = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
          '</Types>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                 '</Relationships>')
    return _zip(path, {"[Content_Types].xml": ct, "_rels/.rels": root_rels, "xl/workbook.xml": wb, "xl/_rels/workbook.xml.rels": rels,
                       "xl/sharedStrings.xml": sst, "xl/worksheets/sheet1.xml": sheet(main),
                       "xl/worksheets/sheet2.xml": sheet(topics)})


def csv_file(path: Path) -> Path:
    path.write_text("Konu;Karmaşıklık\nHızlı sıralama;O(n log n)\nKabarcık sıralama;O(n^2)\n", encoding="utf-8")
    return path


def html_file(path: Path) -> Path:
    path.write_text("""<!doctype html><html><head><meta charset="utf-8"><title>Week 3: Sorting</title>
<style>p{color:red}</style><script>var secret = "do not index";</script></head><body>
<nav>Home | Courses</nav><h1>Sorting</h1><p>Quicksort picks a pivot and partitions
the array around it.</p><h2>Code</h2><pre>def swap(a, i, j):
    a[i], a[j] = a[j], a[i]</pre><table><tr><td>Merge sort</td><td>stable</td></tr></table>
<p>Fish &amp; chips &lt;3</p></body></html>""", encoding="utf-8")
    return path


def eml(path: Path) -> Path:
    from email.message import EmailMessage
    m = EmailMessage()
    m["From"] = "Instructor <instructor@example.edu>"
    m["To"] = "students@example.edu"
    m["Subject"] = "Midterm topics announcement"
    m["Date"] = "Mon, 10 Nov 2025 09:00:00 +0300"
    m.set_content("The midterm covers hashing and sorting.\n\nBring a calculator.")
    m.add_alternative("<html><body><p>The midterm covers <b>hashing</b> and sorting.</p>"
                      "<p>Bring a calculator.</p></body></html>", subtype="html")
    m.add_attachment(b"%PDF-1.4 fake", maintype="application", subtype="pdf", filename="syllabus.pdf")
    path.write_bytes(bytes(m))
    return path


def mht(path: Path) -> Path:
    from email.message import EmailMessage
    m = EmailMessage()
    m["Subject"] = "Saved page"
    m["MIME-Version"] = "1.0"
    m.set_content("<html><head><title>Saved lecture page</title></head><body><h1>Hashing</h1>"
                  f"<p>{HASH}</p></body></html>", subtype="html")
    path.write_bytes(bytes(m))
    return path


def code(path: Path) -> Path:
    lines = ['"""Sorting algorithms for CS201."""', "", "",
             "def quicksort(a):", "    if len(a) <= 1:", "        return a", "    pivot = a[len(a) // 2]",
             "    left = [x for x in a if x < pivot]", "    mid = [x for x in a if x == pivot]",
             "    right = [x for x in a if x > pivot]", "    return quicksort(left) + mid + quicksort(right)", ""]
    for k in range(25):  # enough functions to need several line blocks
        lines += ["", f"def helper_{k}(x):", f"    # helper number {k}", f"    return x + {k}", ""]
    lines += ["", "def merge(left, right):", "    out = []", "    while left and right:",
              "        out.append(left.pop(0) if left[0] <= right[0] else right.pop(0))",
              "    return out + left + right"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def notebook(path: Path) -> Path:
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"language": "python", "name": "python3"}},
          "cells": [{"cell_type": "markdown", "metadata": {}, "source": ["# Lab 3: Hashing\n", HASH]},
                    {"cell_type": "code", "metadata": {}, "execution_count": 1,
                     "source": ["def h(k, m):\n", "    return k % m\n", "print(h(17, 5))"],
                     "outputs": [{"output_type": "stream", "name": "stdout", "text": ["2\n"]}]},
                    {"cell_type": "markdown", "metadata": {}, "source": "Load factor is n/m."}]}
    path.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    return path


def srt(path: Path) -> Path:
    cues, t = [], 0
    texts = ["Welcome to lecture three.", "Today: quicksort.", "Today: quicksort.",
             QUICK, "<i>The pivot matters.</i>", "Worst case is quadratic.", "Next time: hashing."]
    for i, txt in enumerate(texts, 1):
        a, b = t, t + 45
        cues.append(f"{i}\n00:{a // 60:02d}:{a % 60:02d},000 --> 00:{b // 60:02d}:{b % 60:02d},500\n{txt}\n")
        t = b
    path.write_text("\n".join(cues), encoding="utf-8")
    return path


def vtt(path: Path) -> Path:
    path.write_text("WEBVTT\n\n00:00.000 --> 00:04.000\nالتجزئة تربط المفاتيح بالخانات.\n\n"
                    "00:04.000 --> 00:09.500 align:start\n<c.yellow>Load factor</c> is n/m.\n", encoding="utf-8")
    return path


def epub(path: Path) -> Path:
    container = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                 '</rootfiles></container>')
    opf = ('<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
           'unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">x</dc:identifier>'
           '<dc:title>Algorithms Booklet</dc:title><dc:language>en</dc:language></metadata>'
           '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>'
           '<spine><itemref idref="c1"/></spine></package>')
    ch = ('<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>Ch 1</title>'
          f'</head><body><h1>Chapter 1: Sorting</h1><p>{QUICK}</p></body></html>')
    return _zip(path, {"mimetype": "application/epub+zip", "META-INF/container.xml": container,
                       "OEBPS/content.opf": opf, "OEBPS/ch1.xhtml": ch}, stored_first="mimetype")


def fb2(path: Path) -> Path:
    path.write_text('<?xml version="1.0" encoding="utf-8"?><FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0">'
                    '<description><title-info><book-title>Hash notes</book-title></title-info></description>'
                    f'<body><section><title><p>Hashing</p></title><p>{HASH}</p></section></body></FictionBook>',
                    encoding="utf-8")
    return path


def svg(path: Path) -> Path:
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="100">'
                    '<text x="10" y="50" font-size="16">Pivot partition diagram</text></svg>', encoding="utf-8")
    return path


def tex(path: Path) -> Path:
    path.write_text("\\title{Sorting}\n\n\\section{Quicksort}\n\n" + QUICK +
                    " Its average cost is $O(n \\log n)$.\n\n\\subsection{Pivot}\n\nChoose the median.\n",
                    encoding="utf-8")
    return path


def wav(path: Path) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000)
    return path


def archive_zip(path: Path, lecture_pdf: Path, handout: Path) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.write(lecture_pdf, "week1/lecture.pdf")
        z.write(handout, "week1/handout.docx")
        z.writestr("../evil.txt", "zip slip attempt")
        z.writestr("__MACOSX/._lecture.pdf", "resource fork")
        z.writestr("notes/readme.md", "# Readme\n\n" + HASH)
        z.writestr("tools/setup.exe", b"MZ\x90\x00binary")
    return path


def archive_tgz(path: Path) -> Path:
    with tarfile.open(path, "w:gz") as t:
        data = ("# Summary\n\n" + QUICK).encode()
        info = tarfile.TarInfo("summary.md")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("link_to_etc")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        t.addfile(link)
    return path


def find_soffice() -> str | None:
    from svlib.formats import find_soffice as f
    return f()


def lo(src: Path, ext: str, dest: Path) -> Path | None:
    soffice = find_soffice()
    if not soffice:
        return None
    out = dest.parent / "_lo"
    out.mkdir(exist_ok=True)
    profile = (out / "profile").resolve().as_uri()
    subprocess.run([soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--convert-to", ext,
                    "--outdir", str(out), str(src)], capture_output=True, timeout=240)
    made = out / f"{src.stem}.{ext.split(':')[0]}"
    if not made.exists():
        return None
    shutil.move(str(made), dest)
    return dest


def video_with_subs(path: Path, srt_file: Path) -> Path | None:
    ff = shutil.which("ffmpeg")
    if not ff:
        return None
    r = subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=16x16:d=320:r=1", "-i", str(srt_file),
                        "-map", "0:v", "-map", "1:s", "-c:v", "mpeg4", "-c:s", "mov_text", str(path)],
                       capture_output=True, timeout=120)
    return path if r.returncode == 0 and path.exists() else None


def build_all(dest: Path) -> dict:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    base = dest / "_base"
    core = make_fixtures.build_all(base)
    out = {
        "rtf": rtf(dest / "sorting_notes.rtf"),
        "odt": odt_native(dest / "hashing_notes.odt"),
        "odp": odp_native(dest / "hashing_slides.odp"),
        "ods": ods(dest / "complexity.ods"),
        "xlsx": xlsx(dest / "grades.xlsx"),
        "csv": csv_file(dest / "karmasiklik.csv"),
        "html": html_file(dest / "week3.html"),
        "eml": eml(dest / "announcement.eml"),
        "mht": mht(dest / "saved_page.mht"),
        "code": code(dest / "sorting.py"),
        "notebook": notebook(dest / "lab3.ipynb"),
        "srt": srt(dest / "lecture3.srt"),
        "vtt": vtt(dest / "hashing_ar.vtt"),
        "epub": epub(dest / "booklet.epub"),
        "fb2": fb2(dest / "hash_notes.fb2"),
        "svg": svg(dest / "diagram.svg"),
        "tex": tex(dest / "sorting.tex"),
        "wav": wav(dest / "office_hours.wav"),
        "zip": archive_zip(dest / "week1_bundle.zip", core["lecture_en"], core["handout"]),
        "tgz": archive_tgz(dest / "summary.tar.gz"),
    }
    # Wrong or missing extensions, and formats that stay unsupported.
    shutil.copyfile(core["textbook"], dest / "chapter_no_extension")
    out["noext"] = dest / "chapter_no_extension"
    shutil.copyfile(core["handout"], dest / "handout_really_docx.pdf")
    out["wrong_ext"] = dest / "handout_really_docx.pdf"
    (dest / "data.xyz").write_bytes(b"\x00\x01\x02binary\x00\xff" * 20)
    out["binary"] = dest / "data.xyz"
    (dest / "old.7z").write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 30)
    out["sevenzip"] = dest / "old.7z"
    (dest / "syllabus").write_text("Course syllabus\n\nWeek 1: sorting.\n\nWeek 2: hashing.\n", encoding="utf-8")
    out["plain_noext"] = dest / "syllabus"
    # Optional-tool fixtures.
    out["doc"] = lo(core["handout"], "doc", dest / "handout_legacy.doc")
    out["ppt"] = lo(out["odp"], "ppt:MS PowerPoint 97", dest / "hashing_legacy.ppt")
    out["xls"] = lo(out["xlsx"], "xls:MS Excel 97", dest / "grades_legacy.xls")
    out["odt_lo"] = lo(core["handout"], "odt", dest / "handout_lo.odt")
    out["video"] = video_with_subs(dest / "lecture3_captioned.mp4", out["srt"])
    shutil.rmtree(dest / "_lo", ignore_errors=True)
    return out


if __name__ == "__main__":
    for k, v in build_all(Path(sys.argv[1] if len(sys.argv) > 1 else "format_fixtures_out")).items():
        print(k, v)
