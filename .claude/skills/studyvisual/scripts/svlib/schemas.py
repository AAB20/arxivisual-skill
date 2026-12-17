"""Versioned JSON Schemas (draft 2020-12 subset) for every Studyvisual artifact.

This module is the source of truth; `sv.py schemas --write` exports them to ../../schemas/*.schema.json.
Only a small, portable subset of JSON Schema is used so the built-in validator (validate.check_schema)
behaves exactly like `jsonschema` on these files.
"""
from __future__ import annotations

from . import SCHEMA_VERSION, SOURCE_TYPES

ID = {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,63}$"}
LANG = {"type": "string", "enum": ["en", "ar", "tr", "ckb", "kmr"]}
TEXT = {"type": "string", "minLength": 1}
VERSION = {"type": "string", "pattern": r"^1\.\d+$"}

CITATION = {
    "type": "object",
    "required": ["source_id", "page", "quote"],
    "additionalProperties": False,
    "properties": {
        "source_id": {"type": "string", "pattern": r"^src-[0-9a-f]{8}$"},
        "page": {"type": "integer", "minimum": 1},
        "quote": {"type": "string", "minLength": 3, "maxLength": 400},
        "note": {"type": "string"},
    },
}
CITATIONS = {"type": "array", "items": {"$ref": "#/$defs/citation"}}
PROVENANCE = {"type": "string", "enum": ["source", "ai_explanation", "inference"]}
BLOCK = {
    "type": "object",
    "required": ["id", "text", "provenance", "citations"],
    "additionalProperties": False,
    "properties": {"id": ID, "text": TEXT, "provenance": PROVENANCE, "citations": CITATIONS,
                   "topic_id": ID, "heading": {"type": "string"}},
}
DEFS = {"citation": CITATION, "block": BLOCK}


def _artifact(props: dict, required: list[str], title: str) -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://studyvisual.local/schemas/{title}.schema.json",
        "title": title,
        "type": "object",
        "required": ["schema_version", *required],
        "properties": {"schema_version": VERSION, **props},
        "$defs": DEFS,
    }


SCHEMAS: dict[str, dict] = {}

SCHEMAS["source-index"] = _artifact({
    "updated_at": {"type": "string"},
    "sources": {"type": "array", "items": {
        "type": "object",
        "required": ["source_id", "filename", "path", "sha256", "format", "type", "priority", "extraction", "classification"],
        "properties": {
            "source_id": {"type": "string", "pattern": r"^src-[0-9a-f]{8}$"},
            "filename": TEXT, "path": TEXT, "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "format": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{0,15}$"},
            "family": {"type": "string"}, "converted": {"type": "string"}, "paged_link": {"type": "boolean"},
            "type": {"type": "string", "enum": SOURCE_TYPES},
            "type_source": {"type": "string", "enum": ["heuristic", "user"]},
            "priority": {"type": "integer", "minimum": 0},
            "lang": {"type": "string"}, "units": {"type": "integer", "minimum": 0},
            "extraction": {"type": "object", "required": ["status", "warnings"]},
            "classification": {"type": "object", "required": ["type", "confidence", "reasons"]},
        }}},
}, ["sources"], "source-index")

SCHEMAS["extracted"] = _artifact({
    "source_id": {"type": "string"}, "filename": TEXT, "format": {"type": "string"},
    "lang": {"type": "string"}, "title": {"type": "string"},
    "units": {"type": "array", "items": {
        "type": "object",
        "required": ["page", "label", "kind", "text", "status", "warnings"],
        "properties": {"page": {"type": "integer", "minimum": 1}, "label": TEXT,
                       "kind": {"type": "string", "enum": ["page", "slide", "block", "image", "sheet", "cell", "segment"]},
                       "heading": {"type": "string"}, "section": {"type": "string"}, "text": {"type": "string"},
                       "lang": {"type": "string"},
                       "status": {"type": "string", "enum": ["ok", "ocr", "transcribed", "ocr_needed", "empty", "error"]},
                       "warnings": {"type": "array", "items": {"type": "string"}}}}},
    "outline": {"type": "array"},
    "extraction": {"type": "object", "required": ["status", "warnings"]},
}, ["source_id", "filename", "format", "units", "extraction"], "extracted")

SCHEMAS["topic-map"] = _artifact({
    "lang": LANG,
    "topics": {"type": "array", "minItems": 1, "items": {
        "type": "object", "required": ["id", "title", "parent", "sources"], "additionalProperties": False,
        "properties": {"id": ID, "title": TEXT, "title_original": {"type": "string"},
                       "parent": {"type": ["string", "null"]}, "order": {"type": "integer"},
                       "description": {"type": "string"}, "taught": {"type": "boolean"},
                       "sources": {"type": "array", "items": {"type": "object", "required": ["source_id", "pages"],
                                   "properties": {"source_id": {"type": "string"},
                                                  "pages": {"type": "array", "items": {"type": "integer", "minimum": 1}}}}},
                       "exam_evidence": CITATIONS}}},
    "terminology": {"type": "array", "items": {
        "type": "object", "required": ["id", "term", "original"], "additionalProperties": False,
        "properties": {"id": ID, "term": TEXT, "original": TEXT, "original_lang": {"type": "string"},
                       "translations": {"type": "object"}, "note": {"type": "string"}, "topic_id": ID,
                       "citations": CITATIONS}}},
    "conflicts": {"type": "array", "items": {
        "type": "object", "required": ["id", "term", "kind", "positions", "explanation"], "additionalProperties": False,
        "properties": {"id": ID, "topic_id": ID, "term": TEXT,
                       "kind": {"type": "string", "enum": ["definition", "formula", "notation", "fact", "scope", "terminology"]},
                       "positions": {"type": "array", "minItems": 2, "items": {
                           "type": "object", "required": ["source_id", "statement", "citation"], "additionalProperties": False,
                           "properties": {"source_id": {"type": "string"}, "statement": TEXT,
                                          "citation": {"$ref": "#/$defs/citation"}}}},
                       "explanation": TEXT, "is_real_conflict": {"type": "boolean"},
                       "recommendation": {"type": "string"}}}},
    "gaps": {"type": "array", "items": {
        "type": "object", "required": ["id", "kind", "description"], "additionalProperties": False,
        "properties": {"id": ID, "topic_id": ID, "description": TEXT, "citations": CITATIONS,
                       "kind": {"type": "string", "enum": ["taught_not_in_textbook", "textbook_only", "missing_explanation",
                                                           "missing_pages", "extraction_problem", "other"]}}}},
    "duplicates": {"type": "array"},
}, ["lang", "topics"], "topic-map")

SCHEMAS["summaries"] = _artifact({
    "lang": LANG,
    "comprehensive": {"type": "array", "items": {"$ref": "#/$defs/block"}},
    "quick": {"type": "array", "items": {"$ref": "#/$defs/block"}},
    "exam_focused": {"type": "array", "items": {"$ref": "#/$defs/block"}},
    "chapters": {"type": "array", "items": {
        "type": "object", "required": ["id", "title", "blocks"], "additionalProperties": False,
        "properties": {"id": ID, "title": TEXT, "topic_id": ID,
                       "blocks": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/block"}}}}},
    "definitions": {"type": "array", "items": {
        "type": "object", "required": ["id", "term", "text", "provenance", "citations"], "additionalProperties": False,
        "properties": {"id": ID, "term": TEXT, "term_original": {"type": "string"}, "text": TEXT, "topic_id": ID,
                       "provenance": PROVENANCE, "citations": CITATIONS}}},
    "comparisons": {"type": "array", "items": {
        "type": "object", "required": ["id", "title", "columns", "rows", "provenance", "citations"], "additionalProperties": False,
        "properties": {"id": ID, "title": TEXT, "topic_id": ID,
                       "columns": {"type": "array", "minItems": 2, "items": {"type": "string"}},
                       "rows": {"type": "array", "minItems": 1, "items": {
                           "type": "object", "required": ["label", "cells"],
                           "properties": {"label": TEXT, "cells": {"type": "array", "items": {"type": "string"}}}}},
                       "provenance": PROVENANCE, "citations": CITATIONS}}},
    "examples": {"type": "array", "items": {"$ref": "#/$defs/block"}},
    "misconceptions": {"type": "array", "items": {
        "type": "object", "required": ["id", "wrong", "right", "provenance", "citations"], "additionalProperties": False,
        "properties": {"id": ID, "wrong": TEXT, "right": TEXT, "topic_id": ID, "provenance": PROVENANCE,
                       "citations": CITATIONS}}},
}, ["lang", "quick"], "summaries")

SCHEMAS["explanations"] = _artifact({
    "lang": LANG,
    "concepts": {"type": "array", "items": {
        "type": "object", "required": ["id", "title", "levels"], "additionalProperties": False,
        "properties": {
            "id": ID, "title": TEXT, "title_original": {"type": "string"}, "topic_id": ID,
            "levels": {"type": "object", "required": ["beginner", "intermediate", "advanced"], "additionalProperties": False,
                       "properties": {k: {"$ref": "#/$defs/block"} for k in ("beginner", "intermediate", "advanced")}},
            "steps": {"type": "array", "items": {"type": "string"}},
            "real_world_example": {"$ref": "#/$defs/block"}, "technical_example": {"$ref": "#/$defs/block"},
            "analogy": {"$ref": "#/$defs/block"}, "derivation": {"$ref": "#/$defs/block"}}}},
}, ["lang", "concepts"], "explanations")

SCHEMAS["formula-sheet"] = _artifact({
    "lang": LANG,
    "formulas": {"type": "array", "items": {
        "type": "object", "required": ["id", "name", "status", "citations"], "additionalProperties": False,
        "properties": {
            "id": ID, "name": TEXT, "latex": {"type": "string"}, "topic_id": ID,
            "status": {"type": "string", "enum": ["from_source", "reconstructed", "damaged"]},
            "source_text": {"type": "string"}, "notes": {"type": "string"},
            "variables": {"type": "array", "items": {"type": "object", "required": ["symbol", "meaning"],
                          "properties": {"symbol": TEXT, "meaning": TEXT, "unit": {"type": "string"}}}},
            "application": {"type": "string"}, "example": {"type": "string"}, "citations": CITATIONS}}},
    "code": {"type": "array", "items": {
        "type": "object", "required": ["id", "title", "language", "code", "citations", "provenance"], "additionalProperties": False,
        "properties": {"id": ID, "title": TEXT, "language": TEXT, "code": TEXT, "explanation": {"type": "string"},
                       "topic_id": ID, "kind": {"type": "string", "enum": ["syntax", "command", "example", "algorithm"]},
                       "provenance": PROVENANCE, "citations": CITATIONS}}},
    "symbols": {"type": "array", "items": {
        "type": "object", "required": ["symbol", "meaning", "citations"],
        "properties": {"symbol": TEXT, "meaning": TEXT, "unit": {"type": "string"}, "citations": CITATIONS}}},
}, ["lang", "formulas"], "formula-sheet")

SCHEMAS["mindmap"] = _artifact({
    "lang": LANG, "root": ID,
    "nodes": {"type": "array", "minItems": 2, "items": {
        "type": "object", "required": ["id", "label", "kind", "parent"], "additionalProperties": False,
        "properties": {"id": ID, "label": TEXT, "label_original": {"type": "string"},
                       "kind": {"type": "string", "enum": ["root", "topic", "subtopic", "concept", "definition", "formula", "example"]},
                       "parent": {"type": ["string", "null"]}, "detail": {"type": "string"}, "latex": {"type": "string"},
                       "topic_id": ID, "citations": CITATIONS}}},
    "relations": {"type": "array", "items": {
        "type": "object", "required": ["from", "to", "type"], "additionalProperties": False,
        "properties": {"from": ID, "to": ID, "label": {"type": "string"},
                       "type": {"type": "string", "enum": ["depends_on", "part_of", "contrasts_with", "causes", "example_of",
                                                           "uses", "leads_to", "equivalent_to", "generalizes"]}}}},
}, ["lang", "root", "nodes", "relations"], "mindmap")

QTYPES = ["mcq", "true_false", "fill_blank", "short_answer", "long_answer", "essay", "matching", "calculation",
          "code_analysis", "practical"]
SCHEMAS["question-bank"] = _artifact({
    "lang": LANG,
    "questions": {"type": "array", "minItems": 1, "items": {
        "type": "object",
        "required": ["id", "type", "topic_id", "difficulty", "learning_objective", "origin", "stem", "explanation", "citations"],
        "additionalProperties": False,
        "properties": {
            "id": ID, "type": {"type": "string", "enum": QTYPES}, "topic_id": ID,
            "difficulty": {"type": "string", "enum": ["easy", "medium", "hard", "advanced"]},
            "learning_objective": TEXT,
            "origin": {"type": "string", "enum": ["source_based", "ai_application", "exam_pattern"]},
            "stem": TEXT, "code": {"type": "string"},
            "options": {"type": "array", "items": {"type": "object", "required": ["id", "text"], "additionalProperties": False,
                                                   "properties": {"id": ID, "text": TEXT}}},
            "answer": {}, "accept": {"type": "array", "items": {"type": "string"}},
            "pairs": {"type": "array", "items": {"type": "object", "required": ["left", "right"],
                                                 "properties": {"left": TEXT, "right": TEXT}}},
            "rubric": {"type": "array", "items": {"type": "object", "required": ["criterion", "points"],
                                                  "properties": {"criterion": TEXT, "points": {"type": "number", "minimum": 0}}}},
            "keywords": {"type": "array", "items": {"type": "string"}},
            "points": {"type": "number", "minimum": 0}, "explanation": TEXT, "citations": CITATIONS}}},
    "exams": {"type": "array", "items": {
        "type": "object", "required": ["id", "title", "question_ids"], "additionalProperties": False,
        "properties": {"id": ID, "title": TEXT, "question_ids": {"type": "array", "minItems": 1, "items": ID},
                       "duration_minutes": {"type": "integer", "minimum": 1}, "instructions": {"type": "string"}}}},
}, ["lang", "questions"], "question-bank")

SCHEMAS["flashcards"] = _artifact({
    "lang": LANG,
    "cards": {"type": "array", "minItems": 1, "items": {
        "type": "object", "required": ["id", "format", "front", "back", "provenance", "citations"], "additionalProperties": False,
        "properties": {"id": ID, "topic_id": ID,
                       "format": {"type": "string", "enum": ["definition", "qa", "term", "formula", "concept_example",
                                                             "problem_solution"]},
                       "front": TEXT, "back": TEXT, "provenance": PROVENANCE, "citations": CITATIONS,
                       "tags": {"type": "array", "items": {"type": "string"}}}}},
}, ["lang", "cards"], "flashcards")

SCHEMAS["qa-report"] = _artifact({
    "checked_at": {"type": "string"},
    "findings": {"type": "array", "items": {
        "type": "object", "required": ["artifact", "item_id", "severity", "problem"], "additionalProperties": False,
        "properties": {"artifact": {"type": "string", "enum": ["topic-map", "summaries", "explanations", "formula-sheet",
                                                                "mindmap", "question-bank", "flashcards", "visual"]},
                       "item_id": TEXT, "severity": {"type": "string", "enum": ["error", "warn", "info"]},
                       "problem": TEXT, "action": {"type": "string"}, "exclude": {"type": "boolean"}}}},
    "summary": {"type": "string"},
}, ["findings"], "qa-report")

SCHEMAS["progress"] = _artifact({
    "course_id": TEXT, "exported_at": {"type": "string"},
    "attempts": {"type": "array", "items": {
        "type": "object", "required": ["qid", "at"],
        "properties": {"qid": TEXT, "topic_id": {"type": "string"}, "correct": {"type": ["boolean", "null"]},
                       "score": {"type": "number", "minimum": 0, "maximum": 1}, "at": TEXT,
                       "mode": {"type": "string"}, "self_graded": {"type": "boolean"}}}},
    "cards": {"type": "object"},
    "reviews": {"type": "array", "items": {"type": "object", "required": ["cid", "rating", "at"],
                "properties": {"cid": TEXT, "rating": {"type": "integer", "minimum": 1, "maximum": 4}, "at": TEXT}}},
    "exams": {"type": "array"},
}, ["course_id", "attempts", "cards"], "progress")

SCHEMAS["learning-report"] = _artifact({
    "course_id": TEXT, "generated_at": TEXT, "disclaimer": TEXT,
    "totals": {"type": "object"}, "topics": {"type": "array"}, "weak_topics": {"type": "array"},
    "flashcards": {"type": "object"}, "exams": {"type": "array"}, "recommendations": {"type": "array"},
}, ["course_id", "generated_at", "disclaimer", "totals", "topics"], "learning-report")

SCHEMAS["evidence-map"] = _artifact({
    "claims": {"type": "array", "items": {"type": "object", "required": ["artifact", "item_id", "provenance", "citations"],
               "properties": {"artifact": TEXT, "item_id": TEXT, "provenance": {"type": "string"},
                              "citations": {"type": "array"}}}},
    "by_source": {"type": "object"},
}, ["claims", "by_source"], "evidence-map")

# Artifact file locations (relative to the course folder).
ARTIFACT_PATHS = {
    "topic-map": "analysis/topic-map.json",
    "summaries": "summaries/summaries.json",
    "explanations": "explanations/explanations.json",
    "formula-sheet": "formulas/formula-sheet.json",
    "mindmap": "mindmaps/mindmap.json",
    "question-bank": "assessments/question-bank.json",
    "flashcards": "flashcards/flashcards.json",
    "qa-report": "qa/qa-report.json",
}
LOCALIZED = {"summaries", "explanations", "formula-sheet", "mindmap", "question-bank", "flashcards", "topic-map"}


def artifact_path(name: str, lang: str | None = None, primary_lang: str | None = None) -> str:
    """Localized artifacts for a non-primary language live next to the primary as <name>.<lang>.json."""
    p = ARTIFACT_PATHS[name]
    if lang and primary_lang and lang != primary_lang and name in LOCALIZED:
        return p[:-5] + f".{lang}.json"
    return p


assert SCHEMA_VERSION.startswith("1.")
