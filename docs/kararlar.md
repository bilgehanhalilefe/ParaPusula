# Mühendislik kararları

Her karar için: **ne seçildi**, **alternatifler** ve **gerekçe**. Belirsiz
kalan noktalarda kendi verdiğim kararlar da burada, gerekçeleriyle birlikte.

---

## 1. Depolama: JSON dosyası mı, SQLite mı?

**Karar:** Tek bir JSON dosyası (`data/parapusula.json`) ve ayrı bir TÜFE dosyası.

**Alternatifler:** SQLite, CSV dosyaları, bir sunucu veritabanı (PostgreSQL).

**Gerekçe:**
- Tek kullanıcılı, yerel bir uygulama. Bir öğrencinin yıllık işlem sayısı
  birkaç bin. 24 aylık demo (yaklaşık 1.500 işlem) 0,65 MB tutuyor ve
  milisaniyeler içinde okunuyor; bu veriyle en yavaş sayfa (Analiz) 1 saniyenin
  altında açılıyor.
- JSON insan tarafından okunabilir. Kullanıcı verisini indirip açabilir,
  yedeğini alabilir, başka bir bilgisayara taşıyabilir. Hoca da sunumda
  dosyayı açıp gösterebilir.
- Kurulum gerektirmez; Windows, macOS ve Linux'ta aynı şekilde çalışır.
- Bütün veri zaten belleğe alınıp pandas ile analiz ediliyor. SQL sorgularının
  sunacağı bir avantaj yok.
- **Geçiş kolay:** Servisler `Repository` arayüzüne bağımlı. SQLite'a geçmek
  için yalnızca `SqliteRepository` yazmak yeter; servis ve arayüz kodu değişmez.

**Bedeli:** Her kayıtta dosyanın tamamı yeniden yazılır. On binlerce işlemde
bu yavaşlar; o noktada SQLite'a geçilmeli (bkz. gelecek çalışmalar).

## 2. Para: neden `float` değil de kuruş olarak `int`?

**Karar:** Bütün tutarlar kuruş cinsinden tam sayı (`int`) olarak saklanır.
Bölme ve oran gerektiren hesaplar `Decimal` ile yapılır ve sonuç
`ROUND_HALF_UP` ile kuruşa yuvarlanır. pandas içinde de tutarlar `int64`'tür.
TL'ye çevirme yalnızca gösterimde yapılır.

**Alternatifler:** `float`, her yerde `Decimal`, TL cinsinden `Decimal` string.

**Gerekçe:**
- `float` ikili tabanda çalışır: `0.1 + 0.2 == 0.30000000000000004`. Para
  hesabında bu küçük hatalar toplandıkça kuruş farkları oluşur.
- Tam sayı toplamı hiçbir zaman hata yapmaz ve JSON'da doğal olarak saklanır.
- `Decimal` yalnızca bölmenin olduğu yerlerde (oran, ortalama, tahmin)
  kullanılır. Böylece hem doğru hem okunaklı kalır.
- Grafik kütüphanesi (plotly) sayı ister. `to_display_float()` yalnızca
  çizim için kullanılır; ekranda görünen tutar metni her zaman
  `format_amount()` ile kuruştan üretilir.

## 3. Atomik yazma ve yedekler

**Karar:** Dosya önce aynı klasörde geçici bir dosyaya yazılır, `flush` ve
`fsync` yapılır, sonra `os.replace` ile asıl dosyanın yerine konur. Her
kayıttan önce mevcut dosyanın zaman damgalı yedeği alınır (son 10 yedek tutulur).

**Alternatifler:** Doğrudan `open(..., "w")` ile yazmak; yalnızca yedek almak.

**Gerekçe:**
- Doğrudan yazma sırasında program çökerse ya da elektrik kesilirse dosya
  yarım kalır ve bütün veri kaybolur.
- `os.replace` işletim sisteminde atomiktir: dosya ya tamamen eskisidir ya
  tamamen yenisi. Arada bir durum yoktur.
- Geçici dosya aynı klasördedir; böylece `os.replace` farklı diskler arasında
  kopyalamaya dönüşmez.
- Dosya yine de bozulursa (ör. elle düzenlenip hatalı kaydedilirse) uygulama
  bozuk dosyayı silmez. Onu `parapusula.bozuk-<zaman>.json` olarak saklar,
  en yeni geçerli yedeği yükler ve kullanıcıyı uyarır.

## 4. Arayüz: Streamlit

**Karar:** Streamlit + plotly.

**Alternatifler:** Flask/Django + HTML, PyQt/Tkinter masaüstü, React + API.

**Gerekçe:**
- Tek dilde (Python) ve kısa sürede veri odaklı, etkileşimli bir arayüz.
- Formlar, tablolar, sekmeler ve grafikler hazır geliyor; zaman çekirdek
  mantığa ve testlere harcanabildi.
- Uygulama tarayıcıda açılıyor ama yerel çalışıyor; veri dışarı çıkmıyor.

**Bedeli ve önlemler:** Streamlit her etkileşimde betiği baştan çalıştırır.
Servisler `st.session_state` içinde bir kez kurulur. Çekirdek paket Streamlit'e
bağımlı değildir, yani arayüz ileride değiştirilebilir.

## 5. Öneri motoru: kural tabanlı mı, makine öğrenmesi mi?

**Karar:** Kural tabanlı (15 kural, Strategy + Registry).

**Alternatifler:** Sınıflandırma ya da kümeleme modelleri, bir dil modeli.

**Gerekçe:**
- **Veri yok:** Tek bir öğrencinin birkaç aylık verisiyle güvenilir bir model
  eğitilemez; etiketli eğitim verisi de yok.
- **Açıklanabilirlik:** Her öneri "çünkü X kategorisinde harcama %35 arttı"
  diyebiliyor. Kullanıcı nedenini görünce öneriye güvenir. Hoca da kuralı
  koddan okuyup doğrulayabilir.
- **Test edilebilirlik:** Her kural için "tetiklenir" ve "tetiklenmez"
  durumları birim testiyle kanıtlandı.
- **Gizlilik:** Veri dışarıdaki bir servise gönderilmez.
- Yeni kural eklemek tek bir sınıf yazmaktan ibarettir (bkz. `kod_turu.md`).

## 6. Olağandışı harcama: neden robust z-skoru?

**Karar:** İşlem düzeyinde medyan ve MAD ile robust z-skoru
(`z = 0,6745 × (x − medyan) / MAD`, eşik 3,5). MAD sıfırsa IQR yöntemi.

**Alternatifler:** Klasik z-skoru (ortalama ve standart sapma), sabit TL eşiği,
yüzdelik dilim.

**Gerekçe:**
- Harcama verisi sağa çarpıktır: çok sayıda küçük, az sayıda büyük harcama.
- Klasik z-skorunda ortalama ve standart sapma, yakalamak istediğimiz aykırı
  değerin kendisinden etkilenir. Örneğin 12.500 ₺'lik bir harcama ortalamayı
  ve standart sapmayı şişirir ve kendini "normal" gösterebilir (maskeleme).
- Medyan ve MAD, verinin yarısı bozulsa bile değişmez (kırılma noktası %50).
- 0,6745 katsayısı, normal dağılımda MAD'i standart sapmaya ölçekler. 3,5
  eşiği Iglewicz ve Hoaglin'in önerdiği değerdir.
- Geçmiş, değerlendirilen işlemden **önceki** işlemlerdir. Böylece bir işlem
  kendi geçmişinin parçası olmaz ve sonradan gelen verilerle geçmiş
  değerlendirmeler değişmez.

### 6a. Ek karar: pratik anlamlılık şartı (tutar ≥ 1,5 × medyan)

Uçtan uca denemede, verinin ilk aylarında (8-10 geçmiş işlem varken) MAD
tesadüfen çok küçük çıkabildi. Bu durumda robust z-skoru, medyanı 289 ₺ olan
bir kategoride 384 ₺'lik İstanbulkart dolumunu "olağandışı" buldu.
Simülasyonda 8 örnekle yanlış alarm oranı yaklaşık %2 çıktı ve bu oran
dağılımın türünden bağımsızdı.

İstatistiksel anlamlılık, pratik anlamlılık demek değildir. Bu yüzden ikinci
bir şart eklendi: tutar kategori medyanının en az **1,5 katı** olmalı
(`config.ANOMALY_MIN_RATIO_TO_MEDIAN`). Eşik göreli olduğu için enflasyonla
eskimez. Yerleştirilen bütün demo anomalileri (medyanın 6-50 katı) yine
yakalanıyor. Spesifikasyondaki "en az 8 örnek" ve "3,5 eşiği" değiştirilmedi.

## 7. Sabit TL eşikleri yerine göreli eşikler

**Karar:** Bütün eşikler oransal: "artış ≥ %25 ve artış tutarı ≥ aylık
giderin %3'ü", "küçük harcama = aylık gelirin %1'inden az", "sabit gider
yükü ≥ ortalama gelirin %30'u" gibi. Hepsi `config.py`'de.

**Gerekçe:** "100 ₺'den fazla artış" gibi sabit bir eşik, yüksek enflasyonda
birkaç ay içinde anlamını yitirir. Ayrıca geliri 10.000 ₺ olan ile 40.000 ₺
olan öğrenci için aynı tutar aynı anlama gelmez. İkinci şart (tutar şartı)
küçük kategorilerde gürültüyü önler: 20 ₺'den 30 ₺'ye çıkan bir harcama %50
artmıştır ama önemsizdir.

## 8. Yarım kalan ayın karşılaştırılması: "geçen ayın aynı dönemi"

**Karar:** İçinde bulunulan ay, geçen ayın tamamıyla değil, geçen ayın ilk
N günüyle karşılaştırılır (N = bugünün ayın kaçıncı günü olduğu). Kategori
artış/azalış kuralları ve paneldeki özet kartları bu şekilde çalışır.

**Gerekçe:** Ayın 10'unda bu ayın gideri doğal olarak geçen ayın tamamından
azdır. Tam ayla karşılaştırmak her ay başında sahte "harcama %60 azaldı"
mesajları üretir. Tasarruf oranı kuralı ise bu ay için ay sonu **tahminini**
kullanır. Enflasyon karşılaştırması yalnızca **tamamlanmış** aylarla yapılır.

Net tutar karşılaştırmasında yüzde yerine tutar farkı gösterilir. Net, eksiden
artıya geçebildiği için yüzde değişim anlamsız sonuçlar verir (ör. "-%198").

## 9. Bütçe devralma

**Karar:** Bir ay için bütçe kaydedilmemişse, bütçesi olan en son önceki ayın
limitleri geçerlidir. Kaydedildiği anda o aya özel bütçe oluşur.

**Gerekçe:** Öğrencinin her ay bütçeyi yeniden girmesi gerekmez. Değişiklik
yapınca da yalnızca o aydan itibaren geçerli olur; geçmiş aylar bozulmaz.

## 10. Düzenli işlemler: tekrarsız (idempotent) üretim

**Karar:** Her kural `last_generated` tarihini tutar. Üretim yalnızca o
tarihten sonrasını kapsar ve ayrıca aynı (kural, tarih) çifti için işlem
zaten var mı diye bakar. Ayın 31'i gibi günler kısa aylarda ayın son gününe kayar.

**Gerekçe:** Uygulama günde birkaç kez açılabilir; her açılışta aynı kira
ödemesinin tekrar yazılmaması gerekir.

**Belirsiz noktalar için verdiğim kararlar:**
- Haftalık kurallarda `day` alanı ISO hafta günüdür (1 = Pazartesi, 7 = Pazar).
  Aylık ve yıllık kurallarda ayın günüdür. Yıllık kurallarda ay, başlangıç
  tarihinin ayıdır.
- Spesifikasyonda olmayan bir `payment_method` alanı eklendi. Böylece
  otomatik üretilen işlemlerin ödeme yöntemi doğru olur (kira havale,
  abonelik kredi kartı).
- Kural silinince daha önce üretilmiş işlemler silinmez, yalnızca kuralla
  bağlantıları kalkar. Geçmiş harcama gerçekten olmuştur.

## 11. Mükerrer kontrolü: "tekrar sırası"

**Karar:** `import_hash = sha256(tarih | tutar | normalize açıklama | tekrar sırası)`.

**Gerekçe:** Yalnızca (tarih, tutar, açıklama) kullanılsaydı, aynı gün aynı
tutarda iki otobüs bileti tek işlem sanılırdı. Tekrar sırası (0, 1, 2…) iki
gerçek işlemi ayırır. Aynı dosya tekrar yüklendiğinde ise sıra aynı çıkacağı
için bütün satırlar atlanır. Kaydetme anında kontrol bir kez daha yapılır
(önizleme ile kaydetme arasında aynı dosya başka sekmede eklenmiş olabilir).

## 12. Kategoriler: silme yerine arşivleme

**Karar:** İşlemi olan kategori silinemez; önce işlemleri başka kategoriye
taşınmalı ya da kategori arşivlenmeli. Arşivlenmiş kategori yeni işlemde
seçilemez ama geçmiş işlemlerde görünür. "Diğer" kategorileri korunur.

**Gerekçe:** Silme, geçmiş işlemleri sahipsiz bırakır ve analizleri bozar.
İçe aktarmada eşleşmeyen satırlar için "Diğer" kategorileri her zaman gereklidir.

## 13. Hedef katkıları işlem değildir

**Karar:** Hedefe katkı, işlem listesine gider olarak yazılmaz; hedefin
içindeki `contributions` listesinde tutulur.

**Gerekçe:** Para hesaptan çıkmaz, yalnızca bir amaca ayrılır. Katkıyı gider
saymak giderleri şişirir, tasarruf oranını düşük gösterir ve "harcama arttı"
gibi yanlış öneriler doğurur.

## 14. Zaman bağımlılığı: enjekte edilen saat

**Karar:** "Bugün" bilgisi servislere bir `Clock` fonksiyonu olarak verilir
(`build_services(repo, clock=...)`).

**Gerekçe:** Tahmin, düzenli işlem ve hedef hesapları tarihe bağlıdır.
Testlerde sabit bir gün (`2026-06-20`) verilerek sonuçlar her gün aynı çıkar.

## 15. Türkçe biçimlendirme: `locale` yerine kendi fonksiyonlarımız

**Karar:** `format_amount`, `parse_amount`, `format_date`, `turkish_lower`
elle yazıldı.

**Gerekçe:** `locale` modülü işletim sistemine göre farklı davranır ve
Windows'ta `tr_TR` her zaman yüklü değildir. Python'un `lower()` fonksiyonu
Türkçede hatalıdır: `"I".lower()` → `"i"` (doğrusu `"ı"`), `"İ".lower()` →
`"i̇"` (noktalı garip karakter). Önce İ→i ve I→ı dönüşümü yapılır, eşleştirmede
ayrıca ı→i, ş→s, ğ→g, ü→u, ö→o, ç→c uygulanır.

## 16. Ekstre okuma ayrıntıları

- **Kodlama:** Önce UTF-8 (BOM'lu ya da BOM'suz) denenir. Olmazsa dosyada
  0x80-0x9F aralığında bayt varsa Windows-1254, yoksa ISO-8859-9 seçilir
  (Türkçe bankaların eski dışa aktarımları). Türkçe harfler iki tek baytlı
  kodlamada aynı yerdedir.
- **Ayırıcı:** `;` ve `,` için her satırda aynı sayıda sütun verip vermediğine
  bakılır (tutarlılık kontrolü). Tırnak içindeki ayırıcılar sayılmaz.
- **Sütun önerisi:** Anahtar kelimeler öncelik sırasıyla aranır ve bir sütun
  yalnızca bir alana atanır. Böylece "İşlem Tarihi" sütunu hem tarih hem
  açıklama sanılmaz.
- **Excel sayıları:** Hücredeki `1234.5` değeri `Decimal(str())` ile okunup
  kuruşa yuvarlanır. Bu, `float`'tan kaynaklanan `1234.4999…` hatalarını önler.

## 17. Hata sınıfları

**Karar:** `ParaPusulaError` ve altında `ValidationError`, `NotFoundError`,
`StorageError`, `DataImportError`. Hepsinin Türkçe `user_message` alanı var.

**Gerekçe:** Arayüz yalnızca bu hatayı yakalayıp mesajı gösterir. Mesaj,
hatanın çıktığı yerde, en çok bilgiyle yazılır. `NotFoundError`
spesifikasyonda yoktu. "Silinmiş bir kaydı düzenlemeye çalışmak" ile "geçersiz
giriş" farklı durumlar olduğu için eklendi.

## 18. Demo verisi tasarımı

- **Deterministik:** `random.Random(seed)`. Kimlikler de aynı üreteçten
  geliyor (`uuid4` değil), yani aynı seed ve aynı gün her zaman birebir aynı
  dosyayı verir.
- **Tarihler bugüne göre:** Demo her zaman "son 6 ay" olarak görünür.
- **Üçgen dağılım:** Tutarlar iki düzgün sayının ortalamasıdır; aralığın
  ortasında yoğunlaşır, uçlar seyrek görülür. Gerçek harcamalara daha çok
  benzer.
- **Bütün tutarlar tek dosyada:** `parapusula/demo/amounts.py`. Fiyatlar
  eskidiğinde yalnızca bu dosya güncellenir.
- **Hafta sonu işi haftalık düzenli gelir:** İlk sürümde ücret her pazar
  rastgele tutarlı tekil işlemdi. Ay sonu tahmini spesifikasyon gereği yalnızca
  **düzenli** gelecek gelirleri hesaba kattığı için ayın kalan pazarlarındaki
  ücretleri göremiyor ve neredeyse her gün sahte bir "açık" öngörüyordu. Gerçek
  hayatta da sabit ücretli bir iş, düzenli gelir olarak tanımlanır.
- **Doğrulama:** 60 farklı tarihte demo üretilerek denendi. Yerleştirilen 3
  anomali 60/60 yakalandı. Son 3 ayda yanlış alarm 0 çıktı ve her tarihte en
  az 5 farklı türde öneri üretildi. Test, 4 farklı tarih için en az 6 öneriyi
  zorunlu tutar.

## 19. Diğer küçük kararlar

| Konu | Karar | Gerekçe |
|---|---|---|
| Veri klasörü | `PARAPUSULA_DATA_DIR` / `PARAPUSULA_LOG_DIR` ortam değişkenleri | Testler ve denemeler gerçek veriye dokunmadan çalışır |
| Tutar girişi | `st.number_input` yerine metin kutusu + `parse_amount` | `number_input` "1.250,50" gibi Türkçe yazımı kabul etmez ve `float` döndürür |
| Silme | İki adımlı onay; "tüm veriyi sıfırla" için ek onay kutusu | Geri alınamaz işlemler |
| Tarih | İleri tarihli işlem yok | Planlı ödemeler "düzenli işlemler" ile modellenir; geleceğe tarihli işlem analizleri bozar |
| Haftanın günleri | Ortalama = toplam / **gün sayısı** | İşlem sayısına bölmek, çok sayıda küçük işlem olan günleri ucuz gösterir |
| Düzenli işlemler ve alışkanlık analizleri | Haftanın günü ve ısı haritasında hariç | Kira her ayın 1'inde ödenir; dahil edilirse "ayın 1'i pahalı gün" gibi yanlış sonuç çıkar |
| Dosya boyutu | 300 satırı aşan dosyalar bölündü | Okunabilirlik (ör. `models.py` → `enums.py`, `validation.py`, `app_data.py`, `plans.py`; `RecurringRule` ve `Goal` `plans.py`'de durur ama `parapusula.models` onları yeniden dışa aktarır, bu yüzden içe aktarma yolları değişmez) |

## 20. Görsel kimlik

- **Çıkış noktası:** Banka hesap cüzdanı. Menü mürekkep mavisi bir kapak, sayfa beyaz,
  bölümler kutularla değil ince cetvel çizgileriyle ayrılıyor. Kırmızı yalnızca aşım ve
  açık için kullanılıyor; muhasebedeki kırmızı kalemle aynı anlamda.
- **Tek yazı ailesi, Archivo:** Altı aday Türkçe harfler, ₺ simgesi ve rakam hizası için
  yan yana denendi. Archivo'nun eşit genişlikte rakamları (tabular figures) var; tutarlar
  alt alta basamak basamak hizalanıyor. Tablolarda tutar sütunları sağa yaslı.
- **Halka grafik yerine sıralı çubuklar:** On dilimli bir halkada küçük paylar okunmuyordu.
  Sıralı çubuklarda en büyük kalem ilk satırda ve tutar yanında yazıyor.
- **Bugün çizgisi:** Bütçe çubuklarındaki dik çizgi ayın kaçta kaçının geçtiğini gösteriyor.
  "%70 harcandı" tek başına iyi mi kötü mü belli değil; çizgiyle belli oluyor.
- **Önem dereceleri simge ve renkle:** Renk körü bir kullanıcı dereceyi simgenin biçiminden,
  ekran okuyucu kullanan biri gizli etiketten ayırt edebiliyor.
- **Dış istek yok:** Yazı tipi, logo ve sekme simgesi yerel. Önceki sürümde sekme simgesi
  `:material/explore:` olarak verilmişti; Streamlit bunu `fonts.gstatic.com` adresinden
  çekiyordu. Yerel bir PNG ile değiştirildi ve tarayıcıda dışarı istek gitmediği doğrulandı.
- **Kategori simgeleri:** `icon` alanı spesifikasyon gereği duruyor, ama listelerde
  kategoriler adları ve küçük renk kareleriyle gösteriliyor.

## 21. Python 3.11 desteği ve sabit sürümler

- **Karar:** `requirements.txt` bütün sürümleri sabitler; yalnızca numpy için
  Python sürümüne göre iki satır vardır (`numpy==2.5.5; python_version >= "3.12"`
  ve `numpy==2.4.6; python_version < "3.12"`).
- **Neden:** Spesifikasyon "Python 3.11 veya üstü" diyor, ama numpy 2.5 serisi
  Python 3.12 istiyor. Tek bir numpy sürümüne sabitlemek ya 3.11 kullanıcısını
  dışarıda bırakırdı ya da 3.12'de eski bir sürüme mahkûm ederdi. pandas 3.1.2
  numpy ≥ 2.0.2 istediği için iki sürüm de uyumlu.
- **Doğrulama:** Proje git'ten temiz bir klasöre çıkarılıp Python 3.11.18 ve
  3.12 ile ayrı ayrı sıfırdan kuruldu; demo betiği, bütün testler, `ruff check`
  ve `streamlit run app.py` iki sürümde de hatasız çalıştı.

## 22. Herkese açık deneme modu

- **Karar:** `PARAPUSULA_PUBLIC_DEMO=1` ortam değişkeni açıkken her tarayıcı
  oturumu `MemoryRepository` içinde kendi demo verisiyle çalışır; diske hiçbir
  şey yazılmaz. Bayrak kapalıyken (varsayılan) davranış değişmez: veri
  `data/parapusula.json` dosyasındadır.
- **Alternatifler:**
  - *Ortak JSON dosyası:* Bütün ziyaretçiler aynı veriyi görür ve değiştirir;
    biri sıfırlarsa herkesinki gider. Bulut sunucusunun dosya sistemi de kalıcı
    değildir, yeniden başlatmada veri kaybolur.
  - *Kullanıcı girişi ve veritabanı:* Gerçek çözüm budur, ama spesifikasyon
    çoklu kullanıcıyı kapsam dışı sayıyor (bkz. `gelecek_calismalar.md`).
- **Gerekçe:** Canlı sürümün amacı uygulamayı denemek. Oturum başına bellek
  içi kopya hem güvenli (kimse başkasının verisini göremez ya da silemez) hem
  de basit; mimaride yeni bir şey gerekmedi, çünkü servisler repository'yi
  zaten dışarıdan alıyor (Dependency Injection). Seçim tek bir yerde,
  `ui/state.py` içindeki `build_repository()` fonksiyonunda yapılır.
- **Neden fonksiyon, sabit değil:** `config.is_public_demo()` değeri her
  çağrıda okur. Streamlit Community Cloud'da değer "Secrets" bölümünden gelir
  ve Streamlit onu sunucu açılırken ortam değişkenine çevirir; modül içe
  aktarılırken okunan bir sabit bu sıralamaya bağımlı kalırdı.

## 23. Birden çok sekme: iyimser kilitleme

- **Sorun:** Her sekmenin kendi repository'si var ve kayıtta dosyanın tamamı yazılıyor. İki
  sekme açıkken ikincinin kaydı birincinin eklediği işlemi siliyordu.
- **Karar:** Repository dosyanın imzasını (değişme zamanı, boyut) tutar. Arayüz her
  çalıştırmanın başında `refresh()` ile değişikliği yükler; `_write` dosya bu arada yine de
  değiştiyse yazmayı reddeder ve kullanıcıdan işlemi tekrarlamasını ister. Bak-yaz adımları
  süreç içi bir kilitle korunur.
- **Alternatif:** SQLite. Asıl çözüm odur, ama tek kullanıcılı bir uygulamada dosya biçimini
  değiştirmeye değmedi. Ayrı iki Streamlit süreci aynı anda yazarsa milisaniyelik bir
  aralık kalır; bu durum kabul edildi.

## 24. Başarısız kayıtta geri alma

- **Sorun:** Servisler önce belleği değiştirip sonra kaydediyor. Disk hatasında kullanıcı
  "kaydedilemedi" görüyordu, ama işlem bellekte kalıp sonraki kayıtla yazılıyordu.
- **Karar:** `Repository` son kaydedilen hâli saklar; doğrulama ya da yazma hatasında belleği
  ona döndürür. Tek yerde olduğu için bütün servisler kendiliğinden korunur.
- Ayrıca erişilemeyen (kilitli) dosya artık bozuk sayılmaz ve yedekle ezilmez.

## 25. Düzenli ödeme ile ekstrenin çakışması

- **Karar:** Ekstredeki satırla aynı tür ve tutarda, en fazla 3 gün uzaklıkta bir düzenli
  ödeme (elle girilmişse 1 gün) varsa satır seçilmeden gösterilir; kullanıcı isterse ekler.
  Eşleşme bire birdir. Ters durumda da yeni işlem üretilmez, ekstredeki işlem kurala bağlanır.
- **Neden kendiliğinden silinmiyor:** Aynı tutarda iki ayrı harcama mümkündür; son karar
  kullanıcınındır.

## 26. Durdurulan kural geriye dönük üretmez

- **Karar:** Kural yeniden açılınca üretim o günden devam eder. Durdurulduğu aylarda ödeme
  yapılmamıştır; eskiden bu aylar için sahte giderler oluşuyordu.

## 27. PDF raporu: reportlab

- **Alternatifler:** Tarayıcıdan yazdırmak (sonuç tarayıcıya göre değişir), HTML'den PDF
  (ek sistem kütüphanesi ister).
- **Gerekçe:** `reportlab` yalnızca `pip` ile kurulur ve Windows'ta da aynı çıktıyı verir.
  Rapor yeni hesap yapmaz, öneri motorunun bağlamını (`InsightContext`) kullanır. PDF'in
  yerleşik yazı tiplerinde "ğ", "ş", "ı" ve "₺" olmadığı için Archivo gömülür.

## 28. İkinci denetim

Kod baştan okundu; 60 rastgele senaryoda yaklaşık 4.200 işlem yapıldı, demo verisi 148
farklı tarihte (artık yıl ve yıl sonu dahil) denendi. Bulunan hataların testleri
`tests/test_regressions.py` ve `tests/test_ui_flows.py` içindedir. Kalıcı kararlar:

- **İleri tarih denetimi yalnızca girişte.** Dosyadan okurken de yapılıyordu; bilgisayarın
  saati geri kalınca bütün veri "bozuk" sayılıp uygulama boş açılıyordu.
- **Yeni sürüm dosyası bozuk değildir.** Yedekle değiştirilmez, kullanıcıya güncelleme önerilir.
- **Tablo seçimi satırlara bağlıdır.** Streamlit seçimi satır numarasıyla hatırlar; bir kayıt
  silinince seçim alttakine kayıyordu. Tablo anahtarı satır kimliklerinden üretilir.
- **Düzenleme formu kaydın türüyle açılır.** Form her zaman "Gider" ile açıldığı için
  kaydedilen gelir gidere dönüyordu.
- **Gün değişince üretim.** Uygulama gece açık kalırsa vadesi gelen ödemeler ertesi günün ilk
  etkileşiminde oluşturulur.
- **100 yıldan uzak bitiş tarihi gösterilmez.** Çok küçük katkılar takvim sınırını aşıp
  sayfayı çökertiyordu.

## 29. Telefon sürümü: PWA

- **Alternatifler:** Flutter ya da React Native (iki yeni dil/araç, App Store için ücretli
  geliştirici hesabı ve inceleme), Streamlit'i telefonda açmak (kamera, bildirim, internetsiz
  çalışma ve ana ekrana kurulum yok).
- **Gerekçe:** PWA tek kodla iPhone ve Android'de çalışır, mağaza gerektirmez ve iOS 16.4'ten
  beri bildirim alabilir. Arayüz çatısız yazıldı (yalnızca lit-html); derleme adımı olmadığı
  için `public/` içindeki dosya tarayıcıda çalışan dosyanın kendisidir.

## 30. Fiş telefonda okunur

- **Alternatifler:** Yapay zekâ servisine göndermek (API anahtarı, ücret, fiş fotoğrafı üçüncü
  tarafa gider), Tesseract (fiş gibi zor yazılarda hatası yüksek), sunucuda okumak (fotoğraf
  yüklenir, ücretsiz sunucunun gücü yetmez).
- **Karar:** PP-OCRv5'in Latin harfli küçük modeli, ONNX Runtime ile tarayıcının içinde.
- **Nasıl seçildi:** Üç model 60 üretilmiş fişte karşılaştırıldı. Latin modeli Türkçe harflerde
  en az hatayı yaptı (karakter hatası %2,6-8,2; diğerlerinde %4,3-16,3).
- **Bedeli:** İlk kullanımda yaklaşık 17 MB iner. Sonra telefonda saklanır.
- **Neden çözümleme Python'da:** Mağaza ve kategori kuralları zaten orada; aynı kuralı iki
  dilde yazmak birinin eskimesine yol açar. Metin küçük olduğu için göndermek ucuzdur.

## 31. Fiş hiçbir zaman onaysız kaydedilmez

Okuma ne kadar iyi olursa olsun yanlış tutar, elle yazmaktan kötüdür. Tutar en az iki ayrı
kanıtla (TOPLAM satırı, kart çekimi, ürünlerin toplamı, nakit − para üstü) doğrulanırsa
"kesin" denir; yoksa kullanıcı uyarılır ve diğer adaylar gösterilir. Fişteki satırın
görüntüsü her durumda tutarın altındadır.

## 32. Kişinin defteri veritabanında tek belgedir

- **Alternatif:** Her işlem ayrı satır.
- **Gerekçe:** Bütün hesaplar defterin tamamını okur; satırlara bölmek hız kazandırmaz. Tek
  belge her kaydı "ya hep ya hiç" yapar, masaüstü yedeğiyle aynı biçimdedir ve
  `parapusula/` paketinde hiçbir değişiklik gerektirmedi.
- **İki cihaz:** Belgenin sürüm numarası vardır. Kayıt sırasında numara değişmişse iş, yeni
  belgeyle baştan yapılır. Üç iş parçacığının aynı anda yazdığı test bunu kanıtlar.
- **Sınırı:** On binlerce işlemde belge büyür. O gün gelirse yalnızca `server/ledger.py` değişir.

## 33. Oturum: çerez ve scrypt

- **Alternatif:** JWT (iptal edilmesi zor), hazır giriş sağlayıcısı (kurulum ve bağımlılık).
- **Karar:** Rastgele oturum değeri `HttpOnly` çerezde durur, veritabanında özeti saklanır.
  Çıkış yapınca ya da parola değişince hemen geçersiz olur. Parola özeti için `scrypt`
  Python'un içinde gelir; ek paket gerekmez.
- **E-posta istenmiyor:** Bir ders projesinin kişisel veri toplaması gerekmez. Parolasını
  unutan, hesap açarken verilen kurtarma kodunu kullanır.

## 34. Bildirim iki kez gönderilmez

Bildirim kuralları yan etkisizdir: yalnızca "şu an söylenmesi gerekenleri" listeler. Her
birinin anahtarı vardır ve veritabanı aynı anahtarı ikinci kez kabul etmez. Denetim hangi
sıklıkta çalışırsa çalışsın sonuç aynıdır.

## 35. Sunucuda Türkiye saati

Barındırma sunucuları UTC ile çalışır. Gece 01.00'de girilen harcama sunucuya göre "yarın"
olur ve reddedilirdi. "Bugün" `parapusula/utils/clock.py` içinden alınır; sunucu açılırken
Türkiye saatini seçer.

## 36. Telefon sürümünü hazırlarken masaüstünde bulunan hata

`{}` gibi boş bir JSON dosyası "yedek" sayılıp bütün defteri silebiliyordu. Artık içinde
`schema_version` ve `categories` olmayan dosya geri yüklenmez.

## 37. Okuma iPhone'un belleğine sığmalı

- **Sorun:** İlk hâlinde okuma, Safari'nin motorunda 1,6 GB ek bellek istiyordu. iPhone bu
  noktada sayfayı yeniden başlatabilir.
- **Neden:** Okunan her satırda fotoğraf baştan çiziliyordu; 36 satırlık fişte yaklaşık 660
  tam boy çizim. Yazı tanıma motoru da 4 GB'a kadar büyüyebilen bir bellek istiyordu.
- **Karar:** Fotoğraf bir kez çizilir, satır işaretleri üstünde ayrı bir SVG katmanıdır.
  Motorun üst sınırı 1 GB'a indirildi, okuyucu kamera açılırken bellekten çıkarılır.
- **Sonuç:** Ek bellek yaklaşık 0,5 GB. Okuma yine de yarıda kalırsa uygulama bunu fark eder ve
  sonraki fişi daha küçük boyda okur.
- **Motor seçimi:** ONNX Runtime'ın "asyncify" içermeyen sade sürümü kullanılır. Diğer
  sürümler iOS 26'da belleği şişirebiliyor (onnxruntime 26827, WebKit 304810).

## 38. Karekodu okutan önce kurulum ekranını görür

- **Karar:** Telefonun tarayıcısından gelen kişiye hesap açmadan önce kurulum gösterilir. Hesap
  simgeden açılan uygulamada açılır; iPhone'da ikisinin oturumu ayrıdır, iki kez giriş gerekmez.
- **Sınır:** Android'de tek düğme yeter. Apple, sitenin kurulumu kendisinin başlatmasına izin
  vermez; bu yüzden Safari'nin sürümüne göre kısa adımlar ve düğmeyi gösteren bir ok vardır.

## 39. Dördüncü denetimde düzeltilenler

- Düzenli ödemenin başlangıç yılı yanlış yazılırsa (0206 gibi) defter 95 bin kayıtla doluyordu.
  Başlangıç artık en fazla 5 yıl öncesi, işlem tarihi en erken 2000 yılı olabilir.
- 0001 yılının analizi istenince sunucu hata veriyordu.
- iPhone'a kurulu uygulamada yedek, CSV ve PDF artık paylaşım menüsüyle kaydedilir.
- Bilgisayar kapalıyken "İnternet yok" yerine "Sunucuya ulaşılamıyor" yazar.

## 40. Ekran incelemesinde düzeltilenler

- Günlük pay aşıldığında tutar, kalan para sanılabiliyordu. Artık uyarı renginde ve
  "fazla harcadın" yazısıyla gösterilir.
- Limit önerisi en az iki aylık kayıt ister. Kayıt yetersizken öneri düğmesi gösterilmez.
- Yazı kutularına zeminden en az 3:1 ayrılan bir çerçeve eklendi (WCAG 1.4.11).
- Sekmelerin dokunma yüksekliği 44 piksele çıkarıldı.
