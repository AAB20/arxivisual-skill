# Formats

## Input formats
Give files, folders or archives in any mix. Each file is read by the reader for its type; a wrong or missing
extension is detected from the content ("read as .pdf (detected from the content)").

| Kind | Extensions | Needs | Citation unit |
|---|---|---|---|
| PDF | `.pdf`, `.ai` | - | page |
| Word | `.docx .docm .dotx .dotm` | - (python-docx optional) | text block ¶ |
| PowerPoint | `.pptx .pptm .ppsx .ppsm .potx .potm` | - | slide |
| Excel | `.xlsx .xlsm .xltx .xltm` | - | sheet + rows |
| OpenDocument spreadsheet | `.ods` | - | sheet + rows |
| CSV / TSV | `.csv .tsv .tab` | - | rows |
| Plain text, Markdown | `.txt .md .markdown .text`, no extension | - | text block ¶ |
| LaTeX, BibTeX, RST, Org, AsciiDoc | `.tex .bib .rst .org .adoc ...` | - | text block ¶ (LaTeX sections become headings) |
| Web pages | `.html .htm .xhtml .mht .mhtml` | - | text block ¶ |
| E-mail | `.eml` | - | text block ¶ (attachments are listed, not read) |
| E-books, XPS, SVG | `.epub .mobi .fb2 .xps .oxps .svg` | - | page (as laid out by PyMuPDF) |
| Comic archive | `.cbz` | Tesseract | page (OCR) |
| Source code and data | `.py .java .c .cpp .cs .js .ts .go .rs .m .r .jl .sql .sh .json .xml .yaml ...` (about 90) | - | line range |
| Jupyter | `.ipynb` | - | cell (code, markdown, text output) |
| Subtitles | `.srt .vtt .sbv` | - | time range |
| Images | `.png .jpg .tif .bmp .webp .gif .jp2 .psd ...` | Tesseract | image (OCR) |
| Legacy and other office files | `.doc .dot .rtf .odt .ott .wpd .wps .pages .abw .lwp .hwp .pub .vsd .vsdx .odg`, `.ppt .pps .pot .odp .otp .key`, `.xls .xlsb .xlt .numbers .fods` | **LibreOffice** | page of the converted PDF (spreadsheets: sheet + rows) |
| ODT/ODP/RTF without LibreOffice | `.odt .odp .rtf` | - | text block ¶ / slide (text only) |
| Video | `.mp4 .mkv .mov .avi .webm .wmv .m4v .mpg .3gp` | FFmpeg (subtitle track) or a transcriber | time range |
| Audio | `.mp3 .wav .m4a .aac .ogg .opus .flac .wma .amr` | faster-whisper or openai-whisper | time range |
| Archives | `.zip .tar .tgz .tar.gz .tar.bz2 .tar.xz .gz .bz2 .xz` | - | each file inside is its own source |

Not read (the reason and the fix are reported): `.7z .rar` (extract first), `.msg` (save as .eml), `.djvu .ps .eps`
(convert to PDF), `.heic` (export as JPEG), Kindle `.azw/.azw3` (convert to EPUB), `.chm`, and binary files of other
kinds (programs, databases, CAD...).

Notes:
- **LibreOffice conversion** runs headless with a private profile (a running LibreOffice is not disturbed; macros are
  not run) and takes about 10 s per file. The converted PDF is kept in `sources/converted/<id>.pdf`; the study page
  links citations to its pages. If LibreOffice is missing, `.odt/.odp/.rtf` are still read as text; the other formats
  are reported as needing it.
- **Archives** are unpacked into `sources/archives/<id>/`. Entries with absolute paths or `..`, links, encrypted
  entries, `__MACOSX` files and suspicious compression ratios are skipped and listed; limits are 5000 files / 2 GB.
  Sources are named `archive.zip/folder/file.pdf`.
- **Recordings:** if `lecture.srt` or `lecture.vtt` sits next to `lecture.mp4`, the subtitle file is used and the video
  is skipped. Otherwise the subtitle track inside the video is used (FFmpeg). Otherwise, if faster-whisper or
  openai-whisper is installed, the recording is transcribed locally (model `small`, or set `SV_WHISPER_MODEL`); the
  first run downloads the model. Transcribed text is marked like OCR text.

# Output formats

Everything for a course is under `output/<course-id>/` (or the folder you pass to `sv.py`).

| Path | Content |
|---|---|
| `manifest.json` | course id, title, language, source policy, sources (summary), limitations, built artifacts |
| `sources/source-index.json` | one entry per source: id, filename, path/link, sha256, format, language, units, extraction status, classification (type, confidence, reasons), priority, role |
| `sources/extracted/<id>.json` | text per page/slide/block with labels, headings, sections, language, status, warnings |
| `sources/overrides.json` | your type and priority overrides |
| `analysis/source-comparison.json` | script analysis: terms, coverage, definitions, candidate conflicts, duplicates, formulas, code, gaps |
| `analysis/topic-map.json` | topics, terminology, conflicts, gaps (agent) |
| `analysis/evidence-map.json` | which artifact item cites which page (build) |
| `summaries/summaries.json` + `quick-review.md`, `comprehensive.md`, `exam-focused.md` | summaries |
| `explanations/explanations.json` | three-level explanations |
| `formulas/formula-sheet.json` + `formula-sheet.md` | formulas, code, symbols |
| `mindmaps/mindmap.json`, `.svg`, `.png`, `.mmd`, `mindmap.html` | mind map (PNG skipped for Arabic) |
| `assessments/question-bank.json`, `practice-test.html`, `answer-key.md` | questions, the practice page, answers |
| `flashcards/flashcards.json`, `flashcards.csv`, `flashcards-anki.txt`, `flashcards.apkg` | cards; `.apkg` only with genanki |
| `qa/validation-report.json`, `qa/qa-report.json` | validation and QA results |
| `analytics/learning-report.json`, `weakness-report.md` | from a progress file |
| `exports/study-pack.pdf` | with `--export pdf` |
| `<lang>/plans`, `<lang>/scenes`, `<lang>/videos` | mode `visual` |
| `study.html` (`study.<lang>.html`) | the study page |

Language variants: an artifact in a language other than the course language is `<name>.<lang>.json`, and its outputs
get the same suffix (`study.ar.html`, `quick-review.ar.md`, `mindmap.ar.svg`).

## Exports
- **Markdown**: citations as `_[file, p. 3]_`, AI explanations as `_[AI explanation]_`; math stays `$...$`.
- **CSV** (`flashcards.csv`): UTF-8 with BOM (Excel shows Arabic/Turkish correctly); columns
  `id, format, front, back, topic_id, tags, source`.
- **Anki text** (`flashcards-anki.txt`): `#separator:tab`, `#html:true`, `#deck:`, `#notetype:Basic`, tags column;
  import with File → Import. Math is converted to Anki's `\( \)` / `\[ \]` MathJax.
- **Anki package** (`flashcards.apkg`): only when `genanki` is installed.
- **PDF** (`exports/study-pack.pdf`): summaries, formula sheet, questions and answer key via PyMuPDF; math is shown as
  LaTeX source; Arabic needs an Arabic-capable system font.
- **Mermaid** (`mindmap.mmd`): paste into any Mermaid renderer.

## Progress file
Exported from the study page (Progress → Export progress): `progress-<course>.json` with `attempts` (question id,
topic, score, mode, self-graded), `cards` (FSRS state per card id), `reviews`, `exams`, `settings`. Import it on
another device, or pass it to `sv.py analytics`.
