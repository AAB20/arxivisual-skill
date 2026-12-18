# Manim scene rules (Manim Community v0.18+, manim-voiceover)

## File skeleton
```python
from manim import *
from manim_voiceover import VoiceoverScene
from axv_runtime import *


class Scene1(VoiceoverScene):
    def construct(self):
        setup_voice(self)

        # Beat 1: title
        title = title_text("...")            # on-screen language
        with self.voiceover(text="...") as tracker:   # narration language
            self.play(Write(title), run_time=tracker.duration)
        self.play(FadeOut(title))

        # Beat 2: ...
```
- One `VoiceoverScene` subclass, named exactly as given (e.g. `Scene1`). Mark beats with `# Beat N:` comments in plan order.
- One `with self.voiceover(text=...)` block per plan beat, using the plan's narration text (light edits allowed for flow).
- Inside a voiceover block, the main `self.play(...)` gets `run_time=tracker.duration` (or split it: `run_time=tracker.duration * 0.6` and `* 0.4`). Short tidy-up animations go outside the block.
- No external files: no `SVGMobject`, `ImageMobject`, no reading data from disk. Build everything from primitives.
- Background stays the default black. Palette: `BLUE_C`, `TEAL_C`, `GREEN_C`, `YELLOW_C`, `ORANGE`, `RED_C`, `PURPLE_B`, `GRAY_B`, `WHITE`.

## Layout
- Keep everything inside x ∈ [-6, 6], y ∈ [-3.5, 3.5]. The frame is 14.2 × 8 units.
- Titles: `title.to_edge(UP, buff=0.5)`. Captions: `to_edge(DOWN, buff=0.5)`.
- `next_to(..., buff=0.3)` or more; `arrange(direction, buff=0.3)` or more. `VGroup(...)` itself takes no `buff`.
- At most ~7 labelled things on screen at once. `FadeOut` the old diagram before building a new one.
- After building a group, if it may be too wide: `if g.width > 11: g.scale_to_fit_width(11)`; too tall: `scale_to_fit_height(6)`.
- `width=`/`height=` keywords only on `Rectangle`, `RoundedRectangle`, `Ellipse`; for others use `.scale_to_fit_width()`.
- `self.camera.frame` only in `MovingCameraScene`; avoid camera moves in general.
- Prefer `Create`, `Write`, `FadeIn`, `FadeOut`, `Transform`, `ReplacementTransform`, `GrowArrow`, `Indicate`, `Circumscribe`, `LaggedStart`.
- Arrows: `Arrow(a.get_right(), b.get_left(), buff=0.15)` (swap sides for RTL flow, see i18n-text.md).
- Matrices: `Matrix([[...]])` or a `VGroup` grid of `Square`s with `ltext`/`MathTex` entries; keep ≤ 5×5 visible cells.

## Math
- `MathTex(r"...")` with raw strings. Each argument must compile alone; never split `\frac{` / `\left(` / `\begin{}` across arguments.
- To colour parts, split at safe boundaries: `MathTex("Q", "K^T", "V")` then `eq[1].set_color(YELLOW_C)`.
- Math is always left-to-right, also on Arabic screens.

## Narration
- 12-28 words per block, in the narration language. Explain the idea ("Each query is compared with every key…"), never the animation ("Now we draw…").
- Numbers and symbols spoken as words where natural for the language (Arabic: "جذر دي كي", Turkish: "dk'nın karekökü").
- No LaTeX, markdown or emoji in narration text.
