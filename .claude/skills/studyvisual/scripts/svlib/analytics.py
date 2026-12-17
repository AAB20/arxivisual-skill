"""Learning analytics from a progress file exported by the study reader."""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from pathlib import Path

from . import SCHEMA_VERSION
from .fsrs import bucket, retrievability
from .i18n import t
from .textutil import dump_json, load_json
from .validate import check_schema
from .schemas import SCHEMAS, artifact_path

MIN_ATTEMPTS = 3


def _days(iso: str) -> float:
    d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.timestamp() / 86400


def report(course_dir: Path, progress_path: Path, lang: str | None = None, now: dt.datetime | None = None) -> dict:
    course_dir = Path(course_dir)
    manifest = load_json(course_dir / "manifest.json")
    primary = manifest.get("lang", "en")
    lang = lang or primary
    progress = load_json(progress_path)
    errs = check_schema(progress, SCHEMAS["progress"])
    if errs:
        raise SystemExit("progress file is not valid: " + "; ".join(f"{p}: {m}" for p, m in errs[:5]))
    if progress["course_id"] != manifest.get("course_id"):
        raise SystemExit(f"progress belongs to course '{progress['course_id']}', not '{manifest.get('course_id')}'")
    qb = load_json(course_dir / artifact_path("question-bank", lang, primary), default={"questions": []})
    fc = load_json(course_dir / artifact_path("flashcards", lang, primary), default={"cards": []})
    tm = load_json(course_dir / artifact_path("topic-map", lang, primary), default={"topics": []})
    topic_title = {x["id"]: x["title"] for x in tm.get("topics", [])}
    q_topic = {q["id"]: q["topic_id"] for q in qb.get("questions", [])}
    c_topic = {c["id"]: c.get("topic_id") for c in fc.get("cards", [])}
    now = now or dt.datetime.now(dt.timezone.utc)
    now_days = now.timestamp() / 86400

    per = defaultdict(lambda: {"attempts": 0, "graded": 0, "correct": 0.0, "self_graded": 0, "last": None,
                               "cards": Counter()})
    attempts = progress.get("attempts", [])
    for a in attempts:
        tid = a.get("topic_id") or q_topic.get(a["qid"]) or "_unknown"
        p = per[tid]
        p["attempts"] += 1
        if a.get("self_graded"):
            p["self_graded"] += 1
        if a.get("correct") is not None or a.get("score") is not None:
            p["graded"] += 1
            p["correct"] += a["score"] if a.get("score") is not None else (1.0 if a["correct"] else 0.0)
        p["last"] = max(p["last"] or a["at"], a["at"])

    buckets = Counter()
    rets = []
    for cid in c_topic:
        st = progress.get("cards", {}).get(cid)
        b = bucket(st, now_days)
        buckets[b] += 1
        per[c_topic[cid] or "_unknown"]["cards"][b] += 1
        if st and st.get("last_review") is not None and st.get("stability"):
            rets.append(retrievability(now_days - st["last_review"], st["stability"]))

    topics = []
    for tid, p in per.items():
        acc = p["correct"] / p["graded"] if p["graded"] else None
        if p["attempts"] == 0:
            status = "not_practised"        # only flashcards seen for this topic
        elif p["graded"] < MIN_ATTEMPTS:
            status = "insufficient_data"
        elif acc < 0.6:
            status = "weak"
        elif acc < 0.8:
            status = "developing"
        else:
            status = "strong"
        topics.append({"topic_id": tid, "title": topic_title.get(tid, tid), "attempts": p["attempts"],
                       "graded": p["graded"], "accuracy": None if acc is None else round(acc, 3),
                       "self_graded": p["self_graded"], "last_attempt": p["last"], "status": status,
                       "cards": dict(p["cards"])})
    never = [x for x in topic_title if x not in per]
    for tid in never:
        topics.append({"topic_id": tid, "title": topic_title[tid], "attempts": 0, "graded": 0, "accuracy": None,
                       "self_graded": 0, "last_attempt": None, "status": "not_practised", "cards": {}})
    rank = {"weak": 0, "developing": 1, "not_practised": 2, "insufficient_data": 3, "strong": 4}
    topics.sort(key=lambda x: (rank[x["status"]], x["accuracy"] if x["accuracy"] is not None else 1))
    weak = [x for x in topics if x["status"] in ("weak", "developing") or x["cards"].get("difficult")]

    graded = [a for a in attempts if a.get("correct") is not None or a.get("score") is not None]
    total_score = sum(a["score"] if a.get("score") is not None else (1.0 if a["correct"] else 0.0) for a in graded)
    days = Counter(a["at"][:10] for a in progress.get("reviews", []))
    rec = []
    for x in weak[:5]:
        rec.append(t(lang, "rec_weak", topic=x["title"], acc=round((x["accuracy"] or 0) * 100)))
    if buckets.get("due"):
        rec.append(t(lang, "rec_due", n=buckets["due"]))
    for x in [x for x in topics if x["status"] == "not_practised"][:3]:
        rec.append(t(lang, "rec_never", topic=x["title"]))
    out = {
        "schema_version": SCHEMA_VERSION, "course_id": manifest["course_id"],
        "generated_at": now.isoformat(timespec="seconds"),
        "disclaimer": t(lang, "analytics_disclaimer"),
        "totals": {"attempts": len(attempts), "questions_answered": len({a["qid"] for a in attempts}),
                   "graded_attempts": len(graded),
                   "accuracy": round(total_score / len(graded), 3) if graded else None,
                   "self_graded": sum(1 for a in attempts if a.get("self_graded")),
                   "reviews": len(progress.get("reviews", [])),
                   "review_days": dict(sorted(days.items()))},
        "topics": topics,
        "weak_topics": [x["topic_id"] for x in weak],
        "flashcards": {"buckets": dict(buckets),
                       "mean_retrievability": round(sum(rets) / len(rets), 3) if rets else None,
                       "cards_total": len(c_topic)},
        "exams": progress.get("exams", []),
        "recommendations": rec,
    }
    errs = check_schema(out, SCHEMAS["learning-report"])
    assert not errs, errs
    dump_json(course_dir / "analytics" / "learning-report.json", out)
    md = [f"# {t(lang, 'weakness_report')}\n", f"> {out['disclaimer']}\n"]
    acc = out["totals"]["accuracy"]
    md.append(f"- {t(lang, 'answered')}: {out['totals']['questions_answered']}")
    md.append(f"- {t(lang, 'accuracy')}: {'-' if acc is None else str(round(acc * 100)) + '%'}")
    md.append(f"- {t(lang, 'fc_due')}: {buckets.get('due', 0)} · {t(lang, 'fc_difficult')}: {buckets.get('difficult', 0)}"
              f" · {t(lang, 'fc_mastered')}: {buckets.get('mastered', 0)}\n")
    md.append(f"## {t(lang, 'by_topic')}\n")
    md.append(f"| {t(lang, 'topic')} | {t(lang, 'attempts')} | {t(lang, 'accuracy')} | {t(lang, 'status')} |")
    md.append("|---|---|---|---|")
    for x in topics:
        a = "-" if x["accuracy"] is None else f"{round(x['accuracy'] * 100)}%"
        md.append(f"| {x['title']} | {x['attempts']} | {a} | {t(lang, 'st_' + x['status'])} |")
    if rec:
        md.append(f"\n## {t(lang, 'recommendations')}\n")
        md += [f"- {r}" for r in rec]
    (course_dir / "analytics" / "weakness-report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return out
