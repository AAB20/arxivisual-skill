# Citations and provenance

## Shape
```json
{"source_id": "src-1a2b3c4d", "page": 4, "quote": "A stable sorting algorithm keeps records with equal keys in their original relative order."}
```
- `source_id`: from `sources/source-index.json` (`src-` + first 8 hex chars of the file's SHA-256; stable across runs).
- `page`: the 1-based **unit number** from `sv.py show`/`search` (never a number printed inside the document).
  What a unit is depends on the format; its `label` says which, and the study page shows it in the reader's language:

  | Source | Unit | Label |
  |---|---|---|
  | PDF, e-book (EPUB/MOBI/FB2), XPS, SVG, and files converted by LibreOffice (.doc, .rtf, .odt, .ppt, .odp, Keynote, Pages, Visio, …) | page (of the PDF / converted PDF) | `p. 3` |
  | PPTX (and .pptm/.ppsx) | slide | `slide 2` |
  | DOCX, TXT/MD, HTML, e-mail, LaTeX, RTF/ODT without LibreOffice | text block | `¶ 4` |
  | ODP without LibreOffice | slide | `slide 2` |
  | XLSX/XLS/ODS/CSV | sheet + row range (up to 60 rows) | `sheet:Grades:61-71` |
  | source code, JSON/XML/YAML, logs | line range (about 80 lines) | `lines 79-143` |
  | Jupyter notebook | cell | `cell 2` |
  | subtitles (.srt/.vtt), videos with subtitles, transcribed audio/video | time range (about 2 minutes) | `time:00:02:00-00:04:00` |
  | image | 1 | `image` |
- `quote`: 3-400 characters copied from that unit's text. Use `sv.py show <course> <source_id> <page>` or
  `sv.py search <course> "words"` to get the text. Do not paraphrase inside `quote`.
- `note` (optional): why this passage supports the claim.

## How the validator checks a quote
The quote and the page text are normalised (Unicode NFKC, case, Arabic diacritics/alef/ya/ta-marbuta variants, Kurdish/Persian/Arabic
letter variants ک=ك, ی=ي, ە=ه, zero-width non-joiner,
quotes, hyphenation, punctuation, whitespace). The quote passes when it appears exactly, or (quotes of 4+ words)
when ≥ 85 % of its words appear in one window of the page in nearly the same order (fuzzy, for line-break and OCR
noise; reordering words that flips the meaning fails). If not found on the cited page but found on
another page of the same source, the error says so ("found on p. 4"); the agent must check that page and fix the
citation. Nothing is corrected automatically.

Quotes from pages that were OCR'd or automatically transcribed are accepted but counted as `ocr_backed` (that text
can be wrong); say so when a fact rests only on such a quote.

## Provenance
| Value | Meaning | Citation |
|---|---|---|
| `source` | The statement is in the cited passage (possibly reworded) | at least one verified citation required |
| `ai_explanation` | Your own explanation, analogy, example or simplification | none needed; may add citations for the facts it builds on |
| `inference` | A conclusion you drew from sources that they do not state | cite the premises if possible |

The study page shows a badge for each (`Source` + clickable page chips, `AI explanation`, `Inference`).
An item marked `source` whose citations all fail validation is excluded.

## Rules
- One claim, one or more citations; a block that mixes sourced facts with your own analogy should be split, or marked
  `ai_explanation` with citations for the facts.
- Quote the source language as it is (an Arabic summary of an English lecture quotes the English sentence).
- Never invent page numbers, never cite a source you have not read through `show`/`search`, never cite a file that
  is not in the source index.
- Do not use a past exam as evidence for a fact; it only shows what was asked.
