"""Study modes -> pipeline steps. The orchestrator (SKILL.md) runs `sv.py modes` to know what to run."""
from __future__ import annotations

MODES = {
    "quick": ["ingest", "analyze", "topic-map", "summaries:quick", "build"],
    "full": ["ingest", "analyze", "reconcile", "glossary", "topic-map", "summaries", "explanations", "formulas", "mindmap",
             "questions", "flashcards", "qa", "build"],
    "exam": ["ingest", "analyze", "reconcile", "glossary", "topic-map", "summaries:exam", "formulas", "questions", "qa", "build"],
    "flashcards": ["ingest", "analyze", "glossary", "topic-map", "flashcards", "qa", "build"],
    "recall": ["ingest", "analyze", "glossary", "topic-map", "flashcards", "questions", "qa", "build"],
    "mindmap": ["ingest", "analyze", "reconcile", "topic-map", "mindmap", "qa", "build"],
    "visual": ["ingest", "analyze", "reconcile", "topic-map", "mindmap", "videos", "qa", "build"],
    "revision": ["analytics", "questions:weak", "flashcards:weak", "qa", "build"],
    "summary": ["ingest", "analyze", "reconcile", "glossary", "topic-map", "summaries", "formulas", "qa", "build"],
}
ALIASES = {"active-recall": "recall", "active_recall": "recall", "exam-prep": "exam", "visual-learning": "visual"}
ORDER = ["ingest", "analyze", "reconcile", "glossary", "topic-map", "analytics", "summaries", "explanations", "formulas",
         "mindmap", "questions", "flashcards", "videos", "qa", "build"]

# Which agent does each step, and what can run in parallel (same wave).
AGENTS = {
    "ingest": "sv-source-ingestion", "reconcile": "sv-source-reconciliation", "glossary": "sv-localization",
    "topic-map": "sv-source-reconciliation", "summaries": "sv-academic-summarizer", "explanations": "sv-academic-summarizer",
    "formulas": "sv-academic-summarizer", "mindmap": "sv-mindmap", "questions": "sv-assessment",
    "flashcards": "sv-flashcard", "videos": "sv-visual-explainer, then sv.py video (--from all for the study material; --engine manim with sv-manim-generator)",
    "qa": "sv-quality-assurance",
}
WAVES = [["ingest"], ["analyze"], ["reconcile", "topic-map"], ["glossary", "analytics"],
         ["summaries", "explanations", "formulas", "mindmap", "questions", "flashcards", "videos"], ["qa"], ["build"]]


def steps_for(modes: list[str]) -> dict:
    wanted: dict[str, set[str]] = {}
    unknown = []
    for m in modes or ["full"]:
        m = ALIASES.get(m.strip().lower(), m.strip().lower())
        if m not in MODES:
            unknown.append(m)
            continue
        for s in MODES[m]:
            base, _, variant = s.partition(":")
            wanted.setdefault(base, set())
            if variant:
                wanted[base].add(variant)
            else:
                wanted[base].add("all")
    if unknown:
        raise SystemExit(f"unknown mode(s): {', '.join(unknown)}; choose from {', '.join(MODES)}")
    # reconcile and topic-map are one agent run; topic-map always needs reconcile output when there are 2+ sources.
    steps = [s for s in ORDER if s in wanted]
    waves = [[s for s in w if s in wanted] for w in WAVES]
    return {"steps": [{"step": s, "variants": sorted(wanted[s]), "agent": AGENTS.get(s, "script")} for s in steps],
            "waves": [w for w in waves if w]}
