# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `needs OCR` / extraction `failed` for a PDF | scanned pages, no text layer | install Tesseract with `eng+ara+tur` (`sv.py doctor` shows it), re-run ingest; or export a text PDF |
| "needs LibreOffice" for `.doc`, `.ppt`, `.xls`, Keynote, Pages... | LibreOffice not installed | install LibreOffice, or export the file as PDF |
| "LibreOffice could not convert this file" | damaged, password-protected or unusual file | open and re-save it, or export as PDF |
| "audio/video needs a transcript" | no subtitles and no local transcriber | put `lecture.srt`/`.vtt` next to the recording, or `pip install faster-whisper` |
| `.7z`, `.rar`, `.msg`, `.djvu` skipped | not read | extract the archive / save the e-mail as .eml / convert to PDF |
| "skipped unsafe entry" in an archive | an entry pointing outside the archive folder | nothing to do: it was blocked on purpose |
| Spreadsheet dates show as numbers | XLSX stores dates as serial numbers | expected; the values are as saved |
| `PDF structure problems ... repaired` warning | damaged file | PyMuPDF repaired what it could; re-export or re-download the PDF if pages are missing |
| A file got the wrong type | heuristic classification | `sv.py reclassify <course> --as "file.pdf=TEXTBOOK"`; it is remembered on re-ingest |
| Validation: `quote not found` | the quote is paraphrased or from another file | copy the text from `sv.py show`; the agents do this in the repair loop |
| Validation: `quote not on p. 3 (found on p. 4)` | wrong page number | check p. 4 and fix the citation (never applied automatically) |
| Validation: `exam_prediction` | wording such as "will be on the exam" | rephrase as practice; predictions are never allowed |
| Artifact `invalid` | JSON syntax or top-level schema error | the message gives the line/column; JSON needs `\\` for LaTeX backslashes |
| Formulas show as `$...$` | offline, KaTeX could not load | normal offline fallback; connect once or read the LaTeX |
| Arabic file names look reversed in a chip | old build | rebuild; chips isolate names with `<bdi>` |
| Page warning "some letters could not be decoded" (Kurdish/Persian PDF) | the PDF maker stored letters such as ێ ڵ with wrong codes | give the original DOCX, or re-export the PDF from Word or LibreOffice |
| A Kurmanji file is detected as Turkish, or Badini Kurdish as Sorani | too few distinctive letters | rebuild with `--lang kmr`; the page language follows `--lang`, not detection |
| No `mindmap.png` for Arabic | PyMuPDF's SVG renderer cannot shape Arabic | use `mindmap.svg` or `mindmap.html` (browser shapes it) |
| No `flashcards.apkg` | `genanki` not installed | `pip install genanki`, or import `flashcards-anki.txt` |
| Progress lost | browser storage cleared, or another browser/profile | export progress regularly; import it on the new browser |
| Progress from an older build missing | course id changed | keep the same `--course-id` when rebuilding |
| `study.html` opened from a different folder shows no source links | links are relative to the course folder | keep `study.html` inside the course folder, or use `--copy-sources` |
| Windows console shows `?` instead of Arabic | console code page | the scripts force UTF-8 output; in old consoles run `chcp 65001` |
| Videos missing in mode visual | Manim/FFmpeg/LaTeX missing or render failed | `python .claude/skills/arxivisual/scripts/doctor.py`; the rest of the pack is unaffected |
