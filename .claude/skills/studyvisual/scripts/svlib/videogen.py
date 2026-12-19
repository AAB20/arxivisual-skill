"""Videos straight from the finished study material (sv.py video --from ...), no storyboard needed.

Each artifact becomes one or more storyboard plans in the arXivisual shape, which `video.render_plan` draws:
  summaries     quick review, comprehensive, exam-focused, examples, one video per chapter, definitions,
                misconceptions, comparisons
  explanations  one video per concept: beginner, intermediate and advanced levels, steps, analogy, examples
  formulas      the formula sheet (formula, variables, when to use it) and the code reference
  flashcards    cards read aloud: front, then back
  questions     practice quiz: each question, then its answer and explanation
  mindmap       an overview of the topics, then one video per topic
Only items that passed validation are used (items QA excluded, or with unverifiable citations, are left out), so a
video never says more than the study page does. The plans are saved to `<lang>/plans/auto/<name>.json` and the
videos to `<lang>/videos/<name>.mp4`.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import RTL_LANGS
from .evidence import Course
from .i18n import t
from .textutil import dump_json, load_json
from .video import check_plan, latex_to_text, pick_voice, source_labels

KINDS = ("summaries", "explanations", "formulas", "flashcards", "questions", "mindmap")
ARTIFACT = {"summaries": "summaries", "explanations": "explanations", "formulas": "formula-sheet",
            "flashcards": "flashcards", "questions": "question-bank", "mindmap": "mindmap"}
MAX_BEATS = 8                     # content beats per video; the title beat makes 9 (check_plan allows 10)
SCREEN_CHARS = 420                # longer text is shortened on screen; the narration keeps all of it

# Labels the study page does not have.
EXTRA = {
    "wrong": {"en": "Misconception", "ar": "فهم خاطئ", "tr": "Yanlış inanış", "ckb": "تێگەیشتنی هەڵە", "kmr": "Têgihîştina şaş"},
    "right": {"en": "In fact", "ar": "في الحقيقة", "tr": "Aslında", "ckb": "لە ڕاستیدا", "kmr": "Bi rastî"},
    "question": {"en": "Question", "ar": "سؤال", "tr": "Soru", "ckb": "پرسیار", "kmr": "Pirs"},
    "overview": {"en": "Overview", "ar": "نظرة عامة", "tr": "Genel bakış", "ckb": "تێڕوانینی گشتی", "kmr": "Nêrîna giştî"},
}


def x(lang: str, key: str) -> str:
    return EXTRA[key].get(lang) or EXTRA[key]["en"]


# ----------------------------------------------------------------------------- text helpers

def plain(md: str) -> str:
    """Markdown with $math$ -> one line of readable text (for narration and short labels)."""
    s = re.sub(r"\$\$(.+?)\$\$", lambda m: latex_to_text(m.group(1)), md or "", flags=re.S)
    s = re.sub(r"\$(.+?)\$", lambda m: latex_to_text(m.group(1)), s)
    s = re.sub(r"```.*?```", " ", s, flags=re.S)
    s = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), s)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", s, flags=re.M)
    s = re.sub(r"^#+\s*", "", s, flags=re.M)
    return re.sub(r"\s+", " ", s).strip()


def sentences(parts) -> str:
    """Join pieces into sentences without doubling punctuation ('elements?. a)' -> 'elements? a)')."""
    out = ""
    for p in (x_.strip() for x_ in parts):
        if p:
            out += (p if not out else (" " if out[-1] in ".?!؟:;…" else ". ") + p)
    return out


def short(s: str, n: int = SCREEN_CHARS) -> str:
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def screen(md: str) -> list[dict]:
    """Markdown -> on-screen items: display math ($$...$$) on its own line, the rest as text."""
    out = []
    for k, part in enumerate(re.split(r"\$\$(.+?)\$\$", md or "", flags=re.S)):
        if k % 2:
            out.append({"kind": "math", "content": part.strip()})
        elif plain(part):
            out.append({"kind": "text", "content": short(plain(part))})
    return out


def txt(s: str) -> dict:
    return {"kind": "text", "content": short(s)}


def beat(narration: str, items: list[dict], layout: str | None = None, data: dict | None = None) -> dict:
    """One beat. on_screen is what the slide engine shows; layout + data tell the Manim style how to draw it
    (scripts/manim/sv_style.py lists the layouts)."""
    b = {"narration": narration.strip(), "on_screen": [i for i in items if i.get("content")]}
    if layout:
        b["layout"], b["data"] = layout, {k: v for k, v in (data or {}).items() if v not in (None, "", [])}
    return b


def points_of(md: str, n: int = 4, size: int = 110) -> list[str]:
    """A paragraph -> up to n short on-screen points (sentences, shortened); the narration keeps everything."""
    s = plain(md)
    parts = [p.strip() for p in re.split(r"(?<=[.!?؟;])\s+", s) if p.strip()]
    return [short(p, size) for p in parts[:n]]


def value_columns(c: dict) -> list[str]:
    """The headers of a comparison's value cells. `columns` may start with a header for the row-label column
    (often empty): then it has one more entry than each row's cells, and that first entry is dropped."""
    cols = [plain(x) for x in c.get("columns") or []]
    n = max((len(r.get("cells") or []) for r in c.get("rows") or []), default=len(cols))
    return cols[1:] if len(cols) == n + 1 else cols


def math_of(md: str) -> str | None:
    m = re.search(r"\$\$(.+?)\$\$", md or "", flags=re.S)
    return m.group(1).strip() if m else None


def cits(*things) -> list[dict]:
    out, seen = [], set()
    for th in things:
        for c in (th.get("citations") or []) if isinstance(th, dict) else []:
            key = (c.get("source_id"), c.get("page"), c.get("quote"))
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out


def chunks(seq: list, n: int) -> list[list]:
    return [seq[i:i + n] for i in range(0, len(seq), n)] or []


def plan(name: str, title: str, lang: str, intro: str, beats: list[dict], items: list[dict], artifact: str) -> dict:
    topics = {i.get("topic_id") for i in items if isinstance(i, dict)} - {None}
    return {"name": name, "title": title, "lang": lang, "narration_lang": lang, "kind": "artifact", "artifact": artifact,
            "topic_id": topics.pop() if len(topics) == 1 else None,
            "item_ids": [i.get("id") for i in items if isinstance(i, dict) and i.get("id")],
            "citations": cits(*items)[:12],
            "beats": [beat(intro, [txt(title)], "title", {"title": title,
                                                          "subtitle": intro if plain(intro) != plain(title) else None})]
                     + beats}


def numbered(base: str, title: str, groups: list[list]) -> list[tuple[str, str, list]]:
    if len(groups) == 1:
        return [(base, title, groups[0])]
    return [(f"{base}-{k}", f"{title} ({k}/{len(groups)})", g) for k, g in enumerate(groups, 1)]


# ----------------------------------------------------------------------------- builders

def block_beat(b: dict, heading: str | None = None) -> dict:
    head = heading or b.get("heading")
    items = ([txt(head)] if head else []) + screen(b.get("text", ""))
    narr = sentences([head or "", plain(b.get("text", ""))])
    m = math_of(b.get("text", ""))
    if m:
        rest = re.sub(r"\$\$(.+?)\$\$", " ", b.get("text", ""), flags=re.S)
        return beat(narr, items, "formula", {"name": head, "latex": m, "use": short(plain(rest), 160)})
    return beat(narr, items, "points", {"heading": head, "items": points_of(b.get("text", ""))})


def from_summaries(s: dict, lang: str) -> list[dict]:
    out = []
    for key, label in (("quick", "sum_quick"), ("comprehensive", "sum_comprehensive"),
                       ("exam_focused", "sum_exam_focused"), ("examples", "examples")):
        blocks = [b for b in s.get(key) or [] if isinstance(b, dict)]
        for name, title, g in numbered(f"summaries-{key.replace('_', '-')}", t(lang, label), chunks(blocks, MAX_BEATS)):
            out.append(plan(name, title, lang, title, [block_beat(b) for b in g], g, "summaries"))
    for ch in s.get("chapters") or []:
        blocks = ch.get("blocks") or []
        for name, title, g in numbered(f"summaries-chapter-{ch['id']}", ch["title"], chunks(blocks, MAX_BEATS)):
            p = plan(name, title, lang, title, [block_beat(b) for b in g], g, "summaries")
            p["topic_id"] = ch.get("topic_id") or p["topic_id"]
            out.append(p)
    defs = s.get("definitions") or []
    for name, title, g in numbered("summaries-definitions", t(lang, "definitions"), chunks(defs, MAX_BEATS)):
        out.append(plan(name, title, lang, title, [
            beat(sentences([d["term"], plain(d["text"])]), [txt(d["term"])] + screen(d["text"]), "card",
                 {"heading": title, "front": d["term"], "back": short(plain(d["text"]), 200)})
            for d in g], g, "summaries"))
    mis = s.get("misconceptions") or []
    for name, title, g in numbered("summaries-misconceptions", t(lang, "misconceptions"), chunks(mis, MAX_BEATS)):
        out.append(plan(name, title, lang, title, [
            beat(sentences([f"{x(lang, 'wrong')}: {plain(m['wrong'])}", f"{x(lang, 'right')}: {plain(m['right'])}"]),
                 [txt(f"✗ {x(lang, 'wrong')}: {plain(m['wrong'])}"), txt(f"✓ {x(lang, 'right')}: {plain(m['right'])}")],
                 "versus", {"heading": title, "wrong_label": x(lang, "wrong"), "wrong": short(plain(m["wrong"]), 160),
                            "right_label": x(lang, "right"), "right": short(plain(m["right"]), 160)})
            for m in g], g, "summaries"))
    comps = s.get("comparisons") or []
    if comps:
        beats = []
        for c in comps[:MAX_BEATS]:
            cols = value_columns(c)
            rows = [f"{plain(r['label'])}: " + " | ".join(f"{col} — {plain(cell)}" for col, cell in zip(cols, r["cells"]))
                    for r in c["rows"][:5]]
            beats.append(beat(sentences([c["title"], *rows]), [txt(c["title"])] + [txt(r) for r in rows], "table",
                              {"heading": c["title"], "columns": cols[:4],
                               "rows": [[plain(r["label"])] + [short(plain(cell), 40) for cell in r["cells"]][:4]
                                        for r in c["rows"][:4]]}))
        c_title = comps[0]["title"] if len(comps) == 1 else t(lang, "tab_summary")
        out.append(plan("summaries-comparisons", c_title, lang, c_title, beats, comps[:MAX_BEATS], "summaries"))
    return out


def from_explanations(e: dict, lang: str) -> list[dict]:
    out = []
    for c in e.get("concepts") or []:
        beats, parts = [], []
        for lvl in ("beginner", "intermediate", "advanced"):
            b = (c.get("levels") or {}).get(lvl)
            if b:
                beats.append(block_beat(b, t(lang, f"lvl_{lvl}")))
                parts.append(b)
        if c.get("steps"):
            steps = [plain(s) for s in c["steps"]][:6]
            beats.append(beat(sentences([t(lang, "steps"), *steps]),
                              [txt(t(lang, "steps"))] + [txt(f"{k}. {s}") for k, s in enumerate(steps, 1)],
                              "steps", {"heading": f"{c['title']} · {t(lang, 'steps')}",
                                        "items": [short(s, 70) for s in steps]}))
        for key, label in (("analogy", "analogy"), ("real_world_example", "real_example"),
                           ("technical_example", "tech_example"), ("derivation", "derivation")):
            b = c.get(key)
            if isinstance(b, dict) and b.get("text"):
                beats.append(block_beat(b, t(lang, label) if label != "derivation" else None))
                parts.append(b)
        if beats:
            p = plan(f"explanations-{c['id']}", c["title"], lang, c["title"], beats[:MAX_BEATS], parts, "explanations")
            p["topic_id"] = c.get("topic_id") or p["topic_id"]
            p["item_ids"] = [c["id"]]
            out.append(p)
    return out


def from_formulas(f: dict, lang: str) -> list[dict]:
    out = []
    forms = [x_ for x_ in f.get("formulas") or [] if x_.get("latex") and x_.get("status") != "damaged"]
    for name, title, g in numbered("formulas", t(lang, "formulas"), chunks(forms, MAX_BEATS)):
        beats = []
        for fm in g:
            vars_ = [f"{v['symbol']}: {plain(v['meaning'])}" for v in (fm.get("variables") or [])[:4]]
            items = [txt(fm["name"]), {"kind": "math", "content": fm["latex"]}] + [txt(v) for v in vars_]
            if fm.get("application"):
                items.append(txt(f"{t(lang, 'application')}: {plain(fm['application'])}"))
            said = [fm["name"], latex_to_text(fm["latex"])]
            said += [f"{latex_to_text(v['symbol'])}: {plain(v['meaning'])}" for v in (fm.get("variables") or [])[:4]]
            said.append(plain(fm.get("application", "")))
            narr = sentences(s_ for s_ in said if s_)
            beats.append(beat(narr, items, "formula", {
                "name": fm["name"], "latex": fm["latex"],
                "vars": [[v["symbol"], short(plain(v["meaning"]), 50)] for v in (fm.get("variables") or [])[:4]],
                "use": short(plain(fm.get("application", "")), 160)}))
        out.append(plan(name, title, lang, title, beats, g, "formula-sheet"))
    code = f.get("code") or []
    for name, title, g in numbered("formulas-code", t(lang, "code_ref"), chunks(code, 6)):
        beats = [beat(sentences([c["title"], plain(c.get("explanation", ""))]),
                      [txt(c["title"]), {"kind": "code", "content": "\n".join(c["code"].splitlines()[:14])}]
                      + ([txt(plain(c["explanation"]))] if c.get("explanation") else []), "code",
                      {"heading": c["title"], "code": "\n".join(c["code"].splitlines()[:14]),
                       "note": short(plain(c.get("explanation", "")), 160)}) for c in g]
        out.append(plan(name, title, lang, title, beats, g, "formula-sheet"))
    return out


def from_flashcards(f: dict, lang: str) -> list[dict]:
    cards = f.get("cards") or []
    return [plan(name, title, lang, title,
                 [beat(sentences([plain(c["front"]), plain(c["back"])]),
                       screen(c["front"]) + [txt(("← " if lang in RTL_LANGS else "→ ") + plain(c["back"]))],
                       "card", {"heading": title, "front": short(plain(c["front"]), 160),
                                "back": short(plain(c["back"]), 200)})
                  for c in g], g, "flashcards")
            for name, title, g in numbered("flashcards", t(lang, "tab_flashcards"), chunks(cards, MAX_BEATS))]


def answer_of(q: dict, lang: str) -> str:
    from .exports import answer_text
    if q["type"] == "true_false":
        return t(lang, "true" if q.get("answer") else "false")
    return plain(answer_text(q))


def from_questions(qb: dict, lang: str) -> list[dict]:
    out = []
    qs = qb.get("questions") or []
    for name, title, g in numbered("questions", t(lang, "tab_practice"), chunks(qs, MAX_BEATS // 2)):
        beats = []
        for k, q in enumerate(g, 1):
            head = f"{x(lang, 'question')} · {t(lang, 'qt_' + q['type'])}"
            opts = [f"{o['id']}) {plain(o['text'])}" for o in q.get("options") or []]
            pairs = [f"{plain(p['left'])} ↔ ?" for p in q.get("pairs") or []][:6]
            items = [txt(head)] + screen(q["stem"]) + [txt(o) for o in opts + pairs]
            if q.get("code"):
                items.append({"kind": "code", "content": "\n".join(q["code"].splitlines()[:12])})
            options = [[o["id"], short(plain(o["text"]), 70)] for o in q.get("options") or []]
            if q["type"] == "true_false":
                options = [["T", t(lang, "true")], ["F", t(lang, "false")]]
            stem = short(plain(q["stem"]), 220)
            beats.append(beat(sentences([plain(q["stem"]), *opts]), items, "code" if q.get("code") and not options
                              else "quiz",
                              {"heading": head, "stem": stem, "options": options,
                               "code": "\n".join(q["code"].splitlines()[:12]) if q.get("code") else None,
                               "note": stem if q.get("code") else None}))
            ans = answer_of(q, lang)
            correct = (["T" if q.get("answer") else "F"] if q["type"] == "true_false"
                       else [a for a in (q.get("answer") if isinstance(q.get("answer"), list) else [q.get("answer")])
                             if any(a == o[0] for o in options)])
            beats.append(beat(sentences([f"{t(lang, 'answer')}: {ans}", plain(q.get("explanation", ""))]),
                              [txt(f"{t(lang, 'answer')}: {ans}")] + screen(q.get("explanation", "")), "answer",
                              {"heading": head, "stem": stem, "options": options if correct else [],
                               "correct": correct, "answer": short(ans, 160),
                               "explanation": short(plain(q.get("explanation", "")), 220)}))
        out.append(plan(name, title, lang, title, beats, g, "question-bank"))
    return out


def from_mindmap(m: dict, lang: str) -> list[dict]:
    nodes = [n for n in m.get("nodes") or [] if n["id"] not in set(m.get("_drop") or [])]
    kids: dict = {}
    for n in nodes:
        kids.setdefault(n.get("parent"), []).append(n)
    root = next((n for n in nodes if n.get("parent") is None), None)
    if not root:
        return []

    def node_beat(n: dict) -> dict:
        sub = [c["label"] for c in kids.get(n["id"], [])][:6]
        items = [txt(n["label"])] + ([{"kind": "math", "content": n["latex"]}] if n.get("latex") else [])
        items += ([txt(plain(n["detail"]))] if n.get("detail") else []) + [txt("• " + s) for s in sub]
        narr = sentences([n["label"], plain(n.get("detail", "")), *sub])
        return beat(narr, items, "tree", {"root": n["label"], "detail": short(plain(n.get("detail", "")), 120),
                                          "children": [short(s, 40) for s in sub]})

    out = []
    tops = kids.get(root["id"], [])
    title = f"{root['label']} · {x(lang, 'overview')}"
    out.append(plan("mindmap-overview", title, lang, root["label"], [node_beat(n) for n in tops[:MAX_BEATS]], tops, "mindmap"))
    for top in tops:
        children = kids.get(top["id"], [])
        if not children:
            continue
        for name, ttl, g in numbered(f"mindmap-{top['id']}", top["label"], chunks(children, MAX_BEATS)):
            p = plan(name, ttl, lang, plain(top.get("detail", "")) or top["label"], [node_beat(n) for n in g], [top] + g, "mindmap")
            p["topic_id"] = top.get("topic_id") or p["topic_id"]
            out.append(p)
    return out


BUILDERS = {"summaries": from_summaries, "explanations": from_explanations, "formulas": from_formulas,
            "flashcards": from_flashcards, "questions": from_questions, "mindmap": from_mindmap}


def plans_for(data: dict, kind: str, lang: str) -> list[dict]:
    art = data.get(ARTIFACT[kind])
    return BUILDERS[kind](art, lang) if art else []


# ----------------------------------------------------------------------------- entry point

def make_artifact_videos(course_dir: Path, lang: str, kinds: list[str], tts: str = "none", voice: str | None = None,
                         overwrite: bool = False, burn_captions: bool = True, limit: int | None = None,
                         engine: str = "slides", python: str | None = None, quality: str = "m") -> dict:
    from .reader import load_artifacts
    from .validate import validate_course
    from .video import render_any, tools_missing

    missing = tools_missing()
    if missing:
        return {"ok": False, "error": missing}
    course = Course(course_dir)
    validation = validate_course(course.root, lang, write=False)
    data, excluded = load_artifacts(course, lang, validation)
    results, failed, notes = [], 0, []
    v, why = pick_voice(tts, lang, voice)
    if tts != "none" and not v and engine != "manim":
        notes.append(f"{why}: captions only")
    for kind in kinds:
        art = ARTIFACT[kind]
        status = validation["artifacts"].get(art, {}).get("status", "missing")
        plans = plans_for(data, kind, lang)
        if not plans:
            notes.append(f"{kind}: nothing to make ({art} is {status} for '{lang}')")
            continue
        for p in plans[:limit] if limit else plans:
            name = p.pop("name")
            out = course.root / lang / "videos" / f"{name}.mp4"
            entry = {"from": kind, "name": name, "title": p["title"], "video": f"{lang}/videos/{out.name}",
                     "plan": f"{lang}/plans/auto/{name}.json", "warnings": []}
            if out.exists() and not overwrite:
                entry.update(status="kept", note="a video with this name exists; pass --overwrite to replace it")
                results.append(entry)
                continue
            errors, warns = check_plan(p, course, None)
            entry["warnings"] += [w for w in warns if "no citations" not in w]
            if not p["citations"]:
                entry["warnings"].append("these items have no source citations (AI explanations or mind-map structure)")
            if errors:
                entry.update(status="error", errors=errors)
                results.append(entry)
                failed += 1
                continue
            dump_json(course.root / lang / "plans" / "auto" / f"{name}.json", p)
            try:
                info = render_any(engine, p, out, lang, tts, v, voice, burn_captions,
                                  source_labels(course, p["citations"]) or None, python, quality)
            except Exception as e:  # noqa: BLE001
                entry.update(status="error", errors=[str(e)])
                results.append(entry)
                failed += 1
                continue
            entry.update(status="made", narration=(v or "none (captions)") if engine != "manim" else info.get("tts"),
                         **info)
            results.append(entry)
    return {"ok": failed == 0 and bool(results), "lang": lang, "tts": tts, "engine": engine, "from": kinds,
            "videos": results,
            "made": sum(r["status"] == "made" for r in results), "failed": failed,
            "excluded_items": excluded, "notes": notes}


__all__ = ["KINDS", "make_artifact_videos", "plans_for", "plain", "screen"]
