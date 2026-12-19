# Claude Code için Studyvisual 1.0

[English](README.md) · [العربية](README.ar.md) · [کوردی](README.ckb.md) · [Kurdî](README.kmr.md)

**Studyvisual**, ders materyallerinizi (ders slaytları ve PDF'leri, hocanın notları, ders kitabı bölümleri, kaynaklar, geçmiş sınavlar) **kaynak gösterilmiş, çevrimdışı çalışan bir çalışma paketine** dönüştürür: özetler, üç seviyeli açıklamalar, zihin haritaları, cevap anahtarlı deneme sınavları, aralıklı tekrarlı bilgi kartları, formül sayfası, öğrenme analizi ve tek bir etkileşimli çalışma sayfası.
Türkçe, İngilizce, Arapça (sağdan sola) ve Kürtçe (Sorani ve Kurmanci) destekler. [Claude Code](https://claude.com/claude-code) içinde bir beceri (skill) ve dokuz alt ajan olarak çalışır; ek API anahtarı, veritabanı veya bulut hizmeti gerekmez.

**Her bilgi, verdiğiniz bir dosyanın bir sayfasına dayanır** ya da «YZ açıklaması» olarak işaretlenir. Doğrulayıcı, her alıntıyı belirtilen sayfada arar; bulamadığını çalışma sayfasından çıkarır.

```
/studyvisual "D:/dersler/BLM201/" --lang tr
/studyvisual dersler/ kitap_bolum2.pdf vize_2024.pdf --mode exam --lang tr
/studyvisual hafta3.pptx notlar.docx --mode flashcards,mindmap --export anki,md --lang tr
/studyvisual output/blm201 --mode revision --progress progress-blm201.json
/studyvisual --paper 1706.03762 --lang tr        # orijinal arXivisual video hattı
```

## Neler üretir
- **Kaynaklar:** bir dersin gelebileceği neredeyse her dosya: PDF, Word, PowerPoint, Excel, OpenDocument, CSV, metin/Markdown/LaTeX, web sayfaları, e-postalar, e-kitaplar, kaynak kodlar, Jupyter defterleri, altyazılar (.srt/.vtt), görseller (OCR), ZIP/TAR arşivleri; LibreOffice ile ayrıca .doc/.ppt/.xls, Keynote, Pages ve daha fazlası; videolar gömülü altyazıları veya yerel deşifre ile. Her dosya sınıflandırılır: ders, hoca notları, ders kitabı, akademik kaynak, geçmiş sınav, ek materyal; sınıflandırmayı değiştirebilirsiniz.
- **Kaynak karşılaştırması:** ortak terimler, kapsam, tekrarlar, formüller, kodlar, eksikler (derste anlatılıp kitapta olmayan ve tersi). Çelişen tanımlar **kaynaklarıyla birlikte yan yana gösterilir**, asla birleştirilmez.
- **Özetler:** hızlı tekrar, kapsamlı, sınav odaklı (yalnızca verdiğiniz geçmiş sınavlara dayanır, tahmin içermez), bölüm bazında, tanımlar, karşılaştırmalar, örnekler, yaygın yanılgılar.
- **Açıklamalar:** zor kavramlar için başlangıç / orta / ileri seviye; özgün terim korunur: «birleştirmeli sıralama (merge sort)».
- **Zihin haritası:** sayfada etkileşimli, ayrıca SVG, PNG ve Mermaid.
- **Sınavlar:** 10 soru türü, 4 zorluk seviyesi, anında geri bildirim ya da **Sınav simülasyonu (süreli)**, ayrı cevap anahtarı.
- **Bilgi kartları:** 6 biçim, tekrarsız, sayfa içinde FSRS planlaması, CSV ve Anki dışa aktarımı.
- **Formüller ve kod:** LaTeX ve sembol açıklamaları; bozuk formüller «hasarlı» olarak işaretlenir, tahmin edilmez.
- **İlerleme:** konu bazında başarı, zayıf konular (en az 3 denemeden sonra), öneriler; «konuyu tamamen öğrendiniz» gibi iddialarda bulunmaz.

## Kurulum
Python 3.10 veya üstü ve PyMuPDF yeterlidir:
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install pymupdf python-docx
.venv\Scripts\python .claude\skills\studyvisual\scripts\sv.py doctor
```
İsteğe bağlı: eski Office, Apple ve OpenDocument dosyaları için LibreOffice, `.apkg` için `genanki`, taranmış sayfalar için Türkçe ve Arapça dil verisiyle Tesseract, açıklama videoları (`--mode visual`) için ffmpeg: `sv.py video` bunları çevrimdışı yapar, ekranda altyazı ve kaynak sayfalarıyla; bilgisayarın sesleriyle seslendirme `--narration system` ile; videolar doğrudan özetlerden, kartlardan, sorulardan, formüllerden ve zihin haritasından da yapılabilir (`sv.py video --from all`); tüm videolar aynı görünümde: siyah arka plan, anlatımla birlikte beliren renkli kutular ve oklar; Manim kuruluysa animasyonlu (varsayılan `--engine auto`), değilse aynı görünümde slaytlar. Ayrıntılar [kullanım kılavuzunda](docs/tr/GUIDE.md).

Bu klasörü Claude Code'da açın ve `/studyvisual` ardından dosyaları yazın. Çıktılar `output/<course-id>/` altına yazılır; `study.tr.html` dosyasını (ders dili Türkçe ise `study.html`) açın.

## Diğer yapay zekâ ajanlarına kurulum
Beceri açık Agent Skills biçimindedir; Claude Code, OpenAI Codex, Gemini CLI, GitHub Copilot, Cursor, Windsurf ve OpenCode ile çalışır. Depoyu klonlayın ve kurucuyu çalıştırın:
```
python install.py --list
python install.py --platform codex,gemini,copilot,cursor,windsurf,opencode
```
Codex ve OpenCode'da alt ajanlar da kurulur; alt ajanı olmayan araçlarda beceri her adımı kendisi yapar (doğrulama ve kaynak gösterme aynıdır). Yalnızca Claude Code ve OpenCode'da denendi. Ayrıntılar: [README.md](README.md).

## Gizlilik
Dosyalarınız bilgisayarınızda kalır, hiçbir şey yüklenmez. Çalışma sayfası yalnızca formülleri göstermek için KaTeX'i internetten yükler (yoksa formüller LaTeX olarak görünür). İlerlemeniz tarayıcıda saklanır; **İlerleme** sekmesinden dışa/içe aktarabilir ve sıfırlayabilirsiniz.

## Lisans
Apache 2.0. İçerik kaynaklarınızdan yapay zekâ ile üretilir ve hata içerebilir; güvenmeden önce belirtilen sayfaları kontrol edin.
