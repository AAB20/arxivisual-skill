"""Studyvisual core library: ingestion, evidence, analysis, validation, exports and the study reader.

Everything here is deterministic and testable. Judgement work (summaries, questions, flashcards,
conflict decisions) is done by Claude Code subagents; this library checks what they write.
"""
__version__ = "1.0.0"
SCHEMA_VERSION = "1.0"

SOURCE_TYPES = ["LECTURE", "PROFESSOR_NOTES", "TEXTBOOK", "ACADEMIC_REFERENCE", "PAST_EXAM", "SUPPLEMENTARY_MATERIAL"]

# Lower number = more authority for that role. Users override with --priority.
DEFAULT_PRIORITY = {
    "LECTURE": 1,               # what was actually taught
    "PROFESSOR_NOTES": 1,       # professor's terminology and expectations
    "TEXTBOOK": 2,              # systematic theory
    "ACADEMIC_REFERENCE": 3,    # deeper context and evidence
    "PAST_EXAM": 2,             # evidence of tested concepts and formats; never a prediction
    "SUPPLEMENTARY_MATERIAL": 4,
}

ROLE_NOTES = {
    "LECTURE": "Defines what was actually taught.",
    "PROFESSOR_NOTES": "Primary reference for the professor's terminology, explanations and course expectations.",
    "TEXTBOOK": "Systematic theoretical explanations and foundational knowledge.",
    "ACADEMIC_REFERENCE": "Additional evidence, definitions and deeper technical context.",
    "PAST_EXAM": "Evidence of previously tested concepts and question formats; never a guarantee of future questions.",
    "SUPPLEMENTARY_MATERIAL": "Extra material; lowest authority unless the user says otherwise.",
}

LANGS = ("en", "ar", "tr", "ckb", "kmr")   # ckb = Kurdish Sorani (Arabic script), kmr = Kurdish Kurmanji (Latin)
RTL_LANGS = ("ar", "ckb")
