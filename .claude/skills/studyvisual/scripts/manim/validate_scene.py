"""Static gate for a generated Manim scene, plus an optional import test.

Usage:
    python validate_scene.py scene_1.py [--lang ar] [--import-test]

Prints JSON: {"ok": bool, "scene_class": str|null, "issues": [{"severity","line","code","message"}]}
Exit code 0 when ok (no "error" issues), 1 otherwise.

Severities: "error" must be fixed before rendering; "warn" should be fixed.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ARABIC = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
TURKISH_SPECIAL = re.compile(r"[ğĞşŞıİçÇöÖüÜ]")
KURMANJI_SPECIAL = re.compile(r"[êÊîÎûÛçÇşŞ]")
ARABIC_SCRIPT_LANGS = {"ar": "Arabic", "ckb": "Kurdish (Sorani, Arabic script)"}
LATIN_LANGS = {"tr": "Turkish", "kmr": "Kurdish (Kurmanji, Latin script)"}
NARRATION_BAD_START = re.compile(
    r"^\s*(display|show|fade|animate|create|draw|move|write|now,? we|here we|let's (draw|show)|"
    r"اعرض|أظهر|ارسم|حرّك|göster|çiz|canlandır|ekranda)", re.I)

X_LIMIT, Y_LIMIT = 6.0, 3.5          # safe area
HARD_X, HARD_Y = 7.1, 4.0            # off-frame
DIRS = {"UP": (0, 1), "DOWN": (0, -1), "LEFT": (-1, 0), "RIGHT": (1, 0), "ORIGIN": (0, 0),
        "UL": (-1, 1), "UR": (1, 1), "DL": (-1, -1), "DR": (1, -1)}
FORBIDDEN_CALLS = {"SVGMobject": "No SVG files exist; build shapes from primitives.",
                   "ImageMobject": "No image files exist; build shapes from primitives."}


class Checker(ast.NodeVisitor):
    def __init__(self, lang: str):
        self.lang = lang
        self.issues: list[dict] = []
        self.scene_class: str | None = None
        self.scene_base: str | None = None
        self.has_construct = False
        self.calls_setup_voice = False
        self.voiceover_blocks = 0

    def add(self, sev: str, node, code: str, msg: str) -> None:
        self.issues.append({"severity": sev, "line": getattr(node, "lineno", 0), "code": code, "message": msg})

    # ---- structure
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = [getattr(b, "id", getattr(b, "attr", "")) for b in node.bases]
        if any(b.endswith("Scene") for b in bases) and self.scene_class is None:
            self.scene_class = node.name
            self.scene_base = bases[0]
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "construct":
                    self.has_construct = True
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "voiceover":
                self.voiceover_blocks += 1
                text = _kw_or_arg(call, "text", 0)
                if isinstance(text, ast.Constant) and isinstance(text.value, str):
                    self._check_narration(node, text.value)
        self.generic_visit(node)

    def _check_narration(self, node, text: str) -> None:
        words = len(text.split())
        if words < 5 or words > 40:
            self.add("warn", node, "narration-length", f"Narration block has {words} words; aim for 10-30.")
        if NARRATION_BAD_START.search(text):
            self.add("warn", node, "narration-stage-direction",
                     "Narration reads like a stage direction. Explain the idea, not the animation.")
        narr = os.environ.get("AXV_NARRATION", self.lang)
        if narr in ARABIC_SCRIPT_LANGS and not ARABIC.search(text):
            self.add("error", node, "narration-language", f"Narration must be in {ARABIC_SCRIPT_LANGS[narr]}.")
        if narr in LATIN_LANGS and ARABIC.search(text):
            self.add("error", node, "narration-language", f"Narration must be in {LATIN_LANGS[narr]}.")

    # ---- calls
    def visit_Call(self, node: ast.Call) -> None:
        name = _call_name(node)

        if name in FORBIDDEN_CALLS:
            self.add("error", node, "forbidden-mobject", f"{name}: {FORBIDDEN_CALLS[name]}")

        if name == "setup_voice":
            self.calls_setup_voice = True

        if name in ("Tex", "MathTex", "math_mob"):
            for s in _string_args(node):
                if ARABIC.search(s):
                    self.add("error", node, "arabic-in-tex",
                             "Arabic text inside Tex/MathTex cannot be shaped by LaTeX. Use ltext(...) and row(...).")
                elif name == "Tex" and (TURKISH_SPECIAL.search(s) or KURMANJI_SPECIAL.search(s)):
                    self.add("warn", node, "turkish-in-tex", "Use ltext(...) for Turkish or Kurmanji words, Tex for math only.")
            parts = [s for s in _string_args(node)]
            joined = "".join(parts)
            if len(parts) > 1 and any(p.count("{") != p.count("}") for p in parts) and joined.count("{") == joined.count("}"):
                self.add("error", node, "mathtex-split-braces",
                         "A LaTeX group is split across MathTex arguments; each argument must compile on its own.")

        if name == "Text":
            has_lang_chars = any(ARABIC.search(s) or TURKISH_SPECIAL.search(s) or KURMANJI_SPECIAL.search(s)
                                 for s in _string_args(node))
            if has_lang_chars or self.lang != "en":
                self.add("warn", node, "raw-text",
                         "Use ltext(...)/title_text(...) instead of Text(...) so the right font, size and wrapping apply.")

        if name in ("next_to", "arrange", "arrange_in_grid"):
            buff = _kw(node, "buff")
            if buff is None:
                if name in ("next_to", "arrange"):
                    self.add("warn", node, "missing-buff", f"{name}(...) without buff=; use buff>=0.3.")
            else:
                v = _num(buff)
                if v is not None and v < 0.25:
                    self.add("warn", node, "small-buff", f"{name} buff={v}; use >= 0.3.")

        if name == "VGroup" and _kw(node, "buff") is not None:
            self.add("error", node, "vgroup-buff", "VGroup() takes no buff; call .arrange(..., buff=...) instead.")

        if name in ("move_to", "shift"):
            for arg in node.args:
                pt = _eval_point(arg)
                if pt is None:
                    continue
                x, y = pt
                if abs(x) > HARD_X or abs(y) > HARD_Y:
                    self.add("error", node, "off-screen", f"{name} to ({x:.1f}, {y:.1f}) is off the frame.")
                elif name == "move_to" and (abs(x) > X_LIMIT or abs(y) > Y_LIMIT):
                    self.add("warn", node, "outside-safe-area", f"move_to ({x:.1f}, {y:.1f}) is outside x∈[-6,6], y∈[-3.5,3.5].")

        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr == "frame" and isinstance(node.value, ast.Attribute) and node.value.attr == "camera":
            if self.scene_base not in ("MovingCameraScene",):
                self.add("error", node, "camera-frame", "self.camera.frame only exists in MovingCameraScene.")
        self.generic_visit(node)


# ------------------------------------------------------------------ helpers

def _call_name(node: ast.Call) -> str:
    f = node.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def _kw(node: ast.Call, key: str):
    for kw in node.keywords:
        if kw.arg == key:
            return kw.value
    return None


def _kw_or_arg(node: ast.Call, key: str, idx: int):
    v = _kw(node, key)
    if v is None and len(node.args) > idx:
        v = node.args[idx]
    return v


def _string_args(node: ast.Call) -> list[str]:
    out = []
    for a in node.args:
        if isinstance(a, ast.Constant) and isinstance(a.value, str):
            out.append(a.value)
        elif isinstance(a, ast.JoinedStr):
            out.extend(v.value for v in a.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
    return out


def _num(node) -> float | None:
    try:
        v = ast.literal_eval(node)
        return float(v) if isinstance(v, (int, float)) else None
    except Exception:
        return None


def _eval_point(node) -> tuple[float, float] | None:
    """Evaluate simple point expressions: RIGHT*3, UP*2 + LEFT, [x, y, 0], np.array([x, y, 0])."""
    if isinstance(node, ast.Name) and node.id in DIRS:
        return DIRS[node.id]
    if isinstance(node, (ast.List, ast.Tuple)) and len(node.elts) >= 2:
        x, y = _num(node.elts[0]), _num(node.elts[1])
        return (x, y) if x is not None and y is not None else None
    if isinstance(node, ast.Call) and _call_name(node) == "array" and node.args:
        return _eval_point(node.args[0])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        p = _eval_point(node.operand)
        return (-p[0], -p[1]) if p else None
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Mult):
            for vec, sc in ((node.left, node.right), (node.right, node.left)):
                p, k = _eval_point(vec), _num(sc)
                if p is not None and k is not None:
                    return (p[0] * k, p[1] * k)
            return None
        if isinstance(node.op, (ast.Add, ast.Sub)):
            a, b = _eval_point(node.left), _eval_point(node.right)
            if a is None or b is None:
                return None
            s = 1 if isinstance(node.op, ast.Add) else -1
            return (a[0] + s * b[0], a[1] + s * b[1])
    return None


def import_test(path: Path, scene: str, lang: str) -> dict | None:
    """Run construct() via manim --dry_run in a subprocess. Returns an issue or None."""
    here = Path(__file__).resolve().parent
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(here), str(here.parent), env.get("PYTHONPATH", "")])
    sys.path.insert(0, str(here))
    from render import tool_dirs
    env["PATH"] = os.pathsep.join(tool_dirs() + [env.get("PATH", "")])
    env.setdefault("AXV_LANG", lang)
    env.setdefault("AXV_CACHE_DIR", str(path.parent.parent / "voice_cache"))
    env["PYTHONIOENCODING"] = "utf-8"
    import tempfile
    media = tempfile.mkdtemp(prefix="axv-dryrun-")
    cmd = [sys.executable, "-m", "manim", "render", "--dry_run", "-ql", f"--media_dir={media}", str(path), scene]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=int(os.environ.get("AXV_DRYRUN_TIMEOUT", "240")), env=env,
                           cwd=str(path.parent), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"severity": "error", "line": 0, "code": "dry-run-timeout", "message": "construct() did not finish in time."}
    if r.returncode != 0:
        tail = "\n".join((r.stderr or r.stdout).strip().splitlines()[-25:])
        return {"severity": "error", "line": 0, "code": "dry-run-failed", "message": tail}
    return None


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("scene_file")
    ap.add_argument("--lang", default=os.environ.get("AXV_LANG", "en"), choices=["en", "ar", "tr", "ckb", "kmr"])
    ap.add_argument("--import-test", action="store_true", help="also run construct() with manim --dry_run")
    args = ap.parse_args()

    path = Path(args.scene_file).resolve()
    src = path.read_text(encoding="utf-8")
    issues: list[dict] = []
    scene_class = None
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        issues.append({"severity": "error", "line": e.lineno or 0, "code": "syntax", "message": str(e)})
        tree = None

    if tree is not None:
        c = Checker(args.lang)
        c.visit(tree)
        issues += c.issues
        scene_class = c.scene_class
        if "from manim import" not in src:
            issues.append({"severity": "error", "line": 1, "code": "import", "message": "Missing `from manim import *`."})
        if "from axv_runtime import" not in src:
            issues.append({"severity": "error", "line": 1, "code": "import",
                           "message": "Missing `from axv_runtime import *` (ltext, row, setup_voice)."})
        if not scene_class:
            issues.append({"severity": "error", "line": 0, "code": "no-scene", "message": "No Scene subclass found."})
        elif not c.has_construct:
            issues.append({"severity": "error", "line": 0, "code": "no-construct", "message": "Scene has no construct(self)."})
        if c.scene_base == "VoiceoverScene":
            if not c.calls_setup_voice:
                issues.append({"severity": "error", "line": 0, "code": "no-voice",
                               "message": "Call setup_voice(self) at the start of construct()."})
            if c.voiceover_blocks < 3:
                issues.append({"severity": "warn", "line": 0, "code": "few-beats",
                               "message": f"Only {c.voiceover_blocks} voiceover blocks; plan has 4-6 beats."})

    if args.import_test and scene_class and not any(i["severity"] == "error" for i in issues):
        r = import_test(path, scene_class, args.lang)
        if r:
            issues.append(r)

    ok = not any(i["severity"] == "error" for i in issues)
    print(json.dumps({"ok": ok, "scene_class": scene_class, "issues": issues}, ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
