# arXivisual for Claude Code: Arabic · Türkçe · English

> Looking for study packs from course material (summaries, mind maps, practice tests, flashcards, explainer videos)?
> That is **Studyvisual**, now its own project: [github.com/AAB20/studyvisual](https://github.com/AAB20/studyvisual).
> With both installed, `/studyvisual --paper <paper>` runs this skill.

Turn any arXiv paper, or your own research PDF (paper, thesis, academic or technical report), into a scrollable reader page with short **narrated animated explainers**, in **Arabic (RTL)**, **Turkish** or English. It runs entirely inside [Claude Code](https://claude.com/claude-code) as a **skill plus five subagents**, so Claude does the reading, planning and Manim coding and no extra LLM API key is needed.

Inspired by [rajshah6/arXivisual](https://github.com/rajshah6/arXivisual) (Next.js + FastAPI + Azure OpenAI). This is a clean-room rewrite of the same idea as a Claude Code skill. None of the upstream code is copied.

![Frames from Arabic explainer videos made by the skill: an OS layer diagram, the Linux kernel, an iOS timeline and a device comparison](assets/preview.png)

*Frames from an Arabic run on a five-page report about operating systems.*

```
/arxivisual 1706.03762 --lang ar
/arxivisual https://arxiv.org/abs/2010.11929 --lang tr --max-videos 2   # only the 2 best concepts
/arxivisual 2612.05714 --lang ar --sections S3,S4                     # only these sections
/arxivisual "D:/papers/my-thesis.pdf" --lang ar                        # an uploaded PDF: paper, thesis or report
/arxivisual https://example.edu/tech-report.pdf --lang tr --id tech-report
```

## How it works

```
fetch_paper.py (arXiv or PDF) ─► arxiv-section-analyzer (×sections, parallel) ─► 1 video per section
                                                                    │
   arxiv-translator ◄── paper.json                                  ▼
        │                                       arxiv-viz-planner (×N, parallel)
        │                                                           ▼
        │                                     arxiv-manim-generator (×N, self-validates)
        │                                                           ▼
        │                          validate_scene.py ─► render.py (Manim + TTS)      ─┐
        │                                   ▲  fix loop ≤3                             │
        │                                   └──────────── arxiv-visual-qa ◄── frames ◄─┘
        ▼
  build_reader.py ─► output/<id>/<lang>/index.html
```

| Piece | Path |
|---|---|
| Skill (orchestrator) | `.claude/skills/arxivisual/SKILL.md` |
| Subagents | `.claude/agents/arxiv-{section-analyzer,viz-planner,manim-generator,visual-qa,translator}.md` |
| Scripts | `.claude/skills/arxivisual/scripts/` |
| Rules given to agents | `.claude/skills/arxivisual/references/` |

### Language support
- **On-screen text:** Arabic goes through Pango via `ltext()` in `axv_runtime.py`, which gives joined letters and right-to-left order. Layout mirrors for RTL with `row()` and `reading_edge()`. Math always stays in LaTeX, left-to-right. The validator rejects Arabic inside `Tex`/`MathTex`.
- **Narration:** free Microsoft Edge neural voices through `edge-tts`: `ar-SA-HamedNeural`, `tr-TR-AhmetNeural`, `en-US-AndrewNeural`. You can pick any other voice with `--voice`, e.g. `ar-EG-SalmaNeural` or `tr-TR-EmelNeural`.
- **Gemini voices (optional):** `--tts gemini` uses Gemini TTS from Google AI Studio for a more natural delivery. Create a key at https://aistudio.google.com/apikey and set it yourself:
  ```powershell
  [Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "<your key>", "User")
  ```
  Pick a voice with `--voice Kore` (default `Charon`). Without the key the run falls back to edge-tts. Free-tier keys have low per-minute limits; the service retries with backoff.
- **PDF input:** a local `.pdf` or a PDF URL. `pdf_sections.py` finds the structure from font sizes and numbering: chapters for theses and reports ("Chapter 2", "2. BÖLÜM", "الفصل الثاني"), numbered or Roman sections for papers. It drops the table of contents, front matter, running headers and references, takes the Abstract/Özet/المستخلص as the abstract, and detects whether the document is in English, Arabic or Turkish. Scanned PDFs need OCR first. The reader page links to the uploaded PDF.
- **One video per section** by default (`--max-videos N` for only the N best concepts, `--sections` to pick sections).
- **Reader page:** `dir="rtl"` for Arabic, Noto Naskh/Kufi Arabic fonts, KaTeX math, a translated summary per section with the English original in a fold, and a language switcher.

## Setup

As a Claude Code plugin:
```
/plugin marketplace add AAB20/arxivisual-skill
/plugin install arxivisual@arxivisual
```
The Python packages and programs below are still needed.


Requirements: Python **3.10-3.13**, FFmpeg, a LaTeX distribution, and internet access for arXiv and the TTS voices.

Windows:
```powershell
winget install Gyan.FFmpeg
winget install MiKTeX.MiKTeX
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python .claude\skills\arxivisual\scripts\doctor.py --lang ar
```
macOS and Linux:
```bash
brew install ffmpeg cairo pango mactex-no-gui   # or apt: ffmpeg libcairo2-dev libpango1.0-dev texlive-latex-extra
uv venv -p 3.12 && uv pip install -r requirements.txt
.venv/bin/python .claude/skills/arxivisual/scripts/doctor.py --lang ar
```
Optional: install **Noto Naskh Arabic**, which looks better than Arial/Segoe UI in the videos.

Get the files first:
```bash
git clone https://github.com/AAB20/arxivisual-skill.git
cd arxivisual-skill
```

Then open this folder in Claude Code and run `/arxivisual <paper>`. To use it in other projects:
`python install.py --platform claude` (or copy `.claude/skills/arxivisual` to `~/.claude/skills/` and
`.claude/agents/arxiv-*.md` to `~/.claude/agents/`). Other agents (Codex, Gemini CLI, Copilot, Cursor, Windsurf,
OpenCode): `python install.py --list`, then `python install.py --platform <names>`.

Output lands in `output/<id>/<lang>/` (for a PDF, `<id>` comes from the file name, or `--id`; the PDF is copied to `output/<id>/paper.pdf`) (`index.html`, `videos/`, `scenes/`, `plans/`).

## License

Apache License 2.0, see [LICENSE](LICENSE). Generated videos and pages are AI-written; check them before you rely on them.

---

## العربية

**arXivisual لـ Claude Code** يحوّل أي ورقة بحثية من arXiv، أو ملف PDF ترفعه بنفسك (بحث أو رسالة ماجستير/دكتوراه أو تقرير أكاديمي)، إلى صفحة قراءة مع **شروحات متحركة مُعلَّق عليها صوتيًا** باللغة العربية (من اليمين إلى اليسار) أو التركية أو الإنجليزية. يعمل كـ **مهارة (Skill)** مع **خمسة وكلاء فرعيين** داخل Claude Code، ولا يحتاج إلى مفتاح API إضافي.

```
/arxivisual 1706.03762 --lang ar
/arxivisual "D:/papers/thesis.pdf" --lang ar
```

- ملفات PDF: يكفي تمرير مسار الملف أو رابطه. يتعرّف على الفصول ("الفصل الثاني"، "Chapter 2"، "2. BÖLÜM") والأقسام المرقّمة، ويحذف الفهرس والإهداء والمراجع، ويأخذ المستخلص ملخصًا. يدعم المستندات المكتوبة بالعربية أو التركية أو الإنجليزية. ملفات PDF الممسوحة ضوئيًا تحتاج إلى التعرّف الضوئي على الحروف (OCR) أولًا.
- يُنشئ فيديو لكل قسم من أقسام الورقة افتراضيًا؛ `--max-videos 3` لأفضل 3 مفاهيم فقط، و`--sections S3,S4` لأقسام محددة.
- النصوص العربية داخل الفيديو تُرسم عبر `ltext()` بحروف متصلة واتجاه صحيح، والمعادلات تبقى بصيغة LaTeX.
- التعليق الصوتي بأصوات Microsoft Edge المجانية (`ar-SA-HamedNeural` افتراضيًا).
- لصوت أكثر طبيعية: `--tts gemini` يستخدم Gemini TTS من Google AI Studio. أنشئ مفتاحًا من https://aistudio.google.com/apikey وضعه بنفسك في المتغير `GEMINI_API_KEY`، واختر الصوت بـ `--voice Kore` (الافتراضي `Charon`). بدون المفتاح يرجع المشروع إلى edge-tts.
- صفحة القراءة باتجاه RTL، مع ملخص مترجم لكل قسم والنص الإنجليزي الأصلي قابلًا للطي.

خطوات التثبيت موضحة في قسم **Setup** أعلاه (Python 3.10-3.13 وFFmpeg وLaTeX).

## Türkçe

**Claude Code için arXivisual**, herhangi bir arXiv makalesini veya kendi PDF dosyanızı (makale, tez, akademik rapor) **seslendirmeli animasyonlu açıklamalar** içeren bir okuma sayfasına dönüştürür. Türkçe, Arapça ve İngilizce desteklenir. Claude Code içinde bir **beceri (skill)** ve **beş alt ajan** olarak çalışır ve ek bir API anahtarı gerektirmez.

```
/arxivisual 1706.03762 --lang tr
/arxivisual "D:/tezler/tez.pdf" --lang tr
```

- PDF dosyaları: dosya yolunu veya bağlantısını vermeniz yeterli. Bölümleri ("2. BÖLÜM", "Chapter 2", "الفصل الثاني") ve numaralı başlıkları bulur; içindekiler, teşekkür ve kaynaklar sayfalarını atlar, ÖZET kısmını özet olarak alır. Taranmış PDF'ler için önce OCR gerekir.
- Varsayılan olarak makalenin her bölümü için bir video üretir; yalnızca en iyi 3 kavram için `--max-videos 3`, belirli bölümler için `--sections S3,S4`.
- Ekrandaki Türkçe metinler `ltext()` ile doğru yazı tipinde çizilir (ğ, ş, ı, İ). Formüller LaTeX olarak kalır.
- Seslendirme ücretsiz Microsoft Edge sesleriyle yapılır (varsayılan `tr-TR-AhmetNeural`).
- Daha doğal ses için `--tts gemini`: Google AI Studio'nun Gemini TTS'i. https://aistudio.google.com/apikey adresinden bir anahtar alıp `GEMINI_API_KEY` ortam değişkenine kendiniz yazın; ses `--voice Kore` ile seçilir (varsayılan `Charon`). Anahtar yoksa edge-tts kullanılır.
- Okuma sayfası her bölüm için Türkçe bir özet sunar. İngilizce orijinal metin açılır bir bölümde durur.

Kurulum adımları yukarıdaki **Setup** bölümündedir.

---
AI-generated explanations can contain mistakes. Always check the original paper.
