"""Studyvisual video style for Manim: dark diagram explainers.

The look: a black background, Noto Sans, a bold heading written in at the top, ideas drawn as rounded outlined
boxes in a small palette (teal, green, orange, yellow, red), boxes and arrows that build up one by one while the
narration speaks, no paragraphs of text on screen.

`PlanScene` renders a storyboard plan (`<lang>/plans/...json`) in this style, so every plan made by
`sv.py video --from ...` or by sv-visual-explainer can be animated without writing scene code. A beat can carry
`layout` and `data` (videogen sets them); without them the beat's on_screen items are drawn as boxes.

Layouts and their `data`:
  title    {"title", "subtitle"?}
  points   {"heading"?, "items": [str]}                    boxes appear one by one
  steps    {"heading"?, "items": [str]}                    numbered boxes joined by arrows
  card     {"front", "back"}                               flashcard: front, arrow, back
  quiz     {"heading"?, "stem", "options": [[id, text]]}   question with option boxes
  answer   {"heading"?, "stem", "options", "correct": [ids], "answer", "explanation"?}
  versus   {"wrong_label", "wrong", "right_label", "right"}   misconception vs fact
  formula  {"name", "latex", "vars": [[symbol, meaning]], "use"?}
  code     {"heading"?, "code", "note"?}
  tree     {"root", "detail"?, "children": [str]}
  table    {"heading", "columns": [str], "rows": [[label, cell...]]}
  sources  {"heading", "items": [str]}
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from manim import (DOWN, LEFT, ORIGIN, RIGHT, UP, Arrow, Create, FadeIn, FadeOut, GrowArrow, Indicate,
                   LaggedStart, Line, ManimColor, MathTex, RoundedRectangle, Text, VGroup, Write, config)
from manim_voiceover import VoiceoverScene

from axv_runtime import IS_RTL, LANG, font_for, ltext, setup_voice, tts_engine

BG = "#000000"
WHITE = "#FFFFFF"
MUTED = "#A9AFB8"
DIM = "#5F6670"
TEAL = "#4FB3CC"
GREEN = "#7BC062"
ORANGE = "#E8792B"
YELLOW = "#E8C547"
RED = "#E0574B"
PURPLE = "#A08BE0"
GRAY = "#8A8F98"
PALETTE = [TEAL, GREEN, ORANGE, YELLOW, PURPLE, RED]

FRAME_W = 14.2
SAFE_W = 12.6
TOP_Y = 3.35          # heading baseline area
BODY_TOP = 2.35
BODY_BOTTOM = -3.15

config.background_color = BG


def _latex_ok() -> bool:
    return bool(shutil.which("latex") or shutil.which("pdflatex"))


def _plain_math(s: str) -> str:
    try:
        from svlib.video import latex_to_text
        return latex_to_text(s)
    except Exception:
        return s


# ----------------------------------------------------------------------------- building blocks

def heading(s: str, size: float = 40):
    t = ltext(s, size=size, weight="BOLD", width=48)
    t.scale_to_fit_width(min(t.width, SAFE_W))
    return t.move_to(UP * TOP_Y)


def label(s: str, size: float = 30, color=WHITE, width: int = 40):
    return ltext(s, size=size, color=color, width=width)


def box(content, color=TEAL, pad_x: float = 0.38, pad_y: float = 0.24, fill: float = 0.16,
        min_w: float = 0.0, stroke: float = 3.0):
    """A rounded outlined box around a mobject (or a string)."""
    if isinstance(content, str):
        content = label(content)
    w = max(content.width + 2 * pad_x, min_w)
    r = RoundedRectangle(corner_radius=0.14, width=w, height=content.height + 2 * pad_y,
                         stroke_color=ManimColor(color), stroke_width=stroke,
                         fill_color=ManimColor(color), fill_opacity=fill)
    r.move_to(content)
    g = VGroup(r, content)
    g.frame = r
    g.body = content
    g.tone = color
    return g


def badge(s: str, color=GREEN):
    t = ltext(s, size=24, color=BG, weight="BOLD")
    r = RoundedRectangle(corner_radius=0.1, width=t.width + 0.3, height=t.height + 0.18,
                         stroke_width=0, fill_color=ManimColor(color), fill_opacity=1)
    r.move_to(t)
    return VGroup(r, t)


def arrow_between(a, b, color=MUTED):
    if abs(a.get_center()[1] - b.get_center()[1]) < 0.3:     # side by side
        start, end = ((a.get_left(), b.get_right()) if a.get_center()[0] > b.get_center()[0]
                      else (a.get_right(), b.get_left()))
    else:
        start, end = a.get_bottom(), b.get_top()
    return Arrow(start, end, buff=0.12, stroke_width=3, color=ManimColor(color), max_tip_length_to_length_ratio=0.25)


def fit(m, w: float = SAFE_W, top: float | None = None, bottom: float | None = None):
    """Scale m down to fit the body area and center it there."""
    top = BODY_TOP if top is None else top
    bottom = BODY_BOTTOM if bottom is None else bottom
    h = top - bottom
    if m.width > w:
        m.scale_to_fit_width(w)
    if m.height > h:
        m.scale_to_fit_height(h)
    m.move_to(UP * ((top + bottom) / 2))
    return m


def stack(mobs, buff: float = 0.28):
    g = VGroup(*mobs).arrange(DOWN, buff=buff, aligned_edge=RIGHT if IS_RTL else LEFT)
    return g


def reading_row(mobs, buff: float = 0.5):
    return VGroup(*mobs).arrange(LEFT if IS_RTL else RIGHT, buff=buff)


def math_mob(latex: str, size: float = 54, color=YELLOW):
    if _latex_ok():
        try:
            return MathTex(latex, font_size=size, color=ManimColor(color))
        except Exception:
            pass
    from axv_runtime import _installed_fonts
    fonts = _installed_fonts()
    face = next((f for f in ("Cambria Math", "STIX Two Math", "DejaVu Sans", "Segoe UI Symbol") if f in fonts),
                font_for("en"))
    return Text(_plain_math(latex), font=face, font_size=size * 0.85, color=ManimColor(color))


def _wrap_code(lines: list[str], width: int = 64) -> list[str]:
    out = []
    for ln in lines:
        ln = ln.replace("\t", "    ").rstrip()
        ind = len(ln) - len(ln.lstrip(" "))
        while len(ln) > width:
            cut = ln.rfind(" ", ind + 10, width)
            cut = cut if cut > 0 else width
            out.append(ln[:cut])
            ln = " " * (ind + 4) + ln[cut:].lstrip()
        out.append(ln)
    return out


def code_mob(code: str):
    """Monospace code in a dark box. Manim drops leading spaces, so indentation is put back as an x offset."""
    lines = _wrap_code(code.splitlines())[:14] or [" "]
    from axv_runtime import _installed_fonts
    fonts = _installed_fonts()
    mono = next((f for f in ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Menlo", "Courier New") if f in fonts),
                "monospace")
    probe = Text("M" * 10, font=mono, font_size=24)
    cw = probe.width / 10
    ts = []
    for ln in lines:
        t = Text(ln.strip() or ".", font=mono, font_size=24, color=ManimColor("#CDEBC0"))
        if not ln.strip():
            t.set_opacity(0)
        t.indent = len(ln) - len(ln.lstrip(" "))
        ts.append(t)
    g = VGroup(*ts).arrange(DOWN, buff=0.12, aligned_edge=LEFT)
    for t in ts:
        t.shift(RIGHT * t.indent * cw)
    return box(g, color=GRAY, pad_x=0.5, pad_y=0.35, fill=0.08, stroke=2)


# ----------------------------------------------------------------------------- the scene

class PlanScene(VoiceoverScene):
    """Animate a storyboard plan. Subclasses set PLAN to the plan JSON path (or env SV_PLAN)."""

    PLAN: str = ""

    def construct(self):
        global BODY_BOTTOM
        self.camera.background_color = BG
        setup_voice(self)
        # A silent video shows the narration as a caption line (SV_BURN=1, the sv.py default) so nothing is lost.
        self.burn = tts_engine() == "none" and os.environ.get("SV_BURN", "1") == "1"
        if self.burn:
            BODY_BOTTOM = -2.55
        plan = json.loads(Path(self.PLAN or os.environ["SV_PLAN"]).read_text(encoding="utf-8"))
        self.title = plan.get("title", "")
        self.shown = VGroup()
        self.head_text = None
        beats = plan.get("beats") or []
        for k, b in enumerate(beats):
            layout, data = infer(b, k, plan)
            self.play_beat(b.get("narration", ""), layout, data)
        srcs = plan.get("_source_labels") or []
        if srcs:
            self.play_beat("", "sources", {"heading": plan.get("_sources_heading", "Sources"), "items": srcs})
        self.clear_body(keep_heading=False)
        self.wait(0.4)

    # -- transitions
    def clear_body(self, keep_heading: bool = True):
        out = [m for m in self.shown if not (keep_heading and m is self.head_text)]
        if out:
            self.play(*[FadeOut(m) for m in out], run_time=0.45)
        self.shown = VGroup(*[m for m in self.shown if m not in out])
        if not keep_heading:
            self.head_text = None

    def set_heading(self, s: str | None):
        if not s:
            if self.head_text is not None:
                self.play(FadeOut(self.head_text), run_time=0.35)
                self.shown.remove(self.head_text)
                self.head_text = None
            return []
        if self.head_text is not None and getattr(self.head_text, "src", None) == s:
            return []
        new = heading(s)
        new.src = s
        anims = [Write(new, run_time=min(1.6, 0.4 + 0.03 * len(s)))]
        if self.head_text is not None:
            self.play(FadeOut(self.head_text), run_time=0.3)
            self.shown.remove(self.head_text)
        self.head_text = new
        self.shown.add(new)
        return anims

    def play_beat(self, narration: str, layout: str, data: dict):
        self.clear_body(keep_heading=layout not in ("title", "sources"))
        builder = getattr(self, f"build_{layout}", self.build_points)
        steps = builder(data)                      # list of animation groups, in order
        steps = [s for s in steps if s]
        text = narration.strip()
        if text and self.burn:
            cap = ltext(text, size=22, color=MUTED, width=100)
            cap.scale_to_fit_width(min(cap.width, SAFE_W))
            if cap.height > 0.85:
                cap.scale_to_fit_height(0.85)
            cap.move_to(DOWN * 3.45)
            self.add_body(cap)
            steps = [[FadeIn(cap, run_time=0.4)]] + steps
        if not text:
            for s in steps:
                self.play(*s)
            self.wait(1.5)
            return
        with self.voiceover(text=text) as tr:
            total = max(tr.duration, 0.5)
            # spread the build over ~75% of the narration, leave the rest to read
            gap = max(0.0, (total * 0.75 - sum(_rt(s) for s in steps)) / max(1, len(steps)))
            for s in steps:
                self.play(*s)
                if gap > 0.05:
                    self.wait(min(gap, 2.5))

    def add_body(self, m):
        self.shown.add(m)
        return m

    # -- layouts. Each returns a list of animation lists.
    def build_title(self, d):
        t = ltext(d.get("title", self.title), size=52, weight="BOLD", width=30)
        t.scale_to_fit_width(min(t.width, SAFE_W))
        parts = [t]
        if d.get("subtitle"):
            parts.append(ltext(d["subtitle"], size=30, color=MUTED, width=46))
        g = VGroup(*parts).arrange(DOWN, buff=0.4).move_to(ORIGIN)
        rule = Line(LEFT * 2.2, RIGHT * 2.2, color=ManimColor(TEAL), stroke_width=3).next_to(g, DOWN, buff=0.45)
        self.add_body(g)
        self.add_body(rule)
        steps = [[Write(t, run_time=min(2.2, 0.6 + 0.04 * len(d.get("title", ""))))], [Create(rule, run_time=0.6)]]
        if len(parts) > 1:
            steps.insert(1, [FadeIn(parts[1], shift=UP * 0.2, run_time=0.7)])
        return steps

    def build_points(self, d):
        steps = [self.set_heading(d.get("heading"))]
        items = [s for s in d.get("items") or [] if s][:6]
        if not items:
            return steps
        width = 38 if len(items) > 3 else 44
        boxes = [box(label(s, size=28 if len(items) > 3 else 32, width=width), PALETTE[i % len(PALETTE)],
                     pad_x=0.5, pad_y=0.3)
                 for i, s in enumerate(items)]
        wmax = max(b.width for b in boxes)
        boxes = [box(b.body, b.tone, min_w=wmax) for b in boxes]
        g = fit(stack(boxes, buff=0.26))
        self.add_body(g)
        return steps + [[FadeIn(b, shift=(LEFT if IS_RTL else RIGHT) * 0.25, run_time=0.6)] for b in boxes]

    def build_steps(self, d):
        steps = [self.set_heading(d.get("heading"))]
        items = [s for s in d.get("items") or [] if s][:6]
        boxes = []
        for i, s in enumerate(items, 1):
            b = box(label(s, size=28, width=16), PALETTE[(i - 1) % len(PALETTE)], fill=0.2, pad_x=0.45, pad_y=0.32)
            n = badge(str(i), PALETTE[(i - 1) % len(PALETTE)]).move_to(b.frame.get_corner(UP + (LEFT if IS_RTL else RIGHT)))
            boxes.append(VGroup(b, n))
        per_row = 3 if len(boxes) > 4 else max(1, len(boxes))
        rows = [reading_row(boxes[i:i + per_row], buff=0.9) for i in range(0, len(boxes), per_row)]
        g = fit(VGroup(*rows).arrange(DOWN, buff=0.9))
        self.add_body(g)
        out = []
        for i, b in enumerate(boxes):
            anims = [FadeIn(b, shift=UP * 0.15, run_time=0.6)]
            if i:
                a = arrow_between(boxes[i - 1], b)
                self.add_body(a)
                anims = [GrowArrow(a, run_time=0.4)] + anims
            out.append(anims)
        return steps + out

    def build_card(self, d):
        steps = [self.set_heading(d.get("heading"))]
        front = box(label(d.get("front", ""), size=38, width=32), TEAL, pad_x=0.6, pad_y=0.45, fill=0.18)
        back = box(label(d.get("back", ""), size=34, width=36), GREEN, pad_x=0.6, pad_y=0.4, fill=0.18)
        g = fit(VGroup(front, back).arrange(DOWN, buff=1.0))
        a = arrow_between(front, back)
        self.add_body(g)
        self.add_body(a)
        return steps + [[FadeIn(front, scale=0.95, run_time=0.7)], [GrowArrow(a, run_time=0.4)],
                        [FadeIn(back, shift=UP * 0.2, run_time=0.7)]]

    def _options(self, d, correct=None):
        opts = d.get("options") or []
        boxes = []
        for oid, text in opts[:6]:
            ok = correct is not None and oid in correct
            color = GREEN if ok else (DIM if correct is not None else GRAY)
            mark = "✓ " if ok else ""
            shown = text if oid in ("T", "F") else f"{oid}) {text}"
            boxes.append(box(label(f"{mark}{shown}", size=28, width=28,
                                   color=WHITE if correct is None or ok else MUTED), color, fill=0.22 if ok else 0.1))
        if not boxes:
            return None, []
        wmax = max(b.width for b in boxes)
        boxes = [box(b.body, b.tone, min_w=wmax, fill=0.22 if b.tone == GREEN else 0.1) for b in boxes]
        cols = 2 if len(boxes) > 2 and wmax < 6 else 1
        rows = [reading_row(boxes[i:i + cols], buff=0.4) for i in range(0, len(boxes), cols)]
        return VGroup(*rows).arrange(DOWN, buff=0.25), boxes

    def build_quiz(self, d):
        steps = [self.set_heading(d.get("heading"))]
        stem = label(d.get("stem", ""), size=36 if not d.get("code") else 30, width=40 if not d.get("code") else 56)
        grid, boxes = self._options(d)
        parts = [stem] + ([code_mob(d["code"])] if d.get("code") else []) + ([grid] if grid else [])
        g = fit(VGroup(*parts).arrange(DOWN, buff=0.5))
        self.add_body(g)
        out = [[FadeIn(stem, run_time=0.6)]] + ([[FadeIn(parts[1], run_time=0.6)]] if d.get("code") else [])
        if boxes:
            out.append([LaggedStart(*[FadeIn(b, shift=UP * 0.15) for b in boxes], lag_ratio=0.25, run_time=1.4)])
        return steps + out

    def build_answer(self, d):
        steps = [self.set_heading(d.get("heading"))]
        correct = set(d.get("correct") or [])
        parts = [label(d.get("stem", ""), size=26, width=50, color=MUTED)]
        grid, boxes = self._options(d, correct) if d.get("options") else (None, [])
        if grid:
            parts.append(grid)
        else:
            parts.append(box(label("✓ " + d.get("answer", ""), size=30, width=40), GREEN, fill=0.22))
        if d.get("explanation"):
            parts.append(label(d["explanation"], size=24, width=56, color=MUTED))
        g = fit(VGroup(*parts).arrange(DOWN, buff=0.5))
        self.add_body(g)
        out = [[FadeIn(VGroup(*parts[:2]), run_time=0.6)]]
        hit = [b for b in boxes if b.tone == GREEN] or ([parts[1]] if not grid else [])
        if hit:
            out.append([Indicate(h, color=ManimColor(GREEN), scale_factor=1.06, run_time=0.9) for h in hit])
        if d.get("explanation"):
            out.append([FadeIn(parts[-1], shift=UP * 0.15, run_time=0.7)])
        return steps + out

    def build_versus(self, d):
        steps = [self.set_heading(d.get("heading"))]
        wrong = box(stack([label("✗ " + d.get("wrong_label", ""), size=24, color=RED),
                           label(d.get("wrong", ""), size=30, width=22)], buff=0.25), RED, pad_x=0.55, pad_y=0.45)
        right = box(stack([label("✓ " + d.get("right_label", ""), size=24, color=GREEN),
                           label(d.get("right", ""), size=30, width=22)], buff=0.25), GREEN, pad_x=0.55, pad_y=0.45)
        g = fit(reading_row([wrong, right], buff=1.2))
        a = arrow_between(wrong, right)
        self.add_body(g)
        self.add_body(a)
        return steps + [[FadeIn(wrong, shift=UP * 0.2, run_time=0.7)], [GrowArrow(a, run_time=0.4)],
                        [FadeIn(right, shift=UP * 0.2, run_time=0.7)]]

    def build_formula(self, d):
        steps = [self.set_heading(d.get("name"))]
        f = math_mob(d.get("latex", ""), size=64)
        fb = box(f, YELLOW, pad_x=0.6, pad_y=0.4, fill=0.08)
        parts = [fb]
        chips = []
        for sym, meaning in (d.get("vars") or [])[:4]:
            s = math_mob(sym, size=34, color=TEAL)
            chips.append(box(reading_row([s, label(meaning, size=26, width=22)], buff=0.25), TEAL, fill=0.1))
        if chips:
            parts.append(VGroup(*[reading_row(chips[i:i + 2], buff=0.4) for i in range(0, len(chips), 2)])
                         .arrange(DOWN, buff=0.25))
        if d.get("use"):
            parts.append(label(d["use"], size=24, width=56, color=MUTED))
        g = fit(VGroup(*parts).arrange(DOWN, buff=0.55))
        self.add_body(g)
        out = [[Write(f, run_time=1.4), Create(fb.frame, run_time=1.0)]]
        if chips:
            out.append([LaggedStart(*[FadeIn(c, shift=UP * 0.15) for c in chips], lag_ratio=0.3, run_time=1.2)])
        if d.get("use"):
            out.append([FadeIn(parts[-1], run_time=0.6)])
        return steps + out

    def build_code(self, d):
        steps = [self.set_heading(d.get("heading"))]
        c = code_mob(d.get("code", ""))
        parts = [c] + ([label(d["note"], size=24, width=56, color=MUTED)] if d.get("note") else [])
        g = fit(VGroup(*parts).arrange(DOWN, buff=0.45))
        self.add_body(g)
        lines = c.body
        out = [[Create(c.frame, run_time=0.6)],
               [LaggedStart(*[FadeIn(ln, shift=RIGHT * 0.1) for ln in lines], lag_ratio=0.15,
                            run_time=min(3.0, 0.3 * len(lines) + 0.5))]]
        if d.get("note"):
            out.append([FadeIn(parts[-1], run_time=0.6)])
        return steps + out

    def build_tree(self, d):
        steps = [self.set_heading(d.get("heading"))]
        inner = [label(d.get("root", ""), size=36, width=28)]
        if d.get("detail"):
            inner.append(label(d["detail"], size=22, width=44, color=MUTED))
        root = box(VGroup(*inner).arrange(DOWN, buff=0.15), TEAL, pad_x=0.55, pad_y=0.3, fill=0.22)
        parts = [root]
        kids = [box(label(s, size=26, width=16), PALETTE[(i + 1) % len(PALETTE)], fill=0.14)
                for i, s in enumerate((d.get("children") or [])[:6])]
        if kids:
            per = 3 if len(kids) > 4 else len(kids)
            parts.append(VGroup(*[reading_row(kids[i:i + per], buff=0.45) for i in range(0, len(kids), per)])
                         .arrange(DOWN, buff=0.45))
        g = fit(VGroup(*parts).arrange(DOWN, buff=0.6))
        lines = [Line(root.frame.get_bottom(), k.frame.get_top(), stroke_width=2, color=ManimColor(DIM)) for k in kids]
        self.add_body(g)
        for ln in lines:
            self.add_body(ln)
        out = [[FadeIn(root, scale=0.95, run_time=0.6)]]
        if kids:
            out.append([LaggedStart(*[Create(ln) for ln in lines], lag_ratio=0.15, run_time=0.8)])
            out.append([LaggedStart(*[FadeIn(k, shift=DOWN * 0.15) for k in kids], lag_ratio=0.2, run_time=1.2)])
        return steps + out

    def build_table(self, d):
        steps = [self.set_heading(d.get("heading"))]
        cols = d.get("columns") or []
        rows = (d.get("rows") or [])[:4]
        ncol = 1 + len(cols)
        cw = min(3.6, SAFE_W / max(1, ncol) - 0.2)
        chars = max(10, int(cw * 4.2))

        def cell(s, color, bold=False, fill=0.1):
            t = ltext(s, size=24, width=chars, weight="BOLD" if bold else "NORMAL")
            if t.width > cw - 0.3:
                t.scale_to_fit_width(cw - 0.3)
            return box(t, color, min_w=cw, fill=fill, pad_x=0.15, pad_y=0.16, stroke=2)

        corner = cell(" ", BG, fill=0)
        corner.frame.set_stroke(opacity=0)          # empty top-left cell: keeps the grid, draws nothing
        head = reading_row([corner] + [cell(c, PALETTE[i % len(PALETTE)], True, 0.2)
                                       for i, c in enumerate(cols)], buff=0.12)
        body = [reading_row([cell(r[0], GRAY, True)] + [cell(c, DIM) for c in r[1:ncol]], buff=0.12) for r in rows]
        g = fit(VGroup(head, *body).arrange(DOWN, buff=0.12))
        self.add_body(g)
        return steps + [[FadeIn(head, run_time=0.6)]] + [[FadeIn(r, shift=UP * 0.1, run_time=0.5)] for r in body]

    def build_sources(self, d):
        h = ltext(d.get("heading", "Sources"), size=30, weight="BOLD", color=MUTED)
        items = [ltext(s, size=22, color=MUTED, width=70) for s in d.get("items") or []][:4]
        g = fit(stack([h] + items, buff=0.22))
        self.add_body(g)
        return [[FadeIn(g, run_time=0.8)]]


def _rt(anims) -> float:
    try:
        return max(getattr(a, "run_time", 1.0) for a in anims)
    except ValueError:
        return 0.0


# ----------------------------------------------------------------------------- plans without layout

def infer(b: dict, k: int, plan: dict) -> tuple[str, dict]:
    """Pick a layout for a beat that has none (storyboards written by sv-visual-explainer)."""
    if b.get("layout"):
        return b["layout"], dict(b.get("data") or {})
    items = [i for i in b.get("on_screen") or [] if isinstance(i, dict)]
    texts = [i["content"] for i in items if i.get("kind") == "text"]
    maths = [i["content"] for i in items if i.get("kind") == "math"]
    codes = [i["content"] for i in items if i.get("kind") == "code"]
    if k == 0 and len(items) <= 2 and not maths and not codes:
        return "title", {"title": texts[0] if texts else plan.get("title", ""),
                         "subtitle": texts[1] if len(texts) > 1 else None}
    if codes:
        return "code", {"heading": texts[0] if texts else None, "code": codes[0],
                        "note": " ".join(texts[1:]) or None}
    if maths:
        return "formula", {"name": texts[0] if texts else None, "latex": maths[0],
                           "use": " ".join(texts[1:]) or None}
    if len(texts) >= 2:
        return "points", {"heading": texts[0], "items": texts[1:]}
    return "points", {"items": texts}


__all__ = ["PlanScene", "infer", "box", "badge", "heading", "label", "arrow_between", "fit", "math_mob",
           "code_mob", "PALETTE", "BG", "TEAL", "GREEN", "ORANGE", "YELLOW", "RED", "PURPLE", "GRAY", "MUTED", "DIM"]
