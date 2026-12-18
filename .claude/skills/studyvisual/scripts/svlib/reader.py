"""Build the study reader (study.html), its single-module pages, and every file export."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from string import Template

from . import RTL_LANGS, __version__
from .evidence import Course
from .exports import Ctx, answer_key_md, flashcards_anki, flashcards_csv, formula_md, summaries_md, to_pdf
from .i18n import strings, t
from .mindmap import to_mermaid, to_png, to_svg
from .schemas import artifact_path
from .textutil import dump_json, load_json
from .validate import excluded_ids, usable, validate_course

HERE = Path(__file__).resolve().parent.parent
LANG_NAMES = {"en": "English", "ar": "العربية", "tr": "Türkçe", "ckb": "کوردی (سۆرانی)", "kmr": "Kurdî (Kurmancî)"}


def _filter_list(items: list, drop: set[str]) -> list:
    return [x for x in items if not (isinstance(x, dict) and x.get("id") in drop)]


def load_artifacts(course: Course, lang: str, validation: dict) -> tuple[dict, int]:
    primary = course.manifest.get("lang", "en")
    data, excluded = {}, 0
    for name in ("topic-map", "summaries", "explanations", "formula-sheet", "mindmap", "question-bank", "flashcards"):
        if not usable(validation, name):
            continue
        art = load_json(course.root / artifact_path(name, lang, primary))
        drop = excluded_ids(validation, name)
        excluded += len(drop)
        for k, v in list(art.items()):
            if isinstance(v, list) and k != "nodes":
                art[k] = _filter_list(v, drop)
        if name == "summaries":
            for ch in art.get("chapters", []):
                ch["blocks"] = _filter_list(ch["blocks"], drop)
        if name == "mindmap":
            art["_drop"] = sorted(drop)
        if name == "question-bank":
            qids = {q["id"] for q in art["questions"]}
            for e in art.get("exams", []):
                e["question_ids"] = [x for x in e["question_ids"] if x in qids]
            art["exams"] = [e for e in art.get("exams", []) if e["question_ids"]]
        data[name] = art
    return data, excluded


def _videos(course: Course, lang: str) -> list[dict]:
    vdir = course.root / lang / "videos"
    out = []
    auto = course.root / lang / "plans" / "auto"
    # storyboard / Manim videos (scene_<n>) first, then the ones made from study material (plans/auto/<name>.json)
    for mp4 in sorted(vdir.glob("*.mp4"), key=lambda p: ((auto / f"{p.stem}.json").exists(), p.name)) if vdir.exists() else []:
        m = re.search(r"(\d+)$", mp4.stem)
        if (auto / f"{mp4.stem}.json").exists():
            plan = load_json(auto / f"{mp4.stem}.json", default={})
        else:
            plan = load_json(course.root / lang / "plans" / f"{m.group(1)}.json", default={}) if m else {}
        v = {"src": f"{lang}/videos/{mp4.name}", "title": plan.get("title") or plan.get("concept_name") or mp4.stem,
             "topic_id": plan.get("topic_id") or plan.get("section_id")}
        if plan.get("artifact"):
            v["from"] = plan["artifact"]
        vtt = mp4.with_suffix(".vtt")
        if vtt.exists():   # inlined: browsers refuse <track> files on file:// pages
            v["captions"] = vtt.read_text(encoding="utf-8")[:200_000]
            v["captions_lang"] = plan.get("narration_lang") or plan.get("lang") or lang
        out.append(v)
    return out


def _evidence_map(course: Course, data: dict) -> dict:
    claims, by_source = [], {}

    def walk(artifact, item_id, x):
        if isinstance(x, dict):
            if "provenance" in x or "citations" in x:
                cits = x.get("citations") or []
                claims.append({"artifact": artifact, "item_id": x.get("id") or item_id,
                               "provenance": x.get("provenance", "source"), "citations": cits})
                for c in cits:
                    by_source.setdefault(c["source_id"], {}).setdefault(str(c["page"]), []).append(x.get("id") or item_id)
            for k, v in x.items():
                if k not in ("citations",):
                    walk(artifact, x.get("id") or item_id, v)
        elif isinstance(x, list):
            for v in x:
                walk(artifact, item_id, v)

    for name, art in data.items():
        walk(name, None, {k: v for k, v in art.items() if not k.startswith("_")})
    return {"schema_version": "1.0", "claims": claims, "by_source": by_source}


def build(course_dir: Path, lang: str | None = None, export: list[str] | None = None) -> dict:
    course = Course(course_dir)
    primary = course.manifest.get("lang", "en")
    lang = lang or primary
    export = export or ["html", "md", "csv", "anki", "mindmap"]
    validation = validate_course(course.root, lang)
    data, excluded = load_artifacts(course, lang, validation)
    notes: list[str] = []
    written: list[str] = []
    content = [k for k in data if k != "qa-report"]
    if not content:
        notes.append(f"no study artifacts found for language '{lang}': the page only lists the sources. "
                     f"Generate them first (the localization step writes <name>.{lang}.json files).")

    sources_payload = {}
    labels: dict[str, dict] = {}
    for s in course.index["sources"]:
        short = s["filename"] if len(s["filename"]) <= 28 else s["filename"][:25] + "…"
        sources_payload[s["source_id"]] = {"filename": s["filename"], "short": short, "type": s["type"], "format": s["format"],
                                           "link": s.get("link"), "lang": s["lang"],
                                           "paged": bool(s.get("paged_link", s["format"] == "pdf"))}
        labels[s["source_id"]] = {}
    ev = _evidence_map(course, data)
    for c in (c for claim in ev["claims"] for c in claim["citations"]):
        u = course.unit(c["source_id"], c["page"])
        if u:
            labels[c["source_id"]][c["page"]] = u["label"]

    tm = data.get("topic-map", {})
    topics = tm.get("topics", [])
    mm = data.get("mindmap")
    mm_files = {}
    mm_svg = ""
    suffix = "" if lang == primary else f".{lang}"
    if mm:
        drop = set(mm.pop("_drop", []))
        mm["nodes"] = [n for n in mm["nodes"] if n["id"] not in drop]
        ids = {n["id"] for n in mm["nodes"]}
        mm["relations"] = [r for r in mm.get("relations", []) if r["from"] in ids and r["to"] in ids and r["from"] != r["to"]]
        mm_svg = to_svg(mm, rtl=lang in RTL_LANGS)
        if "mindmap" in export:
            d = course.root / "mindmaps"
            d.mkdir(parents=True, exist_ok=True)
            (d / f"mindmap{suffix}.svg").write_text(mm_svg, encoding="utf-8")
            (d / f"mindmap{suffix}.mmd").write_text(to_mermaid(mm), encoding="utf-8")
            mm_files = {"svg": f"mindmaps/mindmap{suffix}.svg", "mmd": f"mindmaps/mindmap{suffix}.mmd"}
            ok, why = to_png(mm_svg, d / f"mindmap{suffix}.png")
            if ok:
                mm_files["png"] = f"mindmaps/mindmap{suffix}.png"
            else:
                notes.append(why)
            written += [str(d / f"mindmap{suffix}.{x}") for x in mm_files]

    qb = data.get("question-bank", {})
    payload = {
        "lang": lang, "built_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "version": __version__,
        "course": {"course_id": course.manifest["course_id"], "title": course.manifest.get("title", "")},
        "ui": strings(lang),
        "sources": sources_payload,
        "sourcesList": [{"source_id": s["source_id"], "filename": s["filename"], "type": s["type"], "type_source": s["type_source"],
                         "confidence": s["classification"]["confidence"], "priority": s["priority"], "lang": s["lang"],
                         "format": s["format"], "units": s["units"], "extraction": s["extraction"]["status"],
                         "warnings": s["extraction"]["warnings"], "link": s.get("link")} for s in course.index["sources"]],
        "policy": course.manifest.get("source_policy", {}).get("priority", {}),
        "limitations": course.manifest.get("limitations", []),
        "labels": labels,
        "topics": topics, "topicIndex": {x["id"]: x for x in topics},
        "terminology": tm.get("terminology", []), "conflicts": tm.get("conflicts", []), "gaps": tm.get("gaps", []),
        "summaries": data.get("summaries"), "explanations": data.get("explanations"),
        "formulas": data.get("formula-sheet"), "mindmap": mm, "mindmapSvg": mm_svg, "mindmapFiles": mm_files,
        "questions": qb.get("questions"), "exams": qb.get("exams", []),
        "cards": (data.get("flashcards") or {}).get("cards"),
        "videos": _videos(course, lang), "excluded_total": excluded,
    }

    other = {code: name for code, name in LANG_NAMES.items()
             if code == lang or (course.root / ("study.html" if code == primary else f"study.{code}.html")).exists()
             or code == primary}
    switch = " ".join(f"<strong>{name}</strong>" if code == lang else
                      f'<a href="{"study.html" if code == primary else f"study.{code}.html"}" lang="{code}">{name}</a>'
                      for code, name in other.items())

    def page(modules: str, title_suffix: str = "") -> str:
        tpl = Template((HERE / "templates" / "study.html").read_text(encoding="utf-8"))
        blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
        return tpl.substitute(
            lang=lang, dir="rtl" if lang in RTL_LANGS else "ltr", version=__version__,
            title=_esc(course.manifest.get("title", "") + title_suffix), modules=modules,
            css=(HERE / "assets" / "study.css").read_text(encoding="utf-8"),
            fsrs=(HERE / "assets" / "fsrs.js").read_text(encoding="utf-8"),
            app=(HERE / "assets" / "study.js").read_text(encoding="utf-8"),
            data=blob, switch=switch, skip=_esc(t(lang, "skip")), menu=_esc(t(lang, "menu")),
            search=_esc(t(lang, "search")), sections=_esc(t(lang, "sections")), noscript=_esc(t(lang, "noscript")),
            footer=_esc(t(lang, "footer")),
        )

    if "html" in export:
        out = course.root / ("study.html" if lang == primary else f"study.{lang}.html")
        out.write_text(page("all"), encoding="utf-8")
        written.append(str(out))
        if payload["questions"]:
            p = course.root / "assessments" / f"practice-test{suffix}.html"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(_rebase(page("practice", " · " + t(lang, "tab_practice"))), encoding="utf-8")
            written.append(str(p))
        if mm:
            p = course.root / "mindmaps" / f"mindmap{suffix}.html"
            p.write_text(_rebase(page("mindmap", " · " + t(lang, "tab_mindmap"))), encoding="utf-8")
            written.append(str(p))

    ctx = Ctx(course, lang, data, course.sources)
    md_files: list[Path] = []
    if "md" in export or "pdf" in export:
        md_files += summaries_md(ctx, course.root) + formula_md(ctx, course.root) + answer_key_md(ctx, course.root)
        written += [str(p) for p in md_files]
    if "csv" in export:
        written += [str(p) for p in flashcards_csv(ctx, course.root)]
    if "anki" in export:
        files, n = flashcards_anki(ctx, course.root)
        written += [str(p) for p in files]
        notes += n
    if "pdf" in export:
        dest = course.root / "exports" / f"study-pack{suffix}.pdf"
        dest.parent.mkdir(parents=True, exist_ok=True)
        ok, why = to_pdf(md_files, dest, lang)
        if ok:
            written.append(str(dest))
        notes.append(why)

    dump_json(course.root / "analysis" / "evidence-map.json", ev)
    man = load_json(course.root / "manifest.json")
    man.setdefault("artifacts", {})[lang] = {"built_at": payload["built_at"],
                                            "validation": {k: v["status"] for k, v in validation["artifacts"].items()},
                                            "files": [str(Path(w).relative_to(course.root)).replace("\\", "/") for w in written]}
    dump_json(course.root / "manifest.json", man)
    return {"lang": lang, "written": written, "notes": [n for n in notes if n], "excluded_items": excluded,
            "validation": {k: v["status"] for k, v in validation["artifacts"].items()},
            "citations": validation["citations"], "validation_ok": validation["ok"]}


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _rebase(html_text: str) -> str:
    """Pages one folder down: make course-relative links in the embedded data work from there."""
    blob_start = html_text.index('<script type="application/json" id="sv-data">') + len('<script type="application/json" id="sv-data">')
    blob_end = html_text.index("</script>", blob_start)
    data = json.loads(html_text[blob_start:blob_end].replace("<\\/", "</"))
    for s in data["sources"].values():
        if s.get("link") and not re.match(r"^[a-z]+:", s["link"]):
            s["link"] = "../" + s["link"]
    for s in data["sourcesList"]:
        if s.get("link") and not re.match(r"^[a-z]+:", s["link"]):
            s["link"] = "../" + s["link"]
    data["mindmapFiles"] = {k: "../" + v for k, v in data.get("mindmapFiles", {}).items()}
    for v in data.get("videos", []):
        v["src"] = "../" + v["src"]
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html_text = html_text[:blob_start] + blob + html_text[blob_end:]
    return re.sub(r'href="(study(?:\.\w\w)?\.html)"', r'href="../\1"', html_text)
