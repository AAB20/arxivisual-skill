"""Shared helpers for the Studyvisual test suite (stdlib unittest)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SV_SCRIPTS = ROOT / ".claude" / "skills" / "studyvisual" / "scripts"
AXV_SCRIPTS = ROOT / ".claude" / "skills" / "arxivisual" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
ARTIFACTS = FIXTURES / "artifacts"

for p in (str(SV_SCRIPTS), str(FIXTURES)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Placeholder -> fixture filename. Artifacts in tests/fixtures/artifacts use
# {{LEC}} etc. because source ids are content hashes that differ per machine
# only if the generated fixture bytes differ.
PLACEHOLDERS = {
    "LEC": "CS201_Lecture3_slides.pdf",
    "TXT": "Algorithms_textbook_chapter2.pdf",
    "HND": "CS201_handout_sorting.docx",
    "PPT": "Lecture4_hashing.pptx",
    "EXM": "CS201_midterm_2024.pdf",
    "ARB": "محاضرة_1_الخوارزميات.pdf",
    "TRK": "ders2_veri_yapilari.pdf",
}

ARTIFACT_FILES = {
    "topic-map": "analysis/topic-map.json",
    "summaries": "summaries/summaries.json",
    "explanations": "explanations/explanations.json",
    "formula-sheet": "formulas/formula-sheet.json",
    "mindmap": "mindmaps/mindmap.json",
    "question-bank": "assessments/question-bank.json",
    "flashcards": "flashcards/flashcards.json",
    "qa-report": "qa/qa-report.json",
}


def run_sv(*args, check=True):
    """Run sv.py as a subprocess and return (returncode, parsed-json-or-text)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, str(SV_SCRIPTS / "sv.py"), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", env=env)
    out = proc.stdout
    try:
        data = json.loads(out)
    except ValueError:
        data = out
    if check and proc.returncode != 0:
        raise AssertionError(f"sv.py {' '.join(map(str, args))} failed ({proc.returncode}):\n{out}\n{proc.stderr}")
    return proc.returncode, data


def source_ids(course: Path) -> dict:
    idx = json.loads((course / "sources" / "source-index.json").read_text(encoding="utf-8"))
    return {s["filename"]: s["source_id"] for s in idx["sources"]}


def resolve(text: str, ids: dict) -> str:
    for key, fn in PLACEHOLDERS.items():
        if fn in ids:
            text = text.replace("{{%s}}" % key, ids[fn])
    return text


def install_artifacts(course: Path, only=None, lang: str | None = None):
    """Copy fixture artifacts into a course. lang="ar" installs tests/fixtures/artifacts/ar/*
    as <name>.ar.json next to the primary-language files."""
    ids = source_ids(course)
    folder = ARTIFACTS / lang if lang else ARTIFACTS
    for name, rel in ARTIFACT_FILES.items():
        if only and name not in only:
            continue
        src = folder / f"{name}.json"
        if not src.exists():
            continue
        dst = course / rel
        if lang:
            dst = dst.with_name(f"{dst.stem}.{lang}.json")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(resolve(src.read_text(encoding="utf-8"), ids), encoding="utf-8")


def load(course: Path, rel: str):
    return json.loads((course / rel).read_text(encoding="utf-8"))


def save(course: Path, rel: str, data):
    (course / rel).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class CourseFixture:
    """Builds fixtures once per process and copies a fresh ingested course on demand."""
    _base = None

    @classmethod
    def base(cls) -> Path:
        if cls._base is None:
            import make_fixtures
            tmp = Path(tempfile.mkdtemp(prefix="sv-fixtures-"))
            src = tmp / "inputs"
            src.mkdir()
            make_fixtures.build_all(src)
            course = tmp / "course"
            run_sv("ingest", course, src, "--title", "CS201 Sorting", "--lang", "en", "--course-id", "cs201")
            cls._base = tmp
        return cls._base

    @classmethod
    def fresh(cls, with_artifacts=True) -> Path:
        base = cls.base()
        dst = Path(tempfile.mkdtemp(prefix="sv-course-")) / "course"
        shutil.copytree(base / "course", dst)
        if with_artifacts:
            install_artifacts(dst)
            install_artifacts(dst, lang="ar")
        return dst

    @classmethod
    def inputs(cls) -> Path:
        return cls.base() / "inputs"
