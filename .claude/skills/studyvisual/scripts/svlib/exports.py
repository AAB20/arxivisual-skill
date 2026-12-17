"""File exports: Markdown summaries, formula sheet, answer key, CSV and Anki flashcards, PDF."""
from __future__ import annotations

import csv
import hashlib
import html
import io
import re
from pathlib import Path

from . import RTL_LANGS
from .i18n import t

AI_NOTE = {"ai_explanation": "AI", "inference": "AI?"}
_LABEL_RE = re.compile(r"^(p\.|slide|¶|cell)\s*(\d+)$")
_LABEL_KEY = {"p.": "loc_page", "slide": "loc_slide", "¶": "loc_block", "cell": "loc_cell"}


def loc_label(lang: str, label: str | None, page: int) -> str:
    """Extractor labels in the output language: "p. 3", "slide 2", "¶ 4", "cell 5", "lines 1-80",
    "sheet:Data:1-60", "time:00:02:00-00:04:00"."""
    label = label or ""
    m = _LABEL_RE.match(label)
    if m:
        return t(lang, _LABEL_KEY[m.group(1)], n=m.group(2))
    m = re.match(r"^lines (\d+)-(\d+)$", label)
    if m:
        return t(lang, "loc_lines", a=m.group(1), b=m.group(2))
    m = re.match(r"^sheet:(.*):(\d+)-(\d+)$", label)
    if m:
        return t(lang, "loc_rows", sheet=m.group(1), a=m.group(2), b=m.group(3))
    m = re.match(r"^time:([\d:]+)-([\d:]+)$", label)
    if m:
        return t(lang, "loc_time", a=m.group(1), b=m.group(2))
    return t(lang, "loc_page", n=page)


class Ctx:
    """What exporters need: course, lang, validated artifacts with excluded items removed."""

    def __init__(self, course, lang: str, data: dict, sources: dict):
        self.course, self.lang, self.data, self.sources = course, lang, data, sources
        self.ui = lambda k, **kw: t(lang, k, **kw)

    def cite(self, cits: list[dict]) -> str:
        out = []
        for c in cits or []:
            s = self.sources.get(c["source_id"])
            if s:
                u = self.course.unit(c["source_id"], c["page"])
                out.append(s["filename"] + self.ui("list_sep") + loc_label(self.lang, u["label"] if u else None, c["page"]))
        return "; ".join(dict.fromkeys(out))

    def mark(self, item: dict) -> str:
        prov = item.get("provenance")
        if prov in AI_NOTE:
            return f" _[{self.ui('prov_' + prov)}]_"
        c = self.cite(item.get("citations"))
        return f" _[{c}]_" if c else ""


# ------------------------------------------------------------------ Markdown

def _blocks_md(ctx: Ctx, blocks: list[dict]) -> list[str]:
    out = []
    for b in blocks:
        if b.get("heading"):
            out.append(f"### {b['heading']}\n")
        out.append(b["text"].strip() + ctx.mark(b) + "\n")
    return out


def summaries_md(ctx: Ctx, out_dir: Path) -> list[Path]:
    s = ctx.data.get("summaries")
    if not s:
        return []
    title = ctx.course.manifest.get("title", "")
    written = []
    header = f"> {ctx.ui('disclaimer')}\n"
    for key, fname in (("comprehensive", "comprehensive"), ("quick", "quick-review"), ("exam_focused", "exam-focused")):
        lines = [f"# {title}: {ctx.ui('sum_' + key)}\n", header]
        lines += _blocks_md(ctx, s.get(key, []))
        if key == "comprehensive":
            for ch in s.get("chapters", []):
                lines.append(f"\n## {ch['title']}\n")
                lines += _blocks_md(ctx, ch["blocks"])
            if s.get("definitions"):
                lines.append(f"\n## {ctx.ui('definitions')}\n")
                for d in s["definitions"]:
                    orig = f" ({d['term_original']})" if d.get("term_original") and d["term_original"] != d["term"] else ""
                    lines.append(f"- **{d['term']}**{orig}: {d['text']}{ctx.mark(d)}")
            if s.get("comparisons"):
                for c in s["comparisons"]:
                    lines.append(f"\n## {c['title']}\n")
                    lines.append("| " + " | ".join(c["columns"]) + " |")
                    lines.append("|" + "---|" * len(c["columns"]))
                    for r in c["rows"]:
                        cells = [r["label"]] + r["cells"]
                        cells += [""] * (len(c["columns"]) - len(cells))
                        lines.append("| " + " | ".join(x.replace("|", "\\|") for x in cells[:len(c["columns"])]) + " |")
                    lines.append(f"\n{ctx.mark(c).strip()}")
            if s.get("examples"):
                lines.append(f"\n## {ctx.ui('examples')}\n")
                lines += _blocks_md(ctx, s["examples"])
            if s.get("misconceptions"):
                lines.append(f"\n## {ctx.ui('misconceptions')}\n")
                for m in s["misconceptions"]:
                    lines.append(f"- ✗ {m['wrong']}\n  ✓ {m['right']}{ctx.mark(m)}")
        p = out_dir / "summaries" / f"{fname}{_suffix(ctx)}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(p)
    return written


def _suffix(ctx: Ctx) -> str:
    return "" if ctx.lang == ctx.course.manifest.get("lang") else f".{ctx.lang}"


def formula_md(ctx: Ctx, out_dir: Path) -> list[Path]:
    f = ctx.data.get("formula-sheet")
    if not f:
        return []
    lines = [f"# {ctx.ui('formulas')}\n", f"> {ctx.ui('disclaimer')}\n"]
    for x in f.get("formulas", []):
        lines.append(f"## {x['name']}\n")
        if x["status"] == "damaged":
            lines.append(f"⚠ {ctx.ui('formula_damaged')}\n\n```\n{x.get('source_text', '')}\n```\n")
        else:
            lines.append(f"$$\n{x['latex']}\n$$\n")
            if x["status"] == "reconstructed":
                lines.append(f"⚠ {ctx.ui('formula_reconstructed')}: {x.get('notes', '')}\n")
        for v in x.get("variables", []):
            unit = f" [{v['unit']}]" if v.get("unit") else ""
            lines.append(f"- ${v['symbol']}$: {v['meaning']}{unit}")
        if x.get("application"):
            lines.append(f"\n**{ctx.ui('application')}:** {x['application']}")
        if x.get("example"):
            lines.append(f"\n**{ctx.ui('example')}:** {x['example']}")
        lines.append(f"\n_{ctx.cite(x['citations'])}_\n")
    for c in f.get("code", []):
        lines.append(f"## {c['title']}\n\n```{c['language']}\n{c['code']}\n```\n")
        if c.get("explanation"):
            lines.append(c["explanation"] + ctx.mark(c) + "\n")
    p = out_dir / "formulas" / f"formula-sheet{_suffix(ctx)}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [p]


def answer_text(q: dict) -> str:
    a = q.get("answer")
    t_ = q["type"]
    if t_ in ("mcq",) or (t_ == "code_analysis" and q.get("options")):
        opt = next((o for o in q.get("options", []) if o["id"] == a), None)
        return f"{a}) {opt['text']}" if opt else str(a)
    if t_ == "true_false":
        return "True" if a else "False"
    if t_ == "fill_blank":
        return "; ".join(x if isinstance(x, str) else " / ".join(x) for x in a)
    if t_ == "matching":
        return "; ".join(f"{p['left']} → {p['right']}" for p in q.get("pairs", []))
    if t_ == "calculation" and isinstance(a, dict):
        tol = f" (± {a['tolerance']})" if a.get("tolerance") else ""
        return f"{a['value']} {a.get('unit', '')}{tol}".strip()
    return str(a)


def answer_key_md(ctx: Ctx, out_dir: Path) -> list[Path]:
    qb = ctx.data.get("question-bank")
    if not qb:
        return []
    lines = [f"# {ctx.ui('answer_key')}\n", f"> {ctx.ui('disclaimer')}\n", f"> {ctx.ui('exam_note')}\n"]
    for i, q in enumerate(qb["questions"], 1):
        lines.append(f"## {i}. [{q['id']}] {ctx.ui('qt_' + q['type'])} · {ctx.ui('diff_' + q['difficulty'])} · "
                     f"{ctx.ui('origin_' + q['origin'])}\n")
        lines.append(q["stem"] + "\n")
        if q.get("code"):
            lines.append(f"```\n{q['code']}\n```\n")
        lines.append(f"**{ctx.ui('answer')}:** {answer_text(q)}\n")
        lines.append(f"**{ctx.ui('explanation')}:** {q['explanation']}\n")
        if q.get("rubric"):
            lines.append(f"**{ctx.ui('rubric')}:**")
            lines += [f"- {r['criterion']} ({r['points']})" for r in q["rubric"]]
        lines.append(f"\n_{ctx.ui('objective')}: {q['learning_objective']}_  ")
        c = ctx.cite(q["citations"])
        if c:
            lines.append(f"_{ctx.ui('sources')}: {c}_\n")
    p = out_dir / "assessments" / f"answer-key{_suffix(ctx)}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [p]


# ------------------------------------------------------------------ flashcards

def flashcards_csv(ctx: Ctx, out_dir: Path) -> list[Path]:
    fc = ctx.data.get("flashcards")
    if not fc:
        return []
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "format", "front", "back", "topic_id", "tags", "source"])
    for c in fc["cards"]:
        w.writerow([c["id"], c["format"], c["front"], c["back"], c.get("topic_id", ""), " ".join(c.get("tags", [])),
                    ctx.cite(c["citations"]) or ctx.ui("prov_" + c["provenance"])])
    p = out_dir / "flashcards" / f"flashcards{_suffix(ctx)}.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\ufeff" + buf.getvalue(), encoding="utf-8", newline="")  # BOM so Excel opens Arabic/Turkish correctly
    return [p]


def _anki_html(s: str) -> str:
    return html.escape(s).replace("\n", "<br>")


def _anki_math(s: str) -> str:
    """$..$ -> \\(..\\) and $$..$$ -> \\[..\\] which Anki renders with MathJax."""
    s = re.sub(r"\$\$(.+?)\$\$", r"\\[\1\\]", s, flags=re.S)
    return re.sub(r"(?<!\\)\$(.+?)(?<!\\)\$", r"\\(\1\\)", s)


def flashcards_anki(ctx: Ctx, out_dir: Path) -> tuple[list[Path], list[str]]:
    """Anki text import file always; .apkg too when the optional `genanki` package is installed."""
    fc = ctx.data.get("flashcards")
    if not fc:
        return [], []
    notes = []
    deck = ctx.course.manifest.get("title", "Studyvisual")
    lines = ["#separator:tab", "#html:true", f"#deck:{deck}", "#notetype:Basic", "#tags column:4"]
    for c in fc["cards"]:
        front = _anki_math(_anki_html(c["front"]))
        src = ctx.cite(c["citations"]) or ctx.ui("prov_" + c["provenance"])
        back = _anki_math(_anki_html(c["back"])) + f"<br><small>{html.escape(src)}</small>"
        tags = " ".join(["studyvisual", c.get("topic_id", ""), *c.get("tags", [])]).replace("\t", " ").strip()
        lines.append("\t".join(x.replace("\t", " ").replace("\n", " ") for x in (front, back, c["id"], tags)))
    p = out_dir / "flashcards" / f"flashcards-anki{_suffix(ctx)}.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    written = [p]
    try:
        import genanki
    except ImportError:
        notes.append("flashcards.apkg not written: optional package `genanki` is not installed "
                     "(pip install genanki). Import flashcards-anki.txt in Anki instead (File > Import).")
        return written, notes
    cid = ctx.course.manifest.get("course_id", "course")
    deck_id = int(hashlib.sha1(cid.encode()).hexdigest()[:8], 16)
    model = genanki.Model(1607392319, "Studyvisual Basic",
                          fields=[{"name": "Front"}, {"name": "Back"}, {"name": "SVID"}],
                          templates=[{"name": "Card 1", "qfmt": "{{Front}}",
                                      "afmt": "{{FrontSide}}<hr id=answer>{{Back}}"}])
    d = genanki.Deck(deck_id, deck)
    for line in lines[5:]:
        front, back, svid, tags = line.split("\t")
        d.add_note(genanki.Note(model=model, fields=[front, back, svid], tags=tags.split(),
                                guid=genanki.guid_for(cid, svid)))
    ap = out_dir / "flashcards" / f"flashcards{_suffix(ctx)}.apkg"
    genanki.Package(d).write_to_file(str(ap))
    written.append(ap)
    return written, notes


# ------------------------------------------------------------------ PDF (via PyMuPDF Story)

def md_to_html(md: str) -> str:
    out, in_code, in_list = [], False, False
    for line in md.split("\n"):
        if line.startswith("```"):
            out.append("</pre>" if in_code else "<pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(html.escape(line))
            continue
        esc = html.escape(line)
        esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
        esc = re.sub(r"(?<![\w*])_(.+?)_(?!\w)", r"<i>\1</i>", esc)
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{esc[2:]}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        m = re.match(r"^(#{1,3}) (.*)", line)
        if m:
            out.append(f"<h{len(m.group(1))}>{html.escape(m.group(2))}</h{len(m.group(1))}>")
        elif line.startswith("&gt; ") or line.startswith("> "):
            out.append(f"<p><i>{esc[5:] if esc.startswith('&gt; ') else esc[2:]}</i></p>")
        elif line.strip():
            out.append(f"<p>{esc}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def to_pdf(md_files: list[Path], dest: Path, lang: str) -> tuple[bool, str]:
    """Render Markdown exports to one PDF. Math stays as LaTeX source (no TeX engine in PyMuPDF)."""
    try:
        import pymupdf
    except ImportError:
        return False, "PDF export needs PyMuPDF"
    body = "\n".join(md_to_html(p.read_text(encoding="utf-8")) for p in md_files if p.exists())
    if not body.strip():
        return False, "nothing to export"
    rtl = lang in RTL_LANGS
    font_css = ""
    archive = None
    if rtl:
        for cand in (Path("C:/Windows/Fonts/arial.ttf"), Path("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"),
                     Path("/Library/Fonts/Arial Unicode.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")):
            if cand.exists():
                archive = pymupdf.Archive(str(cand.parent))
                font_css = f"@font-face {{font-family: svfont; src: url({cand.name});}} body {{font-family: svfont;}}"
                break
        else:
            return False, ("PDF export in Arabic or Sorani Kurdish needs a font with Arabic script (Arial or Noto Naskh "
                            "Arabic); print study.html instead")
    css = font_css + " body {font-size: 11pt;} h1 {font-size: 18pt;} h2 {font-size: 14pt;} pre {font-size: 9pt;}"
    html_doc = f'<body dir="{"rtl" if rtl else "ltr"}">{body}</body>'
    story = pymupdf.Story(html=html_doc, user_css=css, archive=archive)
    writer = pymupdf.DocumentWriter(str(dest))
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (50, 50, -50, -50)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return True, "math is shown as LaTeX source in the PDF; use study.html for rendered formulas"
