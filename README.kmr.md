# Studyvisual 1.0 ji bo Claude Code

[English](README.md) · [العربية](README.ar.md) · [Türkçe](README.tr.md) · [کوردی (سۆرانی)](README.ckb.md)

**Studyvisual** materyalên qursa te (slayt û PDFên wanan, notên mamoste, beşên pirtûkê, çavkanî, azmûnên berê) dike **pakêteke xwendinê ya bi çavkanî ku bê înternetê dixebite**: kurte, ravekirin di sê astan de, nexşeyên ramanê, testên pratîkê bi mifteya bersivan, kartên fêrbûnê bi dubarekirina navber, rûpela formulan, analîza fêrbûnê û rûpeleke xwendinê ya înteraktîf.
Bi kurdiya kurmancî, kurdiya soranî (ji rastê ber bi çepê), erebî, tirkî û îngilîzî dixebite, di nav [Claude Code](https://claude.com/claude-code) de wek skill bi neh ajanên alîkar. Mifteya API, databank an xizmeta ewrê ne pêwîst e.

**Her agahî nîşanî rûpelekê dide** ji pelekê ku te daye, an jî wek "ravekirina zekaya çêkirî" tê nîşankirin. Kontrolker her beşa jêgirtî di rûpela nîşandayî de kontrol dike berî ku bigihîje rûpela xwendinê, û ya ku nayê dîtin jê dibe.

```
/studyvisual "D:/courses/CS201/" --lang kmr
/studyvisual lectures/ textbook_ch2.pdf midterm_2024.pdf --mode exam --lang kmr
/studyvisual week3_slides.pptx notes.docx --mode flashcards,mindmap --export anki,md --lang kmr
```

## Tu çi distînî
- **Çavkanî:** hema her pelê ku qursek pê tê: PDF, Word, PowerPoint, Excel, OpenDocument, CSV, nivîs û Markdown û LaTeX, rûpelên webê, e-name, e-pirtûk, kod, deftera Jupyter, binnivîs (.srt/.vtt), wêne (bi OCR), arşîvên ZIP/TAR; bi LibreOffice re her wiha .doc/.ppt/.xls, Keynote û Pages. Her pel tê dabeşkirin: wane, notên mamoste, pirtûka dersê, çavkaniya akademîk, azmûna berê, materyala alîkar; tu dikarî dabeşkirinê rast bikî.
- **Berhevkirina çavkaniyan:** dema du çavkanî pênaseyên cuda didin, **her du li kêleka hev bi çavkaniya xwe tên nîşandan**, qet tevlihev nabin.
- **Kurte û ravekirin:** dubarekirina bilez, berfireh, ji bo azmûnê (tenê li ser bingeha azmûnên berê yên ku te dane, bê pêşbînî); ravekirin ji bo destpêk / navîn / pêşketî, û têgîna orîjînal dimîne: "rêzkirina tevlihevkirinê (merge sort)".
- **Test û kart:** deh cureyên pirsan, çar astên zehmetiyê, **simulasyona azmûnê bi dem**; kartên fêrbûnê bi plankirina FSRS di rûpelê de, derxistin bo CSV û Anki.
- **Pêşketin:** rastbûn ji bo her mijarê, mijarên qels, pêşniyar; îdiaya "serdestiya" tevahî ya mijarê nake.

## Sazkirin
Wek plugin di Claude Code de:
```
/plugin marketplace add AAB20/arxivisual-skill
/plugin install studyvisual@studyvisual
```
Paşê Python 3.10 an nûtir bi PyMuPDF:
```powershell
py -3.12 -m pip install pymupdf python-docx
```
Bijarte: LibreOffice ji bo pelên kevn ên Office, û Tesseract bi daneyên ziman ên `kmr` ji bo rûpelên şehkirî. Encam di `output/<course-id>/` de tên tomarkirin; `study.html` veke.

## Sazkirin ji bo amûrên din ên zekaya çêkirî
Jêhatî bi formata vekirî ya Agent Skills e, loma bi Claude Code, OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor, Windsurf û OpenCode re dixebite. Depoyê klon bike û sazkerê bixebitîne:
```
python install.py --list
python install.py --platform codex,gemini,copilot,cursor,windsurf,opencode
```
Di Codex û OpenCode de ajanên alîkar jî têne sazkirin; di amûrên din de jêhatî her gavê bi xwe dike, bi heman kontrol û çavkaniyan. Tenê di Claude Code û OpenCode de hatiye ceribandin. Hûrgilî: [README.md](README.md).

## Sînor
- Vîdyoyên ravekirinê (`--mode visual`) bi kurdî jî tên çêkirin (`sv.py video`, ffmpeg divê), bi binnivîs; dengê kurmancî tenê bi espeak-ng heye (`--narration system`). Motora Manim niha di nav skill de ye û bi her pênc zimanan dixebite (bi binnivîs, dengê kurdî tune ye). Herwiha vîdyo rasterast ji kurte, kart, pirs, formul û nexşeya hişî tên çêkirin (`sv.py video --from all`). Hemû vîdyo bi heman awayî ne: paşxaneya reş, qutiyên rengîn û tîrên ku bi ravekirinê re ava dibin.
- Dema ku kurmancî bi tîpên erebî hatibe nivîsandin, Studyvisual wê wek soranî an erebî dibîne; tîpên latînî (Hawar) bi kar bîne.

## Nepenîtî
Pelên te li ser komputera te dimînin û tiştek nayê barkirin. Pêşketina te tenê di geroka te de tê tomarkirin.

## Lîsans
Apache 2.0. Naverok ji çavkaniyên te bi zekaya çêkirî hatiye çêkirin û dibe ku şaşî tê de hebin; berî ku pişta xwe bidî, rûpelên nîşandayî kontrol bike.
