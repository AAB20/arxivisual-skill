# Workflows

## 1. A full study pack for a course
```
/studyvisual "D:/courses/CS201/" --lang en
```
Put lectures, notes, the textbook chapter and any past exams in one folder (subfolders are fine). Claude ingests and
shows a table of sources and their types; correct a type if needed ("the second file is a past exam"). At the end
open `output/cs201/study.html`.

## 2. Exam preparation
```
/studyvisual lectures/ textbook.pdf midterm_2023.pdf midterm_2024.pdf --mode exam --lang ar
```
You get an exam-focused summary (what the past exams asked, cited to them), the formula sheet, a question bank and
practice exams in the format of the past exams. Use **Practice tests → Exam simulation (timed)**. Without a past exam the
pack says so and writes no exam-pattern questions.

## 3. Flashcards only, into Anki
```
/studyvisual week5.pptx --mode flashcards --export anki
```
Import `flashcards/flashcards-anki.txt` in Anki (File → Import), or install `genanki` for a `.apkg`. Or study in the
page: **Flashcards → Study now** (Space flips, 1-4 rates).

## 4. Revision from your results
1. In the study page: **Progress → Export progress** → `progress-cs201.json`.
2. `/studyvisual output/cs201 --mode revision --progress progress-cs201.json`
3. Claude runs `sv.py analytics`, then writes extra questions and cards for weak topics (topics with ≥ 3 attempts and
   < 60 % correct) and rebuilds the page. Your progress stays in the browser (same course id).

## 5. Add a language
```
/studyvisual output/cs201 --lang tr
```
The localization agent writes `*.tr.json` (ids and citations unchanged) and `study.tr.html` is built; the language
switch in the page links the versions.

## 6. Compare lecture vs textbook
```
/studyvisual slides.pdf textbook_ch4.pdf --mode quick
```
Then open **Sources** in the page: real conflicts are shown with both positions and citations, plus gaps (taught but
not in the textbook, textbook-only).

## 7. Videos for hard topics
```
/studyvisual output/cs201 --mode visual --lang ar
```
Needs the Manim setup (see INSTALL). Videos appear under their topic in **Explanations**.

## 8. A research paper (legacy)
```
/studyvisual --paper 1706.03762 --lang ar      # same as /arxivisual 1706.03762 --lang ar
```

## Working with sources by hand
```bash
python .claude/skills/studyvisual/scripts/sv.py search output/cs201 "load factor"
python .claude/skills/studyvisual/scripts/sv.py show output/cs201 src-47b4707c 2
python .claude/skills/studyvisual/scripts/sv.py reclassify output/cs201 --as "quiz1.pdf=PAST_EXAM"
python .claude/skills/studyvisual/scripts/sv.py validate output/cs201
python .claude/skills/studyvisual/scripts/sv.py build output/cs201 --export html,pdf
```
