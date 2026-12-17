# Studyvisual kullanım kılavuzu

Bu kılavuz kurulumu, komutları, çalışma akışlarını, sorun gidermeyi ve sınırlamaları bir arada anlatır. Ayrıntılı teknik belgeler (mimari, ajanlar, şemalar, dosya biçimleri) İngilizce olarak `docs/en/` altındadır.

## 1. Kurulum
| Gereksinim | Amaç |
|---|---|
| Python 3.10+ ve `pymupdf` | zorunlu: PDF okuma, PNG/PDF dışa aktarma |
| `python-docx` (isteğe bağlı) | DOCX dosyalarını (tablolar) daha iyi okur; yoksa yerleşik okuyucu kullanılır |
| `genanki` (isteğe bağlı) | Anki `.apkg` dosyası; yoksa Anki'ye aktarılabilen metin dosyası yazılır |
| Tesseract + `tur`, `ara`, `eng` (isteğe bağlı) | taranmış sayfalar ve görseller için OCR |
| LibreOffice (isteğe bağlı) | `.doc`, `.rtf`, `.ppt`, `.xls`, sayfalı ODT/ODP, Keynote, Pages, Numbers, Visio |
| FFmpeg veya `faster-whisper` (isteğe bağlı) | ders kayıtları: videodaki altyazı ya da sesin yerel deşifresi |
| Python 3.10-3.13, Manim, FFmpeg, LaTeX | yalnızca videolar (`visual` modu) |

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install pymupdf python-docx genanki
.venv\Scripts\python .claude\skills\studyvisual\scripts\sv.py doctor
```
`doctor` komutu neyin kurulu olduğunu, neyin eksik olduğunu ve nasıl kurulacağını gösterir.

## 2. Claude Code içinde kullanım
```
/studyvisual <dosyalar veya klasörler> [--lang tr|en|ar|ckb|kmr] [--mode ...] [--export ...]
```
| Seçenek | Değerler |
|---|---|
| `--lang` | `tr`, `en`, `ar`, `ckb` (Sorani Kürtçesi), `kmr` (Kurmanci Kürtçesi) |
| `--mode` | `quick` (hızlı tekrar), `full` (video hariç hepsi), `exam` (sınava hazırlık), `flashcards`, `recall` (kart + soru), `mindmap`, `visual` (videolar), `revision` (zayıf konular), `summary`. Virgülle birleştirilebilir. |
| `--export` | `html`, `md`, `csv`, `anki`, `pdf`, `mindmap` |
| `--as` | dosya türünü elle belirleme: `"vize.pdf=PAST_EXAM"` |
| `--progress` | çalışma sayfasından dışa aktarılan ilerleme dosyası (`revision` modu için) |
| `--paper` | arXiv makalesi veya araştırma PDF'i → eski arXivisual hattı |

Studyvisual dosyaları, klasörleri ve arşivleri birlikte okur; biçimlerin tam listesi `docs/en/FORMATS.md` dosyasındadır. Yanlış veya eksik uzantı, dosyanın içeriğinden anlaşılır.

Kaynak türleri: `LECTURE` ders, `PROFESSOR_NOTES` hoca notları, `TEXTBOOK` ders kitabı, `ACADEMIC_REFERENCE` akademik kaynak, `PAST_EXAM` geçmiş sınav, `SUPPLEMENTARY_MATERIAL` ek materyal.
Varsayılan öncelik: hocanın anlattıkları (ders ve notlar) önce, sonra ders kitabı, sonra kaynaklar. Çelişki olduğunda iki görüş birlikte gösterilir.

## 3. Sık kullanılan akışlar
- **Bir dersin tam paketi:** tüm dosyaları bir klasöre koyun: `/studyvisual "D:/dersler/BLM201/" --lang tr`. Claude dosyaları ve türlerini bir tabloda gösterir; gerekirse türü düzeltin.
- **Sınava hazırlık:** geçmiş sınavları ekleyip `--mode exam` kullanın. **Deneme sınavları** sekmesinde **Sınav simülasyonu (süreli)** bulunur. «Sınav kalıbı» soruları yalnızca verdiğiniz sınavların biçimini izler; ne sorulacağını tahmin etmez. Geçmiş sınav yoksa bu tür soru yazılmaz.
- **Anki'ye kartlar:** `--mode flashcards --export anki`, ardından `flashcards/flashcards-anki.txt` dosyasını Anki'de içe aktarın (Dosya → İçe Aktar). Ya da sayfada çalışın: **Bilgi kartları → Şimdi çalış** (Boşluk kartı çevirir, 1-4 değerlendirir).
- **Sonuçlarınıza göre tekrar:** **İlerleme** sekmesinde **İlerlemeyi dışa aktar**, sonra `/studyvisual output/blm201 --mode revision --progress progress-blm201.json`. En az 3 denemede başarı %60'ın altındaysa konu «zayıf» sayılır.
- **Dil ekleme:** `/studyvisual output/blm201 --lang tr`, kimlikleri ve alıntıları koruyarak Türkçe kopyalar (`*.tr.json`) yazar ve `study.tr.html` oluşturur.

## 4. Çalışma sayfası
Sunucu gerektirmeyen tek bir HTML dosyası. Sekmeler: Genel bakış, Kaynaklar, Özet, Açıklamalar, Zihin haritası, Formüller ve kod, Deneme sınavları, Bilgi kartları, Tekrar planı, İlerleme.
- Her paragrafta kaynak rozeti («s. 2» gibi) ya da «YZ açıklaması» etiketi bulunur.
- Arama, açık/koyu tema ve dil değiştirme.
- İlerleme tarayıcıda saklanır; düzenli olarak dışa aktarın, başka bir tarayıcıda içe aktarabilirsiniz.

## 5. Sorun giderme
| Sorun | Çözüm |
|---|---|
| PDF için «OCR gerekli» | dosya taranmış: Türkçe veriyle Tesseract kurun ya da metin içeren bir PDF verin |
| `.doc`, `.ppt`, `.xls` için «LibreOffice gerekli» | ücretsiz LibreOffice'i kurun ya da dosyayı PDF olarak dışa aktarın |
| «ses/video için deşifre gerekli» | kaydın yanına altyazı dosyası (`.srt`/`.vtt`) koyun ya da `faster-whisper` kurun |
| `.7z` veya `.rar` atlandı | önce arşivi açın, sonra klasörü verin |
| Dosya yanlış sınıflandırıldı | `sv.py reclassify <course> --as "file.pdf=TEXTBOOK"` (seçim hatırlanır) |
| «Alıntı bulunamadı» | alıntı başka sözcüklerle yazılmış ya da başka dosyadan; ajan onarım turunda düzeltir |
| Formüller `$...$` olarak görünüyor | KaTeX internetten yüklenemedi; bir kez bağlanın ya da LaTeX'i okuyun |
| `flashcards.apkg` yok | `genanki` kurun ya da metin dosyasını içe aktarın |
| İlerleme kayboldu | tarayıcı verileri silindi veya tarayıcı değişti; son dışa aktardığınız dosyayı içe aktarın |
| Windows konsolunda karakterler bozuk | betikler UTF-8 yazar; eski konsollarda `chcp 65001` çalıştırın |

## 6. Sınırlamalar
- OCR, `.apkg` dışa aktarımı ve videolar geliştirme ortamında test edilmedi (gerekli programlar kurulu değildi); diğer işlevler otomatik testlerle doğrulandı.
- Sınıflandırma kurallara dayalı bir tahmindir; düşük güvenli sonuçlar onayınıza sunulur.
- DOCX dosyalarında sabit sayfa yoktur; sayfa yerine «paragraf bloğu» gösterilir.
- Yaklaşık alıntı eşleştirme küçük farkları kabul eder ama alıntının fikri desteklediğini kanıtlamaz; bunu kalite ajanı denetler.
- PDF dışa aktarımında formüller LaTeX olarak görünür.
- İlerleme yalnızca tarayıcıda saklanır; eşitleme yoktur (dışa/içe aktarmayı kullanın).
