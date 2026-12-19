"""Studyvisual command line. Run `python sv.py <command> -h` for details.

    sv.py ingest     <course> <files/dirs...> [--title T] [--lang ar|en|tr] [--as NAME=TYPE] [--priority TYPE=N] [--ocr auto|off] [--copy-sources]
    sv.py reclassify <course> --as NAME=TYPE [...]
    sv.py analyze    <course>
    sv.py search     <course> "query" [--k 8] [--type TEXTBOOK]
    sv.py show       <course> <source_id> <page>
    sv.py validate   <course> [--lang L]
    sv.py build      <course> [--lang L] [--export html,md,csv,anki,mindmap,pdf]
    sv.py video      <course> [--lang L] [--tts none|system|edge] [--voice V] [--only 1,2] [--overwrite] [--no-burn]
                     [--from all|summaries,explanations,formulas,flashcards,questions,mindmap] [--limit N]
                     [--engine auto|manim|slides] [--python PATH] [--quality l|m|h]
    sv.py export     <course> --format anki|csv|html|md|pdf|mindmap [--lang L]
    sv.py analytics  <course> --progress progress.json [--lang L]
    sv.py modes      --mode full,exam
    sv.py status     <course>
    sv.py schemas    [--write]
    sv.py doctor

All commands print JSON on stdout. Exit code 1 means the command failed or validation found errors.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from svlib import SOURCE_TYPES, __version__  # noqa: E402
from svlib.textutil import dump_json, utf8_stdio  # noqa: E402


def out(obj, code: int = 0) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    sys.exit(code)


def cmd_ingest(a):
    from svlib.ingest import ingest
    rep = ingest(Path(a.course), a.inputs, course_id=a.course_id, title=a.title, types=a.as_, priorities=a.priority,
                 ocr=a.ocr, copy_sources=a.copy_sources, lang=a.lang)
    if not rep["sources"]:
        rep["error"] = "no source could be read; give PDF, DOCX, PPTX, TXT/MD or image files"
        out(rep, 1)
    out(rep)


def cmd_reclassify(a):
    from svlib.ingest import ingest
    out(ingest(Path(a.course), [], types=a.as_, priorities=a.priority))


def cmd_analyze(a):
    from svlib.analysis import analyze
    from svlib.evidence import Course
    c = Course(Path(a.course))
    res = analyze(c)
    dump_json(c.root / "analysis" / "source-comparison.json", res)
    out({"written": str(c.root / "analysis" / "source-comparison.json"), **res["stats"],
         "candidate_conflicts": len(res["candidate_conflicts"]), "duplicates": len(res["duplicates"]),
         "formula_candidates": len(res["formulas"]), "damaged_formulas": sum(f["damaged"] for f in res["formulas"]),
         "code_snippets": len(res["code_snippets"]), "gaps": len(res["gaps"])})


def cmd_search(a):
    from svlib.evidence import Course, search
    hits = search(Course(Path(a.course)), a.query, k=a.k, types=[t.upper() for t in a.type] if a.type else None)
    out([{k: h[k] for k in ("source_id", "filename", "type", "page", "label", "heading", "score", "ocr")} | {"text": h["text"]}
         for h in hits])


def cmd_show(a):
    from svlib.evidence import Course
    c = Course(Path(a.course))
    u = c.unit(a.source_id, a.page)
    if not u:
        out({"error": f"no unit {a.page} in {a.source_id}"}, 1)
    out({"source_id": a.source_id, "filename": c.sources[a.source_id]["filename"], "type": c.sources[a.source_id]["type"], **u})


def cmd_validate(a):
    from svlib.validate import validate_course
    rep = validate_course(Path(a.course), a.lang)
    brief = {k: {"status": v["status"], "excluded": v["excluded"],
                 "errors": [i for i in v["issues"] if i["severity"] == "error"][:40],
                 "warnings": len([i for i in v["issues"] if i["severity"] == "warn"])}
             for k, v in rep["artifacts"].items()}
    out({"ok": rep["ok"], "lang": rep["lang"], "citations": rep["citations"], "artifacts": brief,
         "report": "qa/validation-report.json"}, 0 if rep["ok"] else 1)


def cmd_build(a):
    from svlib.reader import build
    export = a.export.split(",") if a.export else None
    out(build(Path(a.course), a.lang, export))


def cmd_video(a):
    from svlib.evidence import Course
    from svlib.video import make_videos, resolve_engine
    lang = a.lang or Course(Path(a.course)).manifest.get("lang", "en")
    engine, note = resolve_engine(a.engine, a.python)

    def done(res):
        if note:
            res.setdefault("notes", []).append(note)
        out(res, 0 if res.get("ok") else 1)

    if a.from_:
        from svlib.videogen import KINDS, make_artifact_videos
        kinds = list(KINDS) if a.from_ == "all" else [k.strip() for k in a.from_.split(",") if k.strip()]
        bad = [k for k in kinds if k not in KINDS]
        if bad:
            out({"ok": False, "error": f"unknown --from {', '.join(bad)}; use all or {', '.join(KINDS)}"}, 1)
            return
        if engine == "manim" and not _manim_ready(a):
            return
        done(make_artifact_videos(Path(a.course), lang, kinds, tts=a.tts, voice=a.voice, overwrite=a.overwrite,
                                  burn_captions=not a.no_burn, limit=a.limit, engine=engine, python=a.python,
                                  quality=a.quality))
        return
    only = [int(x) for x in a.only.split(",") if x.strip()] if a.only else None
    root = Path(a.course)
    has_plans = any(p.stem.isdigit() for p in (root / lang / "plans").glob("*.json"))
    if engine == "manim":
        from svlib.manimrun import render_scenes, scene_files
        if not has_plans and not scene_files(root, lang, only):
            out({"ok": False, "error": f"no storyboards in {root / lang / 'plans'} and no scenes in "
                                       f"{root / lang / 'scenes'}: run sv-visual-explainer (plans) or "
                                       f"sv-manim-generator (scenes) first, or use --from all"}, 1)
            return
        if not _manim_ready(a):
            return
        if not has_plans:
            done(render_scenes(root, lang, tts=a.tts, voice=a.voice, only=only, overwrite=a.overwrite,
                               python=a.python, quality=a.quality))
            return
    done(make_videos(root, lang, tts=a.tts, voice=a.voice, only=only, overwrite=a.overwrite,
                     burn_captions=not a.no_burn, engine=engine, python=a.python, quality=a.quality))


def _manim_ready(a) -> bool:
    from svlib.manimrun import manim_python
    exe, problem = manim_python(a.python)
    if problem:
        out({"ok": False, "error": problem}, 1)
        return False
    return True


def cmd_export(a):
    from svlib.reader import build
    fmt = {"anki": ["anki"], "csv": ["csv"], "html": ["html", "mindmap"], "md": ["md"], "pdf": ["pdf"],
           "mindmap": ["mindmap"], "all": ["html", "md", "csv", "anki", "mindmap", "pdf"]}[a.format]
    out(build(Path(a.course), a.lang, fmt))


def cmd_analytics(a):
    from svlib.analytics import report
    r = report(Path(a.course), Path(a.progress), a.lang)
    out({"written": ["analytics/learning-report.json", "analytics/weakness-report.md"], "totals": r["totals"],
         "weak_topics": r["weak_topics"], "recommendations": r["recommendations"]})


def cmd_modes(a):
    from svlib.modes import steps_for
    out(steps_for(a.mode.split(",")))


def cmd_status(a):
    from svlib.textutil import load_json
    root = Path(a.course)
    man = load_json(root / "manifest.json")
    val = load_json(root / "qa" / "validation-report.json", default={})
    out({"course": man.get("course_id"), "title": man.get("title"), "lang": man.get("lang"),
         "sources": man.get("sources"), "limitations": man.get("limitations"),
         "validation": {k: v["status"] for k, v in val.get("artifacts", {}).items()}, "built": man.get("artifacts", {})})


def cmd_schemas(a):
    from svlib.schemas import SCHEMAS
    dest = Path(__file__).resolve().parent.parent / "schemas"
    if a.write:
        dest.mkdir(exist_ok=True)
        for name, s in SCHEMAS.items():
            (dest / f"{name}.schema.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out({"schemas": sorted(SCHEMAS), "dir": str(dest), "written": bool(a.write)})


def cmd_doctor(a):
    import importlib
    import importlib.util
    import shutil
    checks = []
    def chk(name, ok, fix, required=True):
        checks.append({"check": name, "ok": bool(ok), "required": required, "fix": None if ok else fix})
    v = sys.version_info
    chk(f"Python {v.major}.{v.minor} (study pipeline needs 3.10+)", v >= (3, 10), "install Python 3.10 or newer")
    for mod, pip, req, why in [("pymupdf", "pymupdf", True, "PDF input"),
                               ("docx", "python-docx", False, "DOCX tables and styles (a built-in fallback reads plain DOCX)"),
                               ("genanki", "genanki", False, "Anki .apkg export (a text import file is always written)"),
                               ("jsonschema", "jsonschema", False, "cross-check of schemas (built-in validator is used)")]:
        try:
            importlib.import_module(mod)
            ok = True
        except Exception:
            ok = False
        chk(f"python module {mod}: {why}", ok, f"pip install {pip}", req)
    from svlib.extract import ocr_available
    ok, why = ocr_available()
    chk("Tesseract OCR: scanned PDFs and images", ok, why + " Windows: winget install UB-Mannheim.TesseractOCR", False)
    from svlib.formats import find_soffice, transcriber_available
    chk("LibreOffice: .doc .rtf .ppt .xls, Keynote, Pages, Numbers, Visio... (and ODT/ODP with pages)",
        find_soffice(), "install LibreOffice (libreoffice.org; Windows: winget install TheDocumentFoundation.LibreOffice)",
        False)
    chk("local transcriber (faster-whisper or openai-whisper): audio/video without subtitles", transcriber_available(),
        "pip install faster-whisper (downloads a speech model on first use), or provide .srt/.vtt subtitles", False)
    chk("arxivisual skill next to studyvisual (only for --paper; videos use the bundled engine)",
        (Path(__file__).resolve().parents[2] / "arxivisual" / "scripts" / "doctor.py").exists(),
        "copy .claude/skills/arxivisual next to studyvisual", False)
    chk("ffmpeg: built-in video maker (sv.py video) and subtitle tracks inside videos", shutil.which("ffmpeg"),
        "winget install Gyan.FFmpeg (macOS: brew install ffmpeg; Linux: apt install ffmpeg)", False)
    from svlib.video import edge_available, system_voice
    voices = {lg: system_voice(lg) for lg in ("en", "ar", "tr", "kmr")}
    chk("offline narration voices (sv.py video --tts system): " + ", ".join(f"{k}={v or 'none'}" for k, v in voices.items()),
        any(voices.values()), "Windows: Settings > Time & language > Speech > add voices; or install espeak-ng. "
        "Without a voice, videos are captioned only", False)
    chk("python module edge_tts (sv.py video --tts edge, online, asks first)", edge_available(), "pip install edge-tts", False)
    chk("python module manim (sv.py video --engine manim; Python 3.10-3.13, or set SV_MANIM_PYTHON)",
        importlib.util.find_spec("manim") is not None,
        "pip install -r requirements.txt in a Python 3.10-3.13 environment", False)
    chk("node (only for the FSRS JavaScript parity test)", shutil.which("node"), "install Node.js", False)
    ready = all(c["ok"] for c in checks if c["required"])
    out({"ready": ready, "version": __version__, "checks": checks,
         "note": "For Manim videos (sv.py video --engine manim) also run: python <studyvisual>/scripts/manim/doctor.py --lang <lang>"},
        0 if ready else 1)


def main() -> None:
    utf8_stdio()
    ap = argparse.ArgumentParser(prog="sv.py", description=f"Studyvisual {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ingest", help="extract, classify and index sources")
    p.add_argument("course")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--title")
    p.add_argument("--course-id")
    p.add_argument("--lang", choices=["en", "ar", "tr", "ckb", "kmr"])
    p.add_argument("--as", dest="as_", action="append", metavar="NAME=TYPE", help=f"force a type: {', '.join(SOURCE_TYPES)}")
    p.add_argument("--priority", action="append", metavar="TYPE=N", help="override source priority (lower = more authority)")
    p.add_argument("--ocr", choices=["auto", "off"], default="auto")
    p.add_argument("--copy-sources", action="store_true", help="copy originals into the course folder")
    p.set_defaults(fn=cmd_ingest)

    p = sub.add_parser("reclassify", help="change source types or priorities")
    p.add_argument("course")
    p.add_argument("--as", dest="as_", action="append", metavar="NAME=TYPE")
    p.add_argument("--priority", action="append", metavar="TYPE=N")
    p.set_defaults(fn=cmd_reclassify)

    p = sub.add_parser("analyze", help="cross-source candidates")
    p.add_argument("course")
    p.set_defaults(fn=cmd_analyze)

    p = sub.add_parser("search", help="find passages with page numbers")
    p.add_argument("course")
    p.add_argument("query")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--type", action="append")
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("show", help="print one page/slide/block")
    p.add_argument("course")
    p.add_argument("source_id")
    p.add_argument("page", type=int)
    p.set_defaults(fn=cmd_show)

    p = sub.add_parser("validate", help="check agent artifacts")
    p.add_argument("course")
    p.add_argument("--lang", choices=["en", "ar", "tr", "ckb", "kmr"])
    p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("build", help="validate, then write study.html and exports")
    p.add_argument("course")
    p.add_argument("--lang", choices=["en", "ar", "tr", "ckb", "kmr"])
    p.add_argument("--export", help="comma list of html,md,csv,anki,mindmap,pdf")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("video", help="make MP4 explainer videos from storyboard plans (<lang>/plans/<n>.json) "
                                      "or, with --from, straight from the study material")
    p.add_argument("course")
    p.add_argument("--lang", choices=["en", "ar", "tr", "ckb", "kmr"])
    p.add_argument("--tts", default="none", choices=["none", "system", "edge"],
                   help="narration: none = captions only (offline, default); system = this computer's offline voices; "
                        "edge = Microsoft Edge online voices (sends the narration text to Microsoft)")
    p.add_argument("--voice", help="voice to use: an Edge voice name (en-US-AvaNeural) or sapi:NAME / say:NAME / espeak:CODE")
    p.add_argument("--only", help="comma list of plan numbers")
    p.add_argument("--from", dest="from_", metavar="KINDS",
                   help="make videos from the study material instead of storyboards: all, or a comma list of "
                        "summaries,explanations,formulas,flashcards,questions,mindmap")
    p.add_argument("--limit", type=int, help="with --from: at most this many videos per kind")
    p.add_argument("--engine", default="auto", choices=["auto", "manim", "slides"],
                   help="auto (default) = manim when it is installed, else slides; manim = animated diagram videos "
                        "(dark background, boxes and arrows that build up with the narration; a hand-written "
                        "<lang>/scenes/scene_<n>.py is used when present; Python 3.10-3.13 with manim and "
                        "manim-voiceover); slides = built-in, needs only ffmpeg + PyMuPDF")
    p.add_argument("--python", help="the Python that has manim (default: SV_MANIM_PYTHON or this one)")
    p.add_argument("--quality", default="m", choices=["l", "m", "h"], help="Manim render quality: l 480p, m 720p (default), h 1080p")
    p.add_argument("--overwrite", action="store_true", help="replace existing videos (including Manim renders)")
    p.add_argument("--no-burn", action="store_true", help="do not draw captions on the video (a .vtt file is still written)")
    p.set_defaults(fn=cmd_video)

    p = sub.add_parser("export", help="one export format")
    p.add_argument("course")
    p.add_argument("--format", required=True, choices=["anki", "csv", "html", "md", "pdf", "mindmap", "all"])
    p.add_argument("--lang", choices=["en", "ar", "tr", "ckb", "kmr"])
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("analytics", help="learning report from an exported progress file")
    p.add_argument("course")
    p.add_argument("--progress", required=True)
    p.add_argument("--lang", choices=["en", "ar", "tr", "ckb", "kmr"])
    p.set_defaults(fn=cmd_analytics)

    p = sub.add_parser("modes", help="steps for study modes")
    p.add_argument("--mode", default="full")
    p.set_defaults(fn=cmd_modes)

    p = sub.add_parser("status")
    p.add_argument("course")
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("schemas")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_schemas)

    p = sub.add_parser("doctor")
    p.set_defaults(fn=cmd_doctor)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
