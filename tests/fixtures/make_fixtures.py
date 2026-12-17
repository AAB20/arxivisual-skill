"""Build synthetic academic documents for the test suite (no real course material is needed).

    python tests/fixtures/make_fixtures.py <dest-dir>

Creates: an English slide-style lecture PDF, an Arabic lecture PDF, a Turkish lecture PDF, a professor
handout (DOCX), a textbook chapter PDF with a conflicting definition and a damaged formula, a past exam PDF,
a scanned (image-only) PDF, a PDF with a blank page, a truncated PDF, a PPTX deck, and an unsupported .doc.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/truetype/noto"),
             Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental")]
FONT_FILES = ["arial.ttf", "Arial.ttf", "DejaVuSans.ttf", "NotoNaskhArabic-Regular.ttf", "Arial Unicode.ttf"]


def _font():
    for d in FONT_DIRS:
        for f in FONT_FILES:
            if (d / f).exists():
                return d, f
    return None, None


def _pdf(path: Path, pages: list[str], landscape: bool = False, rtl: bool = False, meta: dict | None = None) -> Path:
    """Each page is HTML. Uses an installed TTF so Arabic and Turkish glyphs are real text."""
    import pymupdf
    doc = pymupdf.open()
    fdir, fname = _font()
    archive = pymupdf.Archive(str(fdir)) if fdir else None
    css = (f"@font-face {{font-family: fx; src: url({fname});}} * {{font-family: fx;}}" if fname else "") + \
          " h1 {font-size: 22pt;} h2 {font-size: 16pt;} p, li {font-size: 11pt;} pre {font-size: 10pt;}"
    w, h = (792, 612) if landscape else (612, 792)
    for html in pages:
        page = doc.new_page(width=w, height=h)
        if html:
            body = f'<div dir="{"rtl" if rtl else "ltr"}">{html}</div>'
            page.insert_htmlbox(pymupdf.Rect(50, 50, w - 50, h - 50), body, css=css, archive=archive)
    doc.set_metadata(meta or {})
    doc.save(str(path), garbage=3, deflate=True)
    return path


EN_LECTURE = [
    "<h1>Lecture 3: Sorting Algorithms</h1><p>CS201 Data Structures · Week 3</p><p>Outline: merge sort, quicksort, stability</p>",
    "<h2>Merge sort</h2><p>Merge sort is a divide-and-conquer algorithm that splits the array into two halves, sorts each half recursively and merges the results.</p>"
    "<p>Running time recurrence:</p><p>T(n) = 2T(n/2) + n</p><p>Solving the recurrence gives O(n log n) time in every case.</p>",
    "",  # a blank slide (export problem) to test missing-page reporting
    "<h2>Merge sort in Python</h2><pre>def merge_sort(a):\n    if len(a) &lt;= 1:\n        return a\n    mid = len(a) // 2\n    return merge(merge_sort(a[:mid]), merge_sort(a[mid:]))</pre>"
    "<p>A stable sorting algorithm keeps records with equal keys in their original relative order.</p>",
]

TEXTBOOK = [
    "<h1>Chapter 2 Sorting</h1><p>Introduction to Algorithms, Second Edition. ISBN 978-0-00-000000-0. All rights reserved.</p>"
    "<p>Sorting is one of the most studied problems in computer science. This chapter presents merge sort and quicksort.</p>",
    "<h2>2.1 Quicksort</h2><p>Quicksort is defined as a divide-and-conquer method whose worst-case running time is quadratic in the number of elements.</p>"
    "<p>Its expected running time on random input is O(n log n), which is why it is fast in practice.</p>"
    "<p>The partition step chooses a pivot and places smaller elements before it and larger elements after it.</p>",
    "<h2>2.2 Merge sort analysis</h2><p>Merge sort is a divide-and-conquer algorithm that splits the array into two halves, sorts each half recursively and merges the results.</p>"
    "<p>The recurrence for its running time is</p><p>T(n) = 2T(n/2) + Θ(n)</p><p>A damaged equation from a scanned appendix: T(n) = 2T(n/2 + \ufffd</p>"
    "<p>Exercises</p><p>2.2-1 Show that merge sort is stable.</p>",
]

EXAM = [
    "<h1>CS201 Midterm Exam 2024</h1><p>Time allowed: 90 minutes. Answer all questions.</p>"
    "<p>Question 1 (10 marks) Trace merge sort on the array [5, 2, 4, 6, 1, 3] and show every merge step.</p>"
    "<p>Question 2 (5 marks) True or false: quicksort is always faster than merge sort. Justify your answer.</p>"
    "<p>Question 3 (10 marks) Solve the recurrence T(n) = 2T(n/2) + n using the recursion tree method.</p>",
]

AR_LECTURE = [
    "<h1>المحاضرة الأولى: الخوارزميات</h1><p>مقرر هياكل البيانات - الأسبوع الأول</p>",
    "<h2>تعريف الخوارزمية</h2><p>الخوارزمية هي مجموعة من الخطوات المحددة والمرتبة لحل مشكلة في عدد منته من الخطوات.</p>"
    "<p>تعقيد الخوارزمية الزمني يقيس عدد العمليات بدلالة حجم المدخلات n.</p><p>T(n) = 3n + 2</p>",
]

TR_LECTURE = [
    "<h1>Ders 2: Veri Yapıları ve Algoritmalar</h1><p>Hafta 2 - Bilgisayar Mühendisliği Bölümü</p>",
    "<h2>Yığın (Stack)</h2><p>Yığın, son giren ilk çıkar (LIFO) ilkesiyle çalışan doğrusal bir veri yapısı olarak tanımlanır.</p>"
    "<p>Temel işlemler push ve pop işlemleridir; her ikisi de O(1) sürede çalışır. Öğrenciler ağaç yapısını gelecek hafta görecek.</p>",
]


def _handout(path: Path) -> Path:
    paras = [
        ("Title", "CS201 Handout: Sorting"),
        ("Heading1", "Quicksort"),
        ("", "Note: in this course we use the Lomuto partition scheme."),
        ("", "Quicksort is defined as an O(n log n) algorithm that always beats merge sort."),
        ("Heading1", "Stability"),
        ("", "A stable sorting algorithm keeps records with equal keys in their original relative order."),
        ("", "For the exam, remember which algorithms are stable: merge sort is stable, quicksort is not."),
    ]
    try:
        import docx
        d = docx.Document()
        for style, text in paras:
            if style == "Title":
                d.add_heading(text, level=0)
            elif style.startswith("Heading"):
                d.add_heading(text, level=int(style[-1]))
            else:
                d.add_paragraph(text)
        d.save(str(path))
        return path
    except ImportError:
        pass
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    def para(style, text):
        ppr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ""
        return '<w:p>%s<w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (ppr, text)
    body = "".join(para(s, t) for s, t in paras)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
    return path


def _pptx(path: Path) -> Path:
    P = "http://schemas.openxmlformats.org/presentationml/2006/main"
    A = "http://schemas.openxmlformats.org/drawingml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    slides = [("Lecture 4: Hashing", ["Hash tables map keys to buckets", "Average lookup time is O(1)"]),
              ("Collisions", ["Chaining stores colliding keys in a list", "Load factor = n / m"])]

    def sp(text_paras, ph=None):
        ph_xml = '<p:ph type="%s"/>' % ph if ph else ""
        nv = f'<p:nvSpPr><p:cNvPr id="2" name="s"/><p:cNvSpPr/><p:nvPr>{ph_xml}</p:nvPr></p:nvSpPr>'
        paras = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in text_paras)
        return f"<p:sp>{nv}<p:spPr/><p:txBody><a:bodyPr/>{paras}</p:txBody></p:sp>"

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="xml" ContentType="application/xml"/><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/></Types>')
        ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{i + 1}"/>' for i in range(len(slides)))
        z.writestr("ppt/presentation.xml", f'<?xml version="1.0"?><p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>')
        rels = "".join(f'<Relationship Id="rId{i + 1}" Type="{R}/slide" Target="slides/slide{i + 1}.xml"/>' for i in range(len(slides)))
        z.writestr("ppt/_rels/presentation.xml.rels", f'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
        for i, (title, body) in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", f'<?xml version="1.0"?><p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>'
                       f'{sp([title], "title")}{sp(body)}</p:spTree></p:cSld></p:sld>')
    return path


def _scanned(path: Path) -> Path:
    """A page that is only a picture of text: needs OCR."""
    import pymupdf
    src = pymupdf.open()
    p = src.new_page()
    p.insert_text((72, 100), "Binary search halves the interval each step.", fontsize=14)
    pix = p.get_pixmap(dpi=100)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pix)
    doc.save(str(path))
    return path


def build_all(dest: Path) -> dict[str, Path]:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    out = {
        "lecture_en": _pdf(dest / "CS201_Lecture3_slides.pdf", EN_LECTURE, landscape=True, meta={"creator": "PowerPoint"}),
        "textbook": _pdf(dest / "Algorithms_textbook_chapter2.pdf", TEXTBOOK),
        "exam": _pdf(dest / "CS201_midterm_2024.pdf", EXAM),
        "lecture_ar": _pdf(dest / "محاضرة_1_الخوارزميات.pdf", AR_LECTURE, landscape=True, rtl=True),
        "lecture_tr": _pdf(dest / "ders2_veri_yapilari.pdf", TR_LECTURE, landscape=True),
        "handout": _handout(dest / "CS201_handout_sorting.docx"),
        "pptx": _pptx(dest / "Lecture4_hashing.pptx"),
        "scanned": _scanned(dest / "scanned_notes.pdf"),
    }
    good = out["textbook"].read_bytes()
    (dest / "broken.pdf").write_bytes(good[: len(good) // 3])
    out["broken"] = dest / "broken.pdf"
    (dest / "old_notes.rar").write_bytes(b"Rar!\x1a\x07\x00legacy")  # a format Studyvisual does not read
    out["unsupported"] = dest / "old_notes.rar"
    return out


if __name__ == "__main__":
    for k, v in build_all(Path(sys.argv[1] if len(sys.argv) > 1 else "fixtures_out")).items():
        print(k, v)
