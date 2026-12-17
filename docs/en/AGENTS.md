# Agents

All agent files are in `.claude/agents/`. Each receives the course folder, the language and the `sv.py` path from
the orchestrator, reads the rules in `.claude/skills/studyvisual/references/`, writes one kind of artifact, runs
`sv.py validate` on it and fixes its own errors before returning.

| Agent | Writes | Notes |
|---|---|---|
| `sv-source-ingestion` | nothing (uses `sv.py reclassify`) | reviews classifications, reports extraction problems |
| `sv-source-reconciliation` | `analysis/topic-map.json` | topics + page ranges, terminology, judged conflicts, gaps, duplicates |
| `sv-academic-summarizer` | `summaries/`, `explanations/`, `formulas/` | summaries of all kinds, three-level explanations, formula & code sheet |
| `sv-mindmap` | `mindmaps/mindmap.json` | hierarchy + typed relations |
| `sv-assessment` | `assessments/question-bank.json` | 10 question types, practice exams, no predictions |
| `sv-flashcard` | `flashcards/flashcards.json` | 6 formats, one fact per card, stable ids |
| `sv-visual-explainer` | `visual/paper.json`, `visual/candidates.json` | hands chosen topics to the arXivisual video agents |
| `sv-localization` | `<name>.<lang>.json`, glossary translations | keeps ids, citations, quotes, math, code |
| `sv-quality-assurance` | `qa/qa-report.json` | re-derives answer keys, checks support, tone, terminology |

Reused from arXivisual for videos: `arxiv-viz-planner`, `arxiv-manim-generator`, `arxiv-visual-qa`.

## Why subagents
Each agent starts with a clean context, so large courses can be split (one summarizer per chapter, one assessment
agent per topic group) and independent artifacts are produced in parallel. Agents never call each other; the
orchestrator (the `/studyvisual` skill) sequences them and routes validator errors back to the agent that wrote the
item.

## Repair loop
`sv.py validate` errors are specific: item id, code (`citation`, `answer`, `origin`, `exam_prediction`, `damaged`,
`duplicate`, `cycle`, `schema`, …) and a message. The orchestrator sends them to the author agent (max 2 rounds).
Items still failing stay excluded and are listed in the final report.
