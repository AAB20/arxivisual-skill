"""Ingest academic sources into a course folder: extract, classify, index. Re-runs are incremental."""
from __future__ import annotations

import datetime as dt
import os
import shutil
from pathlib import Path

from . import DEFAULT_PRIORITY, LANGS, ROLE_NOTES, SCHEMA_VERSION, SOURCE_TYPES, __version__
from .classify import classify
from .extract import ExtractionError, can_read, extract
from .formats import AUDIO_EXT, VIDEO_EXT, is_archive, unpack_archive
from .textutil import dump_json, load_json, sha256_file, slug


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def expand_inputs(inputs: list[str], skip_dir: Path | None = None) -> tuple[list[Path], list[dict]]:
    """Files from paths and folders (recursive). Never reads the course output folder itself.
    Every file is accepted if some reader can handle it (by extension or by content)."""
    files, rejected = [], []
    skip = skip_dir.resolve() if skip_dir else None

    def consider(f: Path) -> None:
        ok, why = can_read(f)
        if ok:
            files.append(f.resolve())
        elif why != "system or lock file":
            rejected.append({"file": str(f), "reason": why})

    for raw in inputs:
        p = Path(raw).expanduser()
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if skip and (f.resolve() == skip or skip in f.resolve().parents):
                    continue
                if any(part.startswith(".") for part in f.relative_to(p).parts):
                    continue  # hidden files and folders (.git, .ipynb_checkpoints, ...)
                if f.is_file():
                    consider(f)
        elif p.is_file():
            consider(p)
        else:
            rejected.append({"file": raw, "reason": "file or folder not found"})
    seen, unique = set(), []
    for f in files:
        if f not in seen:
            seen.add(f)
            unique.append(f)
    # A recording with a subtitle file next to it: the subtitles are the better transcript.
    names = {str(f).lower() for f in unique}
    final = []
    for f in unique:
        if f.suffix.lower() in AUDIO_EXT | VIDEO_EXT and any(
                str(f.with_suffix(x)).lower() in names for x in (".srt", ".vtt")):
            rejected.append({"file": str(f), "reason": "its subtitle file next to it is used instead"})
            continue
        final.append(f)
    return final, rejected


def parse_assignments(items: list[str] | None, what: str) -> dict[str, str]:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"--{what} expects NAME=VALUE, got '{it}'")
        k, v = it.rsplit("=", 1)
        out[k.strip()] = v.strip()
    return out


def load_manifest(course: Path) -> dict:
    return load_json(course / "manifest.json", default={})


def ingest(course: Path, inputs: list[str], course_id: str | None = None, title: str | None = None,
           types: list[str] | None = None, priorities: list[str] | None = None, ocr: str = "auto",
           copy_sources: bool = False, lang: str | None = None) -> dict:
    course = Path(course).resolve()
    (course / "sources" / "extracted").mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(course)
    if manifest and manifest.get("kind") != "studyvisual-course":
        raise SystemExit(f"{course} holds something else ({manifest.get('kind')}); pick another folder")
    index = load_json(course / "sources" / "source-index.json", default={"schema_version": SCHEMA_VERSION, "sources": []})
    overrides_path = course / "sources" / "overrides.json"
    overrides = load_json(overrides_path, default={})

    type_args = parse_assignments(types, "as")
    for k, v in type_args.items():
        if v.upper() not in SOURCE_TYPES:
            raise SystemExit(f"unknown source type '{v}'; use one of {', '.join(SOURCE_TYPES)}")
        overrides[k] = v.upper()
    if type_args:
        dump_json(overrides_path, overrides)

    policy = dict(DEFAULT_PRIORITY)
    policy.update(manifest.get("source_policy", {}).get("priority", {}))
    for k, v in parse_assignments(priorities, "priority").items():
        if k.upper() not in SOURCE_TYPES:
            raise SystemExit(f"unknown source type '{k}' in --priority")
        policy[k.upper()] = int(v)

    files, rejected = expand_inputs(inputs, skip_dir=course)
    by_id = {s["source_id"]: s for s in index.get("sources", [])}
    report = {"added": [], "unchanged": [], "failed": [], "rejected": rejected}

    work = course / "sources" / ".work"
    queue: list[tuple[Path, str]] = [(f, f.name) for f in files]
    while queue:
        f, display = queue.pop(0)
        digest = sha256_file(f)
        sid = "src-" + digest[:8]
        if is_archive(f):
            dest = course / "sources" / "archives" / sid
            try:
                members, warns = unpack_archive(f, dest)
            except ExtractionError as e:
                report["failed"].append({"file": str(f), "reason": str(e)})
                continue
            report.setdefault("archives", []).append({"file": display, "files": len(members), "warnings": warns})
            for w in warns:
                report["rejected"].append({"file": f"{display}/…", "reason": w})
            for m, inner in members:
                ok, why = can_read(m)
                if ok:
                    queue.append((m, f"{display}/{inner}"))
                elif why != "system or lock file":
                    report["rejected"].append({"file": f"{display}/{inner}", "reason": why})
            continue
        ext_path = course / "sources" / "extracted" / f"{sid}.json"
        if sid in by_id and ext_path.exists():
            entry = by_id[sid]
            entry["path"] = str(f)
            report["unchanged"].append(sid)
        else:
            try:
                data = extract(f, ocr=ocr, work_dir=work)
            except ExtractionError as e:
                report["failed"].append({"file": display, "reason": str(e)})
                continue
            converted = data.pop("converted_pdf", None)
            cls = classify(display, data)
            langs = {}
            for u in data["units"]:
                if u["lang"] != "und":
                    langs[u["lang"]] = langs.get(u["lang"], 0) + u["chars"]
            main_lang = max(langs, key=langs.get) if langs else "und"
            extracted = {"schema_version": SCHEMA_VERSION, "source_id": sid, "filename": display, "sha256": digest,
                         "lang": main_lang, "langs": langs, **data}
            dump_json(ext_path, extracted)
            entry = {"source_id": sid, "filename": display, "path": str(f), "sha256": digest,
                     "format": data["format"], "family": data.get("metadata", {}).get("family", ""),
                     "title": data["title"], "lang": main_lang,
                     "units": len(data["units"]), "extraction": data["extraction"],
                     "classification": cls, "added_at": now()}
            if converted:
                dest = course / "sources" / "converted" / f"{sid}.pdf"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(converted, dest)
                entry["converted"] = str(dest.relative_to(course)).replace("\\", "/")
            by_id[sid] = entry
            report["added"].append(sid)
        if copy_sources:
            dest = course / "sources" / "originals" / f"{sid}{f.suffix.lower()}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copyfile(f, dest)
            entry["copy"] = str(dest.relative_to(course)).replace("\\", "/")
    shutil.rmtree(work, ignore_errors=True)

    # Apply overrides (by source id, file name, or file stem) and priorities.
    for e in by_id.values():
        o = overrides.get(e["source_id"]) or overrides.get(e["filename"]) or overrides.get(Path(e["filename"]).stem)
        e["type"] = o or e["classification"]["type"]
        e["type_source"] = "user" if o else "heuristic"
        e["priority"] = policy[e["type"]]
        e["role"] = ROLE_NOTES[e["type"]]
        e["link"] = _link(course, e)
        e["paged_link"] = bool(e.get("converted")) or e["format"] == "pdf"

    sources = sorted(by_id.values(), key=lambda e: (e["priority"], e["filename"].lower()))
    index = {"schema_version": SCHEMA_VERSION, "updated_at": now(), "sources": sources}
    dump_json(course / "sources" / "source-index.json", index)

    cid = manifest.get("course_id") or course_id or slug(course.name)
    manifest = {
        "schema_version": SCHEMA_VERSION, "kind": "studyvisual-course", "generator": f"studyvisual {__version__}",
        "course_id": cid, "title": title or manifest.get("title") or cid,
        "lang": lang or manifest.get("lang") or _guess_lang(sources),
        "created_at": manifest.get("created_at") or now(), "updated_at": now(),
        "source_policy": {"priority": policy, "notes": ROLE_NOTES},
        "sources": [{"source_id": s["source_id"], "type": s["type"], "filename": s["filename"]} for s in sources],
        "limitations": _limitations(sources, report),
        "artifacts": manifest.get("artifacts", {}),
    }
    dump_json(course / "manifest.json", manifest)
    report["course"] = str(course)
    report["sources"] = [{"source_id": s["source_id"], "filename": s["filename"], "type": s["type"],
                          "type_source": s["type_source"], "confidence": s["classification"]["confidence"],
                          "reasons": s["classification"]["reasons"], "lang": s["lang"], "units": s["units"],
                          "extraction": s["extraction"]["status"], "warnings": s["extraction"]["warnings"]}
                         for s in sources]
    report["limitations"] = manifest["limitations"]
    return report


def _link(course: Path, e: dict) -> str:
    """Where the study page links a citation: the converted PDF (its pages are the cited pages), a copy, or
    the original file."""
    if e.get("converted") and (course / e["converted"]).exists():
        target = course / e["converted"]
    else:
        target = course / e["copy"] if e.get("copy") else Path(e["path"])
    try:
        return os.path.relpath(target, course).replace("\\", "/")
    except ValueError:  # another drive on Windows
        return target.as_uri()


def _guess_lang(sources: list[dict]) -> str:
    langs = [s["lang"] for s in sources if s["lang"] in LANGS]
    return max(set(langs), key=langs.count) if langs else "en"


def _limitations(sources: list[dict], report: dict) -> list[str]:
    out = []
    types = {s["type"] for s in sources}
    if len(sources) == 1:
        out.append("Only one source was provided: no cross-source comparison is possible, and coverage is limited to it.")
    if sources and "TEXTBOOK" not in types and "ACADEMIC_REFERENCE" not in types:
        out.append("No textbook or reference: explanations beyond the lecture material are marked as AI explanations.")
    if sources and not types & {"LECTURE", "PROFESSOR_NOTES"}:
        out.append("No lecture or professor notes: the scope of what was actually taught is unknown.")
    if "PAST_EXAM" not in types:
        out.append("No past exam: questions cannot follow the professor's exam style; all are practice questions.")
    for s in sources:
        st = s["extraction"]["status"]
        if st != "ok":
            out.append(f"{s['filename']}: extraction {st}. " + " ".join(s["extraction"]["warnings"]))
        if s["type_source"] == "heuristic" and s["classification"]["confidence"] < 0.5:
            out.append(f"{s['filename']}: classified as {s['type']} with low confidence; please confirm.")
    for f in report.get("failed", []):
        out.append(f"{Path(f['file']).name}: not processed ({f['reason']}).")
    for r in report.get("rejected", []):
        out.append(f"{Path(r['file']).name}: skipped ({r['reason']}).")
    return out
