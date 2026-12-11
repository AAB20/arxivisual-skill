"""Build the scrollable reader page for one language.

Usage:
    python build_reader.py output/<id> --lang ar

Reads:
    <id>/paper.json                    original paper (from fetch_paper.py)
    <id>/<lang>/reader.json            localized text (from the arxiv-translator agent):
        {"title", "abstract", "sections": [{"id", "title", "summary"}]}
    <id>/<lang>/plans/<n>.json         visualization plans (section_id, title)
    <id>/<lang>/videos/scene_<n>.mp4   rendered videos
Writes:
    <id>/<lang>/index.html
"""
from __future__ import annotations

import argparse
import html
import json
import sys
import re
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
LANG_NAMES = {"en": "English", "ar": "العربية", "tr": "Türkçe"}


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def paragraphs(text: str) -> str:
    out = []
    for block in re.split(r"\n\s*\n", (text or "").strip()):
        block = block.strip()
        if not block:
            continue
        if block.startswith("### "):
            out.append(f"<h3>{esc(block[4:])}</h3>")
        elif block.startswith("$$") and block.endswith("$$"):
            out.append(f'<div class="eq">{esc(block)}</div>')
        else:
            out.append(f"<p>{esc(block)}</p>")
    return "\n".join(out)


_CTRL_TO_LATEX = re.compile(r"[\x08\x0c\t\r](?=[a-zA-Z])")
_CTRL_NAMES = {"\x08": "\\b", "\x0c": "\\f", "\t": "\\t", "\r": "\\r"}


def _fix_latex(obj):
    """Undo JSON escapes that swallowed LaTeX commands: "\frac" decodes to form-feed + "rac"."""
    if isinstance(obj, str):
        return _CTRL_TO_LATEX.sub(lambda m: _CTRL_NAMES[m.group(0)], obj)
    if isinstance(obj, list):
        return [_fix_latex(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _fix_latex(v) for k, v in obj.items()}
    return obj


def load_json(p: Path, default):
    if not p.exists():
        return default
    raw = p.read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # LaTeX written with single backslashes (\mathrm, \sqrt). Keep real escapes:
        # \" \\ \/ \uXXXX, and \n when it is not the start of a LaTeX command (\nabla, \nu).
        repaired = re.sub(r'\\(?!["\\/]|u[0-9a-fA-F]{4}|n(?![a-z]))', r"\\\\", raw)
        data = json.loads(repaired)
    return _fix_latex(data)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("paper_dir")
    ap.add_argument("--lang", required=True, choices=list(LANG_NAMES))
    args = ap.parse_args()

    root = Path(args.paper_dir).resolve()
    lang_dir = root / args.lang
    paper = load_json(root / "paper.json", None)
    if paper is None:
        raise SystemExit(f"{root / 'paper.json'} not found; run fetch_paper.py first")
    ui = load_json(HERE / "i18n" / f"{args.lang}.json", {})
    ui_en = load_json(HERE / "i18n" / "en.json", {})
    t = lambda k: ui.get(k) or ui_en.get(k, k)
    loc = load_json(lang_dir / "reader.json", {})
    loc_sections = {s["id"]: s for s in loc.get("sections", [])}

    # videos by section
    videos: dict[str, list[dict]] = {}
    for mp4 in sorted((lang_dir / "videos").glob("*.mp4")):
        m = re.search(r"(\d+)$", mp4.stem)
        plan = load_json(lang_dir / "plans" / f"{m.group(1)}.json", {}) if m else {}
        sid = plan.get("section_id") or "_extra"
        videos.setdefault(sid, []).append({
            "src": f"videos/{mp4.name}",
            "title": plan.get("title") or plan.get("concept_name") or mp4.stem,
        })

    # Source document: an arXiv paper, or an uploaded PDF (paper, thesis, report) in en/ar/tr.
    src_lang = paper.get("source_lang", "en")
    src_dir = "rtl" if src_lang == "ar" else "ltr"
    lang_names = ui.get("lang_names") or ui_en.get("lang_names", {})
    original_label = t("original_text").format(lang=lang_names.get(src_lang, src_lang))
    authors = ", ".join(paper.get("authors", [])[:12])
    if paper.get("kind") == "pdf":
        source_meta = " · ".join(x for x in (esc(authors), esc(paper.get("original_name", ""))) if x)
        source_link = f'<a href="../{esc(paper.get("source_file", "paper.pdf"))}">{esc(t("view_pdf"))}</a>'
    else:
        aid = esc(paper["arxiv_id"])
        source_meta = f'{esc(authors)} · <a href="https://arxiv.org/abs/{aid}">arXiv:{aid}</a>'
        source_link = f'<a href="https://arxiv.org/abs/{aid}">{esc(t("view_on_arxiv"))}</a>'

    body, toc = [], []
    for i, sec in enumerate(paper["sections"], 1):
        ls = loc_sections.get(sec["id"], {})
        title = ls.get("title") or sec["title"]
        anchor = f"sec-{esc(sec['id'])}"
        has_vid = sec["id"] in videos
        toc.append(f'<li><a href="#{anchor}">{esc(title)}</a>{" <span class=dot>●</span>" if has_vid else ""}</li>')
        vids = "".join(
            f'<figure class="viz"><video controls preload="metadata" src="{esc(v["src"])}"></video>'
            f'<figcaption>▶ {esc(v["title"])}</figcaption></figure>'
            for v in videos.get(sec["id"], [])
        )
        summary = ls.get("summary")
        original = paragraphs(sec["text"][:6000])
        if summary:
            content = (f'<div class="summary">{paragraphs(summary)}</div>'
                       f'<details dir="{src_dir}" lang="{src_lang}"><summary>{esc(original_label)}</summary>'
                       f'<div class="original">{original}</div></details>')
        else:
            content = f'<div class="original" dir="{src_dir}" lang="{src_lang}">{original}</div>'
        body.append(f'<section id="{anchor}"><h2><span class="num">{i}</span>{esc(title)}</h2>{vids}{content}</section>')

    for v in videos.get("_extra", []):
        body.append(f'<figure class="viz"><video controls src="{esc(v["src"])}"></video>'
                    f'<figcaption>{esc(v["title"])}</figcaption></figure>')

    switch = " · ".join(
        (f"<strong>{name}</strong>" if code == args.lang else f'<a href="../{code}/index.html">{name}</a>')
        for code, name in LANG_NAMES.items() if code == args.lang or (root / code / "index.html").exists()
    )

    n_videos = sum(len(v) for v in videos.values())
    tpl = Template((HERE / "templates" / "reader.html").read_text(encoding="utf-8"))
    page = tpl.substitute(
        lang=args.lang,
        dir="rtl" if args.lang == "ar" else "ltr",
        title=esc(loc.get("title") or paper["title"]),
        original_title=esc(paper["title"]),
        src_lang=src_lang,
        src_dir=src_dir,
        source_meta=source_meta,
        source_link=source_link,
        abstract_label=esc(t("abstract")),
        abstract=paragraphs(loc.get("abstract") or paper.get("abstract", "")),
        contents_label=esc(t("contents")),
        toc="\n".join(toc),
        sections="\n".join(body),
        switch=switch,
        stats=esc(t("stats").format(sections=len(paper["sections"]), videos=n_videos)),
        footer=esc(t("footer")),
    )
    out = lang_dir / "index.html"
    lang_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(json.dumps({"index": str(out), "videos": n_videos, "sections": len(paper["sections"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
