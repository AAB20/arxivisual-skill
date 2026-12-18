# Arabic, Turkish and Kurdish on-screen text

`axv_runtime` (imported by every scene) reads `AXV_LANG` and gives you:

| helper | use |
|---|---|
| `ltext(s, size=36, color=WHITE, width=None)` | any human-language text: picks the font, scales Arabic ×1.15, word-wraps (ar 28 chars, tr 34) |
| `title_text(s, size=44)` | bold `ltext` for beat titles |
| `row(a, b, c, buff=0.3)` | put items side by side **in reading order**: left→right, or right→left when `IS_RTL` |
| `reading_edge()` | `RIGHT` for Arabic, `LEFT` otherwise: where lines and lists start |
| `IS_RTL`, `LANG` | flags for small branches |

## Arabic (`ar`)
- **All Arabic goes in `ltext()`**. Pango shapes it (joined letters, right-to-left). LaTeX cannot: Arabic inside `Tex`/`MathTex` renders as broken or missing glyphs, and the validator rejects it.
- Mixed text and math: `row(ltext("حيث"), MathTex(r"d_k = 64"))`. Pass parts in the order they are read; `row` mirrors them for RTL.
- Lists and bullet points align to the right: `items.arrange(DOWN, aligned_edge=RIGHT, buff=0.35)` and `items.to_edge(RIGHT, buff=0.8)`. Use `reading_edge()` so the same code works for every language.
- Flow diagrams that represent reading order or time (pipeline steps, sequences) run right→left in Arabic: place step 1 on the right. Diagrams with an inherent direction (a neural net drawn bottom→top, a number line, a plot's x-axis) keep their usual direction.
- Use Arabic-Indic digits only if the plan text already does; Western digits (0-9) are normal in technical Arabic and safer.
- Keep technical terms readable: Arabic term first, English in parentheses only when the term is commonly left in English, e.g. `"المحوّل (Transformer)"`. `ltext` handles the bidi mix.
- Short labels: ≤ 4 words. Arabic is wider than English at the same size; use `size=30` for labels inside boxes and check `if t.width > box.width - 0.3: t.scale_to_fit_width(box.width - 0.3)`.
- `ltext` handles Pango's bidi quirks for you. Do not build Arabic with `Text` yourself:
  - It renders Arabic lines through `MarkupText`, because `Text` drops glyphs in mixed lines ("واجهة RKNN" came out as just "RKNN") and in short words ("صح").
  - It wraps the line in an RTL isolate, so a line that starts with a Latin word ("CPU أم NPU؟") still reads right-to-left.
  - It wraps each Latin/number run in an LTR isolate, so "ذاكرة 4 GiB" does not come out as "GiB 4".
- Do not use `Text(...)` directly (wrong font, no wrap) and never `MarkupText` with Arabic plus manual `<span>` direction hacks.

## Turkish (`tr`)
- Use `ltext()` for all Turkish words so the chosen font has ğ, ş, ı, İ, ç, ö, ü. Never write Turkish inside `Tex`.
- Turkish words are long (agglutination): prefer short noun labels ("Kodlayıcı", "Dikkat", "Kayıp") and let `ltext` wrap captions.
- Case: write the plan's text as given; do not call `.upper()` on Turkish strings (Python maps `i`→`I`, not `İ`).
- Layout is left-to-right like English.

## English (`en`)
Same helpers; `ltext` keeps behaviour consistent so scenes are language-agnostic.

## Sorani Kurdish (`ckb`)
- Arabic script, right to left: everything in the Arabic section applies (`ltext()`, never `Tex`, `IS_RTL` is true,
  flows start on the right). `ltext` uses the same fonts, size scale (×1.15) and wrap width (28) as Arabic.
- Sorani adds letters Arabic fonts may lack (ڕ ڵ ێ ۆ ە ڤ): the runtime prefers Noto Naskh Arabic / Noto Sans Arabic /
  Segoe UI, which have them. If a frame shows boxes, set `AXV_FONT` to a font that has them.
- No Edge or Gemini voice speaks Sorani: the video gets an offline voice if one exists, otherwise a silent track
  timed to the narration, and the subtitles carry the words. Keep narration sentences short.

## Kurmanji Kurdish (`kmr`)
- Latin script, left to right, like Turkish: `ltext()` for every word so ê î û ç ş render; never inside `Tex`.
- espeak-ng is the only offline engine with Kurmanji (`ku`); without it the video is silent with subtitles.
