# JSON shapes

All files are UTF-8 JSON written with real characters (no `\uXXXX` escapes needed).
**Backslashes in JSON strings must be doubled**: write `"\\frac{a}{b}"`, not `"\frac{a}{b}"` (`\f` would silently become a form-feed character).

## Analysis: `output/<id>/analysis/<section_id>.json` (arxiv-section-analyzer)
```json
{
  "section_id": "S3",
  "needs_visualization": true,
  "reasoning": "One or two sentences, English.",
  "candidates": [
    {
      "section_id": "S3",
      "concept_name": "Scaled dot-product attention",
      "concept_description": "What the concept is and the one idea a viewer should leave with.",
      "visualization_type": "equation",
      "priority": 5,
      "context": "Key facts, symbols and equations from the section the planner will need (LaTeX kept as-is)."
    }
  ]
}
```
- `section_id` is the first section of the unit; when short sections are merged, also add `"section_ids": ["S6", "S7"]`.
- `visualization_type`: `architecture` | `equation` | `algorithm` | `data_flow` | `matrix` | `geometry` | `comparison` | `overview` (a section's main message as a simple visual story; used in per-section mode for sections with no single mechanism to animate).
- `priority`: 1-5. 5 = central to the paper and much clearer animated than in text.
- Per-section mode (default): exactly 1 candidate. Top-N mode: 0-2 candidates per section, and `needs_visualization: false` with an empty list is a fine answer.

## Plan: `output/<id>/<lang>/plans/<n>.json` (arxiv-viz-planner)
```json
{
  "n": 1,
  "section_id": "S3",
  "concept_name": "Scaled dot-product attention",
  "title": "الانتباه بالضرب النقطي المُقيَّس",
  "lang": "ar",
  "narration_lang": "ar",
  "visualization_type": "equation",
  "duration_seconds": 40,
  "learning_goal": "One sentence in the target language.",
  "beats": [
    {
      "order": 1,
      "purpose": "title",
      "narration": "Spoken text in the narration language, 12-28 words, explains the idea, never describes the animation.",
      "on_screen": [
        {"kind": "text", "content": "الانتباه بالضرب النقطي"},
        {"kind": "math", "content": "\\mathrm{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V"},
        {"kind": "shape", "content": "three stacked rectangles labelled Q, K, V"}
      ],
      "visual": "English description of what is drawn and how it moves, for the code writer.",
      "duration_seconds": 6
    }
  ]
}
```
- 4-6 beats, total 30-45 s. Beat 1 is a short title beat; the last beat is a one-line takeaway.
- `on_screen.text` items are in the on-screen language (`lang`), short (≤ 6 words for labels, ≤ 14 for a caption).
- `math` items are LaTeX only, no words in any language (use `\text{}` only for Latin abbreviations like `\text{FFN}`).
- `title` is in `lang`; `concept_name` stays English (used for file bookkeeping).

## Reader text: `output/<id>/<lang>/reader.json` (arxiv-translator)
```json
{
  "lang": "tr",
  "title": "Dikkat Tek İhtiyacınız",
  "abstract": "Translated abstract, math kept as $...$.",
  "sections": [
    {"id": "S1", "title": "Giriş", "summary": "120-250 word summary in the target language. Paragraphs separated by a blank line. Math as $...$ or $$...$$."}
  ]
}
```
Every section id from `paper.json` must appear once, in the same order.

## QA verdict (returned as text by arxiv-visual-qa)
```json
{"verdict": "ok|minor|major", "issues": [{"frame": 2, "problem": "Arabic label overlaps the arrow on the right", "fix": "move label UP with buff 0.4"}]}
```
