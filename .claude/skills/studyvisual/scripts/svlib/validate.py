"""Validate agent-written artifacts: JSON syntax, schema, stable IDs, citations, and per-type consistency.

Invalid items are never silently used: each is listed with the reason and excluded from the reader and
exports. If the top level of an artifact is broken, the whole artifact is excluded (status `invalid`).
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import SCHEMA_VERSION
from .evidence import Course, verify_citation
from .schemas import ARTIFACT_PATHS, SCHEMAS, artifact_path
from .textutil import JsonLoadError, dump_json, jaccard, load_json, norm_match, tokens

PREDICTION_RE = re.compile(
    r"(will|is going to|are going to)\s+(definitely\s+|certainly\s+|surely\s+)?(be\s+)?(asked|appear|come up|be on|on|in)\s+(the\s+)?(exam|final|midterm|test)"
    r"|professor\s+will\s+ask|guaranteed\s+(exam\s+)?question|exam\s+prediction"
    r"|sınavda\s+(kesin(likle)?\s+)?(çıkacak|sorulacak|gelecek)|hoca(nın)?\s+soracağı|hoca\s+soracak"
    r"|سي(أتي|اتي|سأل)\s+(في|عنه|عنها)?\s*(ال)?امتحان|ستأتي\s+في\s+الامتحان|مؤكد\s+في\s+الامتحان|سيسأل\s+الأستاذ|سيسأل\s+الدكتور"
    # Sorani: "will come / will be asked in the exam", "the teacher will ask"; Kurmanji: the same.
    r"|لە\s+تاقیکردنەوە(دا|کەدا)?\s+(بێگومان\s+)?(دێت|دەپرسرێت|دەبێت)|مامۆستا\s+(دەپرسێت|ئەمە\s+دەپرسێت)"
    r"|di\s+azmûn(ê|a)?\s+de\s+(bê\s+guman\s+)?(tê|wê\s+were(\s+pirsîn)?)|mamoste\s+wê\s+bipirse",
    re.I)
BLANK_RE = re.compile(r"_{3,}")


# ------------------------------------------------------------------ schema subset validator

def check_schema(data, schema: dict, root: dict | None = None, path: str = "$") -> list[tuple[str, str]]:
    root = root or schema
    if "$ref" in schema:
        ref = schema["$ref"]
        assert ref.startswith("#/$defs/"), ref
        schema = root["$defs"][ref.split("/")[-1]]
    errs: list[tuple[str, str]] = []
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_is_type(data, x) for x in types):
            return [(path, f"expected {'/'.join(types)}, got {type(data).__name__}")]
    if "enum" in schema and data not in schema["enum"]:
        errs.append((path, f"'{data}' is not one of {schema['enum']}"))
    if isinstance(data, str):
        if len(data) < schema.get("minLength", 0):
            errs.append((path, "empty or too short"))
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errs.append((path, f"longer than {schema['maxLength']} characters"))
        if "pattern" in schema and not re.search(schema["pattern"], data):
            errs.append((path, f"'{data[:40]}' does not match {schema['pattern']}"))
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errs.append((path, f"{data} < {schema['minimum']}"))
        if "maximum" in schema and data > schema["maximum"]:
            errs.append((path, f"{data} > {schema['maximum']}"))
    if isinstance(data, list):
        if len(data) < schema.get("minItems", 0):
            errs.append((path, f"needs at least {schema['minItems']} item(s)"))
        if "items" in schema:
            for i, x in enumerate(data):
                errs.extend(check_schema(x, schema["items"], root, f"{path}[{i}]"))
    if isinstance(data, dict):
        for k in schema.get("required", []):
            if k not in data:
                errs.append((path, f"missing required field '{k}'"))
        props = schema.get("properties", {})
        for k, v in data.items():
            if k in props:
                errs.extend(check_schema(v, props[k], root, f"{path}.{k}"))
            elif schema.get("additionalProperties") is False:
                errs.append((path, f"unknown field '{k}'"))
    return errs


def _is_type(x, t: str) -> bool:
    return {"object": isinstance(x, dict), "array": isinstance(x, list), "string": isinstance(x, str),
            "boolean": isinstance(x, bool), "null": x is None,
            "integer": isinstance(x, int) and not isinstance(x, bool),
            "number": isinstance(x, (int, float)) and not isinstance(x, bool)}[t]


# ------------------------------------------------------------------ helpers

class Report:
    def __init__(self, name: str, path: str):
        self.name, self.path = name, path
        self.issues: list[dict] = []
        self.excluded: set[str] = set()
        self.status = "valid"
        self.items_total = 0

    def add(self, sev: str, item: str | None, code: str, msg: str, exclude: bool | None = None) -> None:
        self.issues.append({"severity": sev, "item_id": item, "code": code, "message": msg})
        if (exclude if exclude is not None else sev == "error") and item:
            self.excluded.add(item)

    def as_dict(self) -> dict:
        if self.status not in ("invalid", "missing"):
            self.status = "partial" if self.excluded or any(i["severity"] == "error" for i in self.issues) else "valid"
        return {"status": self.status, "path": self.path, "items_total": self.items_total,
                "items_excluded": len(self.excluded), "excluded": sorted(self.excluded), "issues": self.issues}


def _item_lists(name: str, data: dict) -> list[tuple[str, list]]:
    keys = {
        "topic-map": ["topics", "terminology", "conflicts", "gaps"],
        "summaries": ["comprehensive", "quick", "exam_focused", "chapters", "definitions", "comparisons", "examples", "misconceptions"],
        "explanations": ["concepts"], "formula-sheet": ["formulas", "code"], "mindmap": ["nodes"],
        "question-bank": ["questions", "exams"], "flashcards": ["cards"], "qa-report": [],
    }[name]
    return [(k, data.get(k) or []) for k in keys if isinstance(data.get(k), list)]


def _citations_of(item: dict) -> list[dict]:
    """All citations inside an item, at any depth."""
    out = []
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "citations" and isinstance(v, list):
                    out.extend(c for c in v if isinstance(c, dict))
                elif k == "citation" and isinstance(v, dict):
                    out.append(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(item)
    return out


def _blocks_of(item: dict) -> list[dict]:
    """Every sub-object that carries its own provenance."""
    out = []
    def walk(x):
        if isinstance(x, dict):
            if "provenance" in x:
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(item)
    return out


def _texts_of(item) -> list[str]:
    out = []
    def walk(x):
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k not in ("citations", "citation", "id", "source_id"):
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(item)
    return out


def latex_ok(s: str) -> bool:
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                return False
        i += 1
    return depth == 0 and s.count("\\left") == s.count("\\right")


# ------------------------------------------------------------------ main entry

def validate_course(course_dir: Path, lang: str | None = None, write: bool = True) -> dict:
    course = Course(course_dir)
    primary = course.manifest.get("lang", "en")
    lang = lang or primary
    cit_cache: dict[tuple, dict] = {}
    stats = {"checked": 0, "verified": 0, "failed": 0, "ocr_backed": 0}
    reports: dict[str, dict] = {}
    loaded: dict[str, dict] = {}

    def check_cit(c: dict) -> dict:
        key = (c.get("source_id"), c.get("page"), c.get("quote"))
        if key not in cit_cache:
            cit_cache[key] = verify_citation(course, c)
            stats["checked"] += 1
            stats["verified" if cit_cache[key]["ok"] else "failed"] += 1
            stats["ocr_backed"] += 1 if cit_cache[key].get("ocr") else 0
        return cit_cache[key]

    topic_ids: set[str] | None = None
    order = ["topic-map", "summaries", "explanations", "formula-sheet", "mindmap", "question-bank", "flashcards", "qa-report"]
    for name in order:
        rel = artifact_path(name, lang, primary)
        p = course.root / rel
        rep = Report(name, rel)
        if not p.exists():
            rep.status = "missing"
            reports[name] = rep.as_dict()
            continue
        try:
            data = load_json(p, strict=True)
        except JsonLoadError as e:
            rep.status = "invalid"
            rep.add("error", None, "json", str(e))
            reports[name] = rep.as_dict()
            continue
        if not isinstance(data, dict):
            rep.status = "invalid"
            rep.add("error", None, "json", "top level must be an object")
            reports[name] = rep.as_dict()
            continue
        schema = SCHEMAS[name]
        lists = _item_lists(name, data)
        rep.items_total = sum(len(v) for _, v in lists)

        # Schema: map item-level errors to the item; anything else makes the artifact invalid.
        for path, msg in check_schema(data, schema):
            m = re.match(r"^\$\.(\w+)\[(\d+)\]", path)
            if m and isinstance(data.get(m.group(1)), list):
                item = data[m.group(1)][int(m.group(2))]
                iid = item.get("id") if isinstance(item, dict) and isinstance(item.get("id"), str) else f"{m.group(1)}[{m.group(2)}]"
                if name == "qa-report":
                    rep.add("warn", None, "schema", f"{path}: {msg}")
                else:
                    rep.add("error", iid, "schema", f"{path}: {msg}")
            else:
                rep.status = "invalid"
                rep.add("error", None, "schema", f"{path}: {msg}")
        if rep.status == "invalid":
            reports[name] = rep.as_dict()
            continue
        if data.get("lang") and name != "qa-report" and data["lang"] != lang:
            rep.add("warn", None, "lang", f"artifact lang is '{data['lang']}' but the build language is '{lang}'")

        # Stable, unique IDs.
        seen: dict[str, str] = {}
        for key, items in lists:
            for i, it in enumerate(items):
                if not isinstance(it, dict):
                    continue
                iid = it.get("id")
                if not isinstance(iid, str):
                    continue
                if iid in seen:
                    rep.add("error", iid, "duplicate_id", f"id '{iid}' used twice ({seen[iid]} and {key}[{i}])")
                seen[iid] = f"{key}[{i}]"

        # Citations and provenance, item by item.
        for key, items in lists:
            for it in items:
                if not isinstance(it, dict) or not isinstance(it.get("id"), str):
                    continue
                iid = it["id"]
                for c in _citations_of(it):
                    r = check_cit(c)
                    if not r["ok"]:
                        sug = f" (found on {r['suggestion']['label']})" if r.get("suggestion") else ""
                        rep.add("error", iid, "citation", f"{c.get('source_id')} p.{c.get('page')}: {r['problem']}{sug}")
                    elif r.get("ocr"):
                        rep.add("info", iid, "citation_ocr", f"citation relies on OCR or automatic-transcript text ({r['label']})")
                for b in _blocks_of(it):
                    if b.get("provenance") == "source":
                        good = [c for c in b.get("citations", []) if check_cit(c)["ok"]]
                        if not good:
                            rep.add("error", iid, "provenance",
                                    "marked as source content but has no verified citation; cite it or mark it ai_explanation")
                for t in _texts_of(it):
                    if PREDICTION_RE.search(t):
                        rep.add("error", iid, "exam_prediction",
                                f"claims to predict exam content: '{PREDICTION_RE.search(t).group(0)}'")
                if topic_ids is not None and it.get("topic_id") and it["topic_id"] not in topic_ids and name != "topic-map":
                    rep.add("warn", iid, "topic_ref", f"topic_id '{it['topic_id']}' is not in the topic map")

        globals()[f"_check_{name.replace('-', '_')}"](data, rep, course, check_cit)
        if name == "topic-map":
            topic_ids = {t["id"] for t in data.get("topics", []) if isinstance(t, dict)}
        loaded[name] = data
        reports[name] = rep.as_dict()

    # QA agent findings with exclude=true remove items from their artifact.
    qa = loaded.get("qa-report")
    if qa:
        for f in qa.get("findings", []):
            tgt = reports.get(f.get("artifact"))
            if f.get("exclude") and tgt and tgt["status"] not in ("missing", "invalid"):
                if f["item_id"] not in tgt["excluded"]:
                    tgt["excluded"].append(f["item_id"])
                    tgt["items_excluded"] += 1
                    tgt["issues"].append({"severity": "error", "item_id": f["item_id"], "code": "qa_agent",
                                          "message": f["problem"]})
                    tgt["status"] = "partial"

    out = {"schema_version": SCHEMA_VERSION, "validated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "lang": lang, "artifacts": reports, "citations": stats,
           "ok": all(r["status"] in ("valid", "missing") for r in reports.values())}
    if write:
        dump_json(course.root / "qa" / (f"validation-report.{lang}.json" if lang != primary else "validation-report.json"), out)
    return out


# ------------------------------------------------------------------ per-artifact checks

def _tree_ok(nodes: list[dict], parent_key: str, rep: Report, what: str) -> None:
    ids = {n["id"] for n in nodes if isinstance(n, dict) and "id" in n}
    for n in nodes:
        p = n.get(parent_key)
        if p is not None and p not in ids:
            rep.add("error", n["id"], "parent", f"{what} parent '{p}' does not exist")
    parent = {n["id"]: n.get(parent_key) for n in nodes}
    for start in parent:
        seen, cur = set(), start
        while cur is not None:
            if cur in seen:
                rep.add("error", start, "cycle", f"{what} hierarchy has a cycle through '{cur}'")
                break
            seen.add(cur)
            cur = parent.get(cur)


def _check_topic_map(data, rep, course, check_cit):
    _tree_ok(data.get("topics", []), "parent", rep, "topic")
    for t in data.get("topics", []):
        for s in t.get("sources", []):
            if s.get("source_id") not in course.sources:
                rep.add("error", t["id"], "source", f"unknown source_id '{s.get('source_id')}'")
            else:
                n = len(course.extracted(s["source_id"])["units"])
                bad = [p for p in s.get("pages", []) if p > n]
                if bad:
                    rep.add("error", t["id"], "pages", f"pages {bad} do not exist in {course.sources[s['source_id']]['filename']} (1-{n})")
        for c in t.get("exam_evidence", []):
            if c.get("source_id") in course.sources and course.sources[c["source_id"]]["type"] != "PAST_EXAM":
                rep.add("error", t["id"], "exam_evidence", "exam_evidence must cite a PAST_EXAM source")
    for c in data.get("conflicts", []):
        srcs = {(p.get("source_id"), p.get("citation", {}).get("page")) for p in c.get("positions", [])}
        if len(srcs) < 2:
            rep.add("error", c["id"], "conflict", "a conflict needs positions from at least two different places")


def _check_summaries(data, rep, course, check_cit):
    if not data.get("quick"):
        rep.add("warn", None, "empty", "quick review summary is empty")


def _check_explanations(data, rep, course, check_cit):
    for c in data.get("concepts", []):
        lv = c.get("levels", {})
        texts = [norm_match(lv.get(k, {}).get("text", "")) for k in ("beginner", "intermediate", "advanced")]
        if len(set(texts)) < 3:
            rep.add("warn", c["id"], "levels", "two explanation levels are identical")


def _check_formula_sheet(data, rep, course, check_cit):
    for f in data.get("formulas", []):
        st = f.get("status")
        if f.get("latex") and not latex_ok(f["latex"]):
            rep.add("error", f["id"], "latex", "LaTeX has unbalanced braces or \\left/\\right")
        if st in ("from_source", "reconstructed") and not f.get("latex"):
            rep.add("error", f["id"], "latex", f"status {st} needs the formula in `latex`")
        if st == "reconstructed" and not (f.get("source_text") and f.get("notes")):
            rep.add("error", f["id"], "reconstructed",
                    "a reconstructed formula needs `source_text` (what the PDF shows) and `notes` (what was repaired and why)")
        if st == "damaged" and f.get("latex"):
            rep.add("error", f["id"], "damaged", "a damaged formula must not carry a guessed `latex`; leave it out")
        if not any(check_cit(c)["ok"] for c in f.get("citations", [])):
            rep.add("error", f["id"], "citation", "every formula needs a verified citation (formulas are never invented)")


def _check_mindmap(data, rep, course, check_cit):
    nodes = data.get("nodes", [])
    ids = {n["id"] for n in nodes}
    root = data.get("root")
    if root not in ids:
        rep.status = "invalid"
        rep.add("error", None, "root", f"root '{root}' is not a node")
        return
    for n in nodes:
        if n["id"] == root and n.get("parent") is not None:
            rep.add("error", n["id"], "root", "root node must have parent null")
        if n["id"] != root and n.get("parent") is None:
            rep.add("error", n["id"], "orphan", "only the root may have parent null")
        if n["kind"] == "formula" and n.get("latex") and not latex_ok(n["latex"]):
            rep.add("error", n["id"], "latex", "unbalanced LaTeX")
    _tree_ok(nodes, "parent", rep, "node")
    rels = data.get("relations", [])
    for i, r in enumerate(rels):
        if r.get("from") not in ids or r.get("to") not in ids:
            rep.add("warn", None, "relation", f"relations[{i}] points to a missing node; it is dropped")
        elif r["from"] == r["to"]:
            rep.add("warn", None, "relation", f"relations[{i}] links a node to itself; it is dropped")
    if not rels:
        rep.add("warn", None, "relations", "no cross-links: the map only shows a hierarchy, not conceptual relationships")


def _check_question_bank(data, rep, course, check_cit):
    qs = data.get("questions", [])
    ids = {q["id"] for q in qs}
    for q in qs:
        qid, t, ans = q["id"], q["type"], q.get("answer")
        def err(msg, code="answer"):
            rep.add("error", qid, code, msg)
        if t == "mcq":
            opts = q.get("options") or []
            oids = [o["id"] for o in opts]
            if len(opts) < 3:
                err("multiple choice needs at least 3 options", "options")
            if len(set(oids)) != len(oids) or len({norm_match(o["text"]) for o in opts}) != len(opts):
                err("options have duplicate ids or texts", "options")
            if not isinstance(ans, str) or ans not in oids:
                err(f"answer must be the id of one option ({', '.join(oids)})")
        elif t == "true_false":
            if not isinstance(ans, bool):
                err("answer must be true or false")
        elif t == "fill_blank":
            n = len(BLANK_RE.findall(q["stem"]))
            if n == 0:
                err("stem needs a blank written as ____", "stem")
            if not isinstance(ans, list) or len(ans) != n:
                err(f"answer must be a list with one entry per blank ({n})")
            elif not all((isinstance(a, str) and a.strip()) or (isinstance(a, list) and a and all(isinstance(x, str) and x.strip() for x in a)) for a in ans):
                err("each blank answer is a string or a list of accepted strings")
        elif t == "matching":
            pairs = q.get("pairs") or []
            if len(pairs) < 3:
                err("matching needs at least 3 pairs", "pairs")
            if len({norm_match(p["left"]) for p in pairs}) != len(pairs) or len({norm_match(p["right"]) for p in pairs}) != len(pairs):
                err("matching pairs must be unique on both sides", "pairs")
        elif t == "calculation":
            ok = (isinstance(ans, (int, float)) and not isinstance(ans, bool)) or (isinstance(ans, str) and ans.strip()) or (
                isinstance(ans, dict) and isinstance(ans.get("value"), (int, float)) and not isinstance(ans.get("value"), bool))
            if not ok:
                err("calculation answer is a number, a string, or {value, unit, tolerance}")
            if isinstance(ans, dict) and "tolerance" in ans and not (isinstance(ans["tolerance"], (int, float)) and ans["tolerance"] >= 0):
                err("tolerance must be a non-negative number")
        elif t == "code_analysis":
            if not (q.get("code") or "").strip():
                err("code analysis needs `code`", "code")
            if q.get("options"):
                if ans not in [o["id"] for o in q["options"]]:
                    err("answer must be the id of one option")
            elif not (isinstance(ans, str) and ans.strip()):
                err("answer must be a model answer string")
        else:  # short_answer, long_answer, essay, practical
            if not (isinstance(ans, str) and ans.strip()):
                err("answer must be a model answer (string)")
            if t in ("essay", "long_answer") and not q.get("rubric"):
                rep.add("warn", qid, "rubric", "long answers should have a marking rubric")
        if t not in ("mcq", "code_analysis") and q.get("options"):
            rep.add("warn", qid, "options", f"`options` is ignored for {t}")
        verified = [c for c in q.get("citations", []) if check_cit(c)["ok"]]
        if q["origin"] == "source_based" and not verified:
            err("source-based question needs at least one verified citation", "origin")
        if q["origin"] == "exam_pattern":
            if not any(course.sources.get(c["source_id"], {}).get("type") == "PAST_EXAM" for c in verified):
                err("exam_pattern questions must cite a PAST_EXAM source that shows the pattern", "origin")
        if q["origin"] == "ai_application" and not verified:
            rep.add("warn", qid, "origin", "application question with no citation to the concept it applies")
    for e in data.get("exams", []):
        missing = [x for x in e["question_ids"] if x not in ids]
        if missing:
            rep.add("error", e["id"], "exam", f"exam refers to missing questions {missing}")


def _check_flashcards(data, rep, course, check_cit):
    cards = data.get("cards", [])
    seen: list[tuple[str, set, str]] = []
    for c in cards:
        front_norm = norm_match(c["front"])
        toks = set(tokens(c["front"]))
        for fn, ft, fid in seen:
            if front_norm == fn or (len(toks) >= 3 and jaccard(toks, ft) >= 0.8):
                rep.add("error", c["id"], "duplicate", f"duplicate of card {fid}")
                break
        else:
            seen.append((front_norm, toks, c["id"]))
        if c["front"].count("?") + c["front"].count("؟") > 1:
            rep.add("warn", c["id"], "focus", "front asks more than one question; keep one learning objective per card")
        if len(c["back"]) > 600:
            rep.add("warn", c["id"], "length", "answer is long; flashcard answers should be concise")


def _check_qa_report(data, rep, course, check_cit):
    pass


def excluded_ids(validation: dict, name: str) -> set[str]:
    r = validation["artifacts"].get(name, {})
    return set(r.get("excluded", []))


def usable(validation: dict, name: str) -> bool:
    return validation["artifacts"].get(name, {}).get("status") in ("valid", "partial")


__all__ = ["validate_course", "check_schema", "excluded_ids", "usable", "ARTIFACT_PATHS"]
