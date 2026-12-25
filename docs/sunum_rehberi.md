# Sunum rehberi

İlk bölüm telefon sürümünün sunumu içindir. Masaüstü sürümünün slayt taslağı, demo
senaryosu ve soruları ondan sonra gelir.

## Telefon sürümü: ikinci sunum

### Hazırlık

- [ ] Uygulama iPhone'da ana ekranda kurulu, bildirimleri açık ([yayinlama.md](yayinlama.md)).
- [ ] Bir kez fiş çekilmiş; okuyucu dosyaları telefona inmiş (salonda beklenmez).
- [ ] Yanında üç gerçek fiş: biri düzgün, biri buruşuk, biri uzun.
- [ ] Demo hesabında Yemek & Kafe limiti, sıradaki harcamayla aşılacak kadar düşük.
- [ ] iPhone ekranını yansıtma denenmiş (AirPlay ya da kabloyla QuickTime).
- [ ] Kendi 15 fişinle ölçtüğün başarı sayısı yazılı.

### Hocanın dört notu ve karşılığı

| Not | Yapılan | Gösterilecek yer |
|---|---|---|
| Mobil olsun | Telefon için baştan tasarlanan arayüz | Özet ekranı, pusula |
| Fişi kendisi algılasın | Telefonun içinde çalışan yazı tanıma, onay ekranı | Ekle → Fişi çek |
| Bildirim | Limit, yaklaşan ödeme, ay sonu açığı, haftalık özet | Kilitli ekranda limit uyarısı |
| PWA, iPhone'a ekleme | Ana ekrana kurulum, internetsiz açılış | Simge, uçak modu |

### Canlı demo (4 dakika)

1. **Simgeden aç.** "Mağazadan indirmedim, Safari'den ana ekrana ekledim." Özet: bugün ne
   kadar harcanabilir, ibre plana göre nerede.
2. **Fişi çek.** Satırlar işaretlenirken: "Bu okuma şu an telefonun içinde yapılıyor, fotoğraf
   hiçbir yere gitmiyor." Onay ekranında tutarın fotoğraftan kesilmiş hâlini göster, kaydet.
3. **Bildirim.** Kaydettiğin harcama limiti aştıysa bildirim düşer. Telefonu kilitleyip
   Bildirimler → Deneme bildirimi ile de gösterebilirsin.
4. **Uçak modu.** Aç, uygulamayı kapatıp yeniden aç, harcama ekle: "gönderilmeyi bekliyor".
   Uçak modunu kapat, kayıt kendiliğinden gitsin.

### Hocanın sorabileceği sorular

**Neden App Store uygulaması değil?**
PWA tek kodla iPhone ve Android'de çalışıyor. App Store için ücretli geliştirici hesabı, Mac ve
inceleme süreci gerekir. Bildirim, kamera ve internetsiz çalışma PWA'da da var.

**Fişi nasıl okuyor, yapay zekâ mı?**
Evet, ama hazır ve açık kaynak bir yazı tanıma modeli (PP-OCRv5). Modeli ben eğitmedim;
telefonda çalıştırdım. Modelin verdiği harflerden tutarı, tarihi ve mağazayı bulan kurallar
projenin kendi kodu: aynı sayıyı fişin birkaç yerinde arayıp doğruluyor.

**Yanlış okursa?**
Onaysız kaydetmiyor. Tutar iki ayrı yerde aynı çıkmazsa "emin değilim" diyor ve diğer adayları
gösteriyor. Fişteki satırın görüntüsü de tutarın altında duruyor.

**Fotoğraf nereye gidiyor?**
Hiçbir yere. Sunucuya yalnızca okunan metin gidiyor, o da saklanmıyor.

**Bildirim nasıl geliyor?**
Telefon izin verince sunucuya bir adres ve şifreleme anahtarı veriyor. Sunucu metni o anahtarla
şifreleyip Apple'a yolluyor, Apple telefona iletiyor. Apple içeriği okuyamıyor.

**Eski kodu çöpe mi attın?**
Hayır. Bütün hesaplar aynı Python paketinde. Masaüstü ve telefon sürümü aynı kodu kullanıyor;
yalnızca verinin saklandığı sınıfın veritabanı hâlini yazdım.

**Veriler güvende mi?**
Parola saklanmıyor, özeti saklanıyor. Herkes yalnızca kendi defterini açabiliyor. Bağlantı https.
Sınırı da var: kayıtlar artık internetteki bir veritabanında; masaüstü sürümündeki gibi yalnızca
bilgisayarda değil.

---

# Masaüstü sürümü

Toplam süre önerisi: **10-12 dakika slayt + 5-7 dakika canlı demo + sorular.**

## Sunumdan önce (hazırlık listesi)

- [ ] `pytest` ve `ruff check .` çalıştır; çıktının ekran görüntüsünü al (slayt 10 için).
- [ ] Demo verisini **sunum günü** üret: `python scripts/generate_demo_data.py`.
      Tarihler o güne göre hesaplanır; demo "son 6 ay" olarak görünür.
- [ ] `streamlit run app.py` ile uygulamayı aç, bütün sayfaları bir kez gez
      (ilk açılış birkaç saniye sürebilir; hoca beklemesin).
- [ ] Tarayıcı yakınlaştırmasını %110-125 yap; projeksiyonda okunsun.
- [ ] `sample_data/ornek_ekstre.csv` dosyasının yerini bil (içe aktarma demosu için).
- [ ] İnternet bağlantısı gerekmez; uygulama tamamen yerel çalışır.
- [ ] Canlı sürüm (`https://<ad>.streamlit.app`) varsa sunumdan birkaç dakika
      önce aç: ücretsiz planda uyuyorsa uyanması yaklaşık bir dakika sürer.
      Linki slaytın son sayfasına ya da QR koda koy.

> **Not:** Demo verisi o günün tarihine göre üretildiği için bazı rakamlar
> (bu ayın gideri, ay sonu tahmini) sunum gününe göre değişir. Senaryodaki
> **yerleştirilmiş olaylar ise her zaman aynı yerdedir:** 3 ay önce konser,
> 2 ay önce 12.500 ₺'lik telefon ekranı, geçen ay 1.850 ₺'lik doğum günü
> yemeği, her ay artan taksi kullanımı.

---

## Slayt taslağı (11 slayt)

### 1. Başlık
**ParaPusula: Öğrenciler için bütçe takip ve analiz uygulaması**
Adın, dersin adı, tarih. Tek cümle: "Param nereye gidiyor, ay sonunu
getirebilecek miyim, nereden kısabilirim?"

### 2. Problem
- Öğrenci bütçesi küçük ve düzensiz: burs, harçlık, yarı zamanlı iş.
- Harcamalar küçük ama sık: kahve, otobüs, market. Fark edilmeden birikir.
- Mevcut uygulamalar banka odaklı, İngilizce ya da reklamlı; öğrenciye
  özgü değil.
- Hedef kitle: kısıtlı bütçeyle yaşayan üniversite öğrencisi.

### 3. Persona: Ayşe
- 20 yaşında, bilgisayar mühendisliği 2. sınıf, yurtta kalıyor.
- Geliri: aile harçlığı 9.000 ₺, KYK 4.000 ₺, hafta sonu kafe işi (haftalık 1.400 ₺).
- Sorunu: "Ay sonunu zor getiriyorum ama paranın nereye gittiğini bilmiyorum."
- Bütün demo onun 6 aylık verisi üzerinden yapılacak.

### 4. Çözüm: üç soru, üç sayfa grubu
- **Param nereye gidiyor?** İşlemler, Analiz, Ekstre yükle
- **Ay sonunu getirebilecek miyim?** Bütçeler, Düzenli ödemeler, Hedefler, ay sonu tahmini
- **Nereden kısabilirim?** Öneriler (15 kurallı öneri motoru), Kısma planı
- Menü bu üç soruya göre gruplanmış.

### 5. Mimari
- Katmanlı mimari diyagramı (`docs/mimari.md`'deki ilk Mermaid şeması).
- `ui → services → storage/models`; çekirdek paket Streamlit'i hiç tanımıyor.
- Desenler: Repository, Dependency Injection, Service Layer, Strategy + Registry.
- Mesaj: "Arayüzü değiştirsem iş kuralları değişmez; JSON yerine SQLite
  kullansam servisler değişmez."

### 6. Veri ve güvenilirlik
- Para kuruş olarak `int`; neden `float` değil (`0.1 + 0.2` örneği).
- JSON + atomik yazma (geçici dosya → `fsync` → `os.replace`).
- Her kayıttan önce yedek, bozuk dosyada otomatik kurtarma.
- İki sekme açıkken veri kaybı yok: dosya değiştiyse yeniden yüklenir.
- Şema sürümü ve göç zinciri.

### 7. Analizler ve tahmin
- Ay sonu tahmini formülü: düzenli + değişken + günlük hız × kalan gün.
- Tek seferlik büyük harcama hıza katılmaz: 12.500 ₺'lik tamir tahmini 52.875 ₺
  yerine 18.500 ₺ verir (`algoritmalar.md` 3.1).
- Günlük pay: kalan para / kalan gün.
- Gelecek ay: ağırlıklı hareketli ortalama (0,5 / 0,3 / 0,2).
- Enflasyon düzeltmesi: reel = nominal × TÜFE[baz] / TÜFE[ay].
- Haftanın günleri: **gün sayısına** bölme (neden işlem sayısı değil?).

### 8. Olağandışı harcama tespiti
- Robust z-skoru: `0,6745 × (x − medyan) / MAD > 3,5`.
- Neden ortalama değil medyan: harcama verisi çarpık, maskeleme etkisi.
- Pratik anlamlılık şartı (≥ 1,5 × medyan), uçtan uca testte bulduğum bir
  sorunun çözümü olarak anlat (`kararlar.md` 6a).
- Sayısal örnek: 1.850 ₺'lik yemek → z = 90 (`algoritmalar.md` 5.1).

### 9. Öneri motoru
- 15 kural, her biri bağımsız bir sınıf (Strategy); `@register_rule` ile kayıt.
- Bağlam (`InsightContext`) hesapları bir kez yapar, kurallar yalnızca karar verir.
- Göreli eşikler (gelirin %1'i, giderin %3'ü), enflasyonla eskimez.
- Neden makine öğrenmesi değil: veri az, açıklanabilirlik, test edilebilirlik.
- Türkçe dil detayı: değişken kelimelere ek getirmeme ("Ulaşım'e" hatası).

### 10. Test ve kalite
- 350'den fazla test, çekirdek pakette ~%99 satır kapsamı (eşik %85, zorunlu).
- Her öneri kuralı için tetiklenen ve tetiklenmeyen durum.
- Demo verisinde yerleştirilen anomalilerin yakalandığını kanıtlayan test.
- Arayüz duman testleri: 10 sayfa × (demo verisi + boş veri).
- `ruff` ile lint ve biçim. `pytest` çıktısının ekran görüntüsü.

### 11. Sonuç ve gelecek çalışmalar
- Neler yapıldı: özet tablo.
- Gelecekte: banka API'leri, ML ile kategorilendirme, ürün bazında bölme (`gelecek_calismalar.md`).
- "Teşekkürler, sorular?"

---

## Canlı demo senaryosu (5-7 dakika)

Başlangıç durumu: demo verisi yüklü, uygulama **Özet** sayfasında açık.

**0:00 — Özet (1 dakika)**
1. "Ayşe uygulamayı açtığında ilk bunu görüyor: bugün ne kadar harcayabilir."
   Büyük rakamı ve sağdaki "geçen gün / harcanan para" çubuklarını göster.
2. Gelir, gider, kalan ve tasarruf oranı altındaki değişim etiketine dikkat çek:
   "Ay henüz bitmediği için geçen ayın tamamıyla değil, **ilk N günüyle**
   karşılaştırıyoruz; yoksa her ay başında sahte 'harcama azaldı' derdi."
3. Sağdaki **ay sonu tahminini** göster: "Bu hızla ay sonunu X ₺ artıyla/açıkla
   kapatacaksın." Altındaki açıklamayı oku (günlük hız, kalan gün).
4. Bütçe çubuklarını göster (dik çizgi bugünü gösterir) ve sağdaki ilk 3 öneriyi oku.

**1:00 — İşlem ekleme (1 dakika)**
5. Sol menüden **İşlemler**'e geç.
6. Tür: Gider. Tutar kutusuna **`1.250,50`** yaz (Türkçe biçim). Kategori:
   Eğlence. Açıklama: "Konser". **Kaydet**.
7. "Gider kaydedildi: 1.250,50 ₺" notunu ve (çıkarsa) bütçe uyarısını göster:
   "Eğlence kategorisinde bu ayın bütçesinin %X kadarı kullanıldı; limite
   yaklaşıyorsun." (limit aşıldıysa "bütçesi aşıldı" der).
8. Tutar kutusuna **`abc`** yazıp kaydetmeyi dene → Türkçe hata mesajı.
   "Ham hata ekranı yok, anlaşılır bir mesaj var."
9. Listede **Filtreler**'i aç, aramaya **`migros`** yaz (büyük/küçük harf ve
   Türkçe karakter farkı önemsiz). Alttaki filtre toplamlarını göster.
10. Tablodan az önce eklediğin satırı seç → **İşlemi sil** → onay sorusu →
    **Evet, eminim**. "Silme işlemleri iki adımlı."

**2:30 — Analiz (1,5 dakika)**
11. **Analiz** → **Kategoriler** sekmesi: sıralı dağılım, aylık trend. Bir
    çubuğun üzerine gel: Türkçe biçimli tutar ve ₺. **Raporu indir (PDF)** ile raporu aç.
12. Kategori × ay tablosu ve **değişim tablosu**: kırmızı artış, yeşil azalış.
    Ulaşım satırında her ay artışı göster: "Taksi kullanımı her ay artıyor."
13. **Alışkanlıklar** sekmesi: haftanın günleri grafiği, hafta sonu oranı,
    ısı haritası.
14. **Olağandışı** sekmesi: 12.500 ₺'lik telefon ekranı ve 1.850 ₺'lik doğum
    günü yemeği. "Bu kategoride tipik harcama ~250 ₺. Robust z-skoru ile
    yakalandı."
15. **Enflasyon** sekmesi: nominal ve reel çizgiler, alttaki cümle. "Bu TÜFE
    verisi **örnek**, ekranda da yazıyor. Gerçeğini Ayarlar'dan girebiliyoruz;
    resmî veri uydurmadık."

**4:00 — Öneriler (45 saniye)**
16. **Öneriler** sayfası: önem derecesine göre gruplar (kritik, uyarı, bilgi,
    olumlu). Laptop hedefinin geride olduğunu, sabit gider yükünü ve hafta
    sonu harcamasını oku. **Kısma planı**nda Yemek & Kafe'yi %20 kıs: laptop
    hedefinin kaç ay öne geldiğini göster.

**4:45 — İçe aktarma (1,5 dakika)**
17. **Ekstre yükle** → `sample_data/ornek_ekstre.csv` dosyasını yükle.
18. "Kodlama ve ayırıcı otomatik algılandı, sütun eşlemesi önerildi."
    **Önizle**.
19. Önizlemede otomatik kategorileri göster ("MIGROS" → Market, "GETIR YEMEK"
    → Yemek & Kafe: daha öncelikli kural kazandı). Aynı gün iki "IETT OTOBUS"
    satırının **ikisinin de** eklenecek olduğunu göster.
20. "Diğer"e düşen bir satırın (ör. YILDIZ BUFE) kategorisini Yemek & Kafe
    yap → **Düzeltmelerden kural oluştur** → anahtar kelime "bufe" → kuralı ekle.
21. **Kaydet** → özet mesajı. Sonra **aynı dosyayı tekrar yükle → Önizle**:
    bütün satırlar "Zaten kayıtlı". "Mükerrer kontrolü bu."

**6:15 — Ayarlar ve güvenlik (45 saniye)**
22. **Ayarlar → Veri ve yedekler**: yedek listesi. "Her kayıttan önce otomatik yedek
    alınıyor; birini seçip geri dönebiliyorum."
23. (Vakit varsa) `data/parapusula.json` dosyasını editörde açıp kuruş
    cinsinden tutarları göster.

**7:00 — Bitiş.**

**Bir şey ters giderse:** Ayarlar → Veri ve yedekler → **Demo verisini yükle** ile her şey
5 saniyede baştan kurulur (mevcut veri önce yedeklenir).

---

## Hocanın sorabileceği sorular ve kısa cevaplar

**1. Neden veritabanı kullanmadın?**
Tek kullanıcılı, yerel bir uygulama ve veri küçük. 24 aylık demo yaklaşık
1.500 işlem ve 0,65 MB. JSON kurulum gerektirmiyor, okunabiliyor ve
taşınabiliyor. Bütün veri zaten pandas ile bellekte analiz ediliyor. En
önemlisi, servisler `Repository` arayüzüne bağlı. Telefon sürümünde bunu kullandım:
aynı servisler orada PostgreSQL ile çalışıyor (`server/ledger.py`), hesap kodu değişmedi.

**2. Para için neden `float` kullanmadın?**
`float` ikili tabanda çalışır ve 0,1'i tam temsil edemez: `0.1 + 0.2 =
0.30000000000000004`. Toplamlarda kuruş hataları birikir. Tutarları kuruş
cinsinden `int` tutuyorum; bölme gereken yerlerde `Decimal` kullanıp
`ROUND_HALF_UP` ile kuruşa yuvarlıyorum. pandas'ta da `int64`. TL'ye çevirme
yalnızca ekranda.

**3. Program kaydederken çökerse ne olur?**
Veri kaybolmaz. Önce geçici bir dosyaya yazıyorum, `fsync` ile diske
indiriyorum, sonra `os.replace` ile asıl dosyanın yerine koyuyorum. Bu işlem
atomik: dosya ya tamamen eski ya tamamen yeni. Ayrıca her kayıttan önce yedek
alınıyor. Dosya bir şekilde bozulursa uygulama onu silmiyor, ayrı bir adla
saklıyor ve en yeni geçerli yedekten açılıyor. Bunların hepsi test edildi
(yazma sırasında hata simülasyonu dahil).

**4. Öneri motoru nasıl çalışıyor?**
Önce `build_context` gereken bütün özetleri bir kez hesaplıyor: aylık
toplamlar, bütçe durumları, tahmin, anomaliler. Sonra 15 kuralın her biri bu
bağlama bakıp öneri döndürüyor. Motor tekrarları eliyor ve önceliğe göre
sıralıyor. Her kural ayrı bir sınıf (Strategy deseni), `@register_rule` ile
kendini kaydediyor. Yeni kural eklemek motora dokunmadan tek bir sınıf yazmak.

**5. Olağandışı harcamayı nasıl tespit ediyorsun?**
Her işlemi, aynı kategorideki kendinden önceki son 6 ayla karşılaştırıyorum.
Robust z-skoru kullanıyorum: `0,6745 × (x − medyan) / MAD`; 3,5'ten büyükse
olağandışı. En az 8 geçmiş işlem şartı var. Ayrıca tutarın medyanın en az 1,5
katı olması gerekiyor. Kategori-ay düzeyinde de toplam, geçmişin ortalamasından
2 standart sapma yukarıdaysa işaretliyorum.

**6. Neden klasik z-skoru değil de medyan ve MAD?**
Harcama verisi sağa çarpık. Ortalama ve standart sapma, yakalamak istediğim
büyük harcamanın kendisinden etkileniyor; büyük bir harcama standart sapmayı
şişirip kendini normal gösterebiliyor. Medyan ve MAD verinin yarısı bozulsa
bile değişmiyor.

**7. "1,5 × medyan" şartı spesifikasyonda yoktu, neden ekledin?**
Uçtan uca testte, verinin ilk aylarında 8-10 örnekle MAD tesadüfen çok küçük
çıktı ve 289 ₺ yerine 384 ₺'lik bir otobüs kartı dolumu "olağandışı" görüldü.
Simülasyonda bu durumun yaklaşık %2 olasılıkla olduğunu ölçtüm.
İstatistiksel anlamlılık pratik anlamlılık demek değil. Şart göreli olduğu
için enflasyonla da eskimiyor. Gerekçe `kararlar.md` içinde.

**8. Testlerin neyi garanti ediyor?**
Çekirdek pakette ~%99 satır kapsamı var; eşik %85 ve `pyproject.toml`'da
zorunlu. Tutar ayrıştırmanın bütün biçimleri, Türkçe harf dönüşümleri, ayın
31'i gibi tarih kenar durumları, yazma sırasında hata olunca eski dosyanın
sağlam kalması, bozuk dosyadan kurtarma, mükerrer içe aktarma, her öneri
kuralının tetiklendiği ve tetiklenmediği durumlar, demo verisindeki
anomalilerin yakalanması, her sayfanın hatasız açılması test ediliyor.
Garanti etmediği şey: arayüzün görsel olarak doğru göründüğü. Onu elle kontrol
ettim.

**9. Neden makine öğrenmesi kullanmadın?**
Tek bir öğrencinin birkaç aylık verisi model eğitmeye yetmez, etiketli veri
de yok. Kurallar açıklanabilir ("çünkü market harcaman %35 arttı"), test
edilebilir ve veri dışarı gönderilmiyor. Kategorilendirme için ML ileride
eklenebilir; gelecek çalışmalarda yazdım.

**10. Ay sonu tahmini ne kadar güvenilir?**
Basit ve şeffaf bir doğrusal tahmin: kalan günlerde bugüne kadarki günlük
hızla harcanacağını varsayıyor. Düzenli ödemeler ise kesin tutarlarıyla
ekleniyor. Ayın ilk 5 gününde günlük hız yanıltıcı olduğu için son 3 ayın
ortalamasına dönüyor. Demo verisinde geçmiş aylar için tahmini gerçekleşenle
karşılaştırdım: ayın 20'sinden sonra fark genellikle birkaç yüz lira, ayın
ortasında 1-2 bin liraya çıkabiliyor (ör. ayın 18'indeki büyük bir yemek
önceden bilinemez). Arayüzde "tahmin" olarak açıkça etiketli.

**11. Enflasyon verisini nereden alıyorsun?**
Hiçbir yerden otomatik almıyorum ve uydurmuyorum. Kullanıcı TÜİK'in
yayımladığı endeksleri elle giriyor ya da CSV ile içe aktarıyor. Demo için
**açıkça yapay** bir seri var (100'den başlayıp her ay %2 artıyor) ve
kullanılırken ekranda uyarı çıkıyor.

**12. Neden Streamlit?**
Veri odaklı bir arayüzü tek dilde, kısa sürede yapmamı sağladı; zamanı
çekirdek mantığa ve teste ayırabildim. Dezavantajı her etkileşimde betiğin
yeniden çalışması. Servisleri oturumda bir kez kurarak çözdüm. Çekirdek
Streamlit'e bağımlı olmadığı için arayüz değiştirilebilir.

**13. Türkçeye özgü ne gibi sorunlarla karşılaştın?**
Python'un `lower()` fonksiyonu Türkçede yanlış: "I" → "i" (doğrusu "ı"), "İ" →
noktalı garip bir karakter. Kendi dönüşümümü yazdım. Tutar ayrıştırmada
"1.234" binlik mi ondalık mı belirsizliği var. Kural: geçerli binlik
gruplamaysa binlik. `locale` modülü işletim sistemine bağlı olduğu için
biçimlendirmeyi elle yaptım. Öneri mesajlarında "Ulaşım'e" gibi ünlü uyumu
hatalarını önlemek için değişken kelimelere ek getirmedim.

**14. Aynı ekstreyi iki kez yüklersem ne olur?**
İkinci yüklemede bütün satırlar "Zaten kayıtlı" olarak atlanır. Her satır için
tarih, tutar, normalize açıklama ve **tekrar sırasından** bir SHA-256 özeti
hesaplanıyor. Tekrar sırası sayesinde aynı gün aynı tutarda iki otobüs bileti
yine iki ayrı işlem olarak eklenir.

**15. Bir kategoriyi silersem işlemlerine ne olur?**
İşlemi olan kategori silinemez. Önce işlemleri başka kategoriye taşınmalı ya da
kategori arşivlenmeli. Arşivlenen kategori yeni işlemde görünmez ama geçmiş
korunur. "Diğer" kategorileri silinemez, çünkü içe aktarmada gerekli.

**16. Düzenli işlemler iki kez oluşturulabilir mi?**
Hayır. Her kural son üretim tarihini (`last_generated`) tutuyor ve ayrıca aynı
kural ve tarih için işlem var mı diye bakıyor. Uygulama günde on kez açılsa da
kira bir kez yazılır. Bu idempotentlik test edildi.

**17. Hedefe katkı neden gider olarak görünmüyor?**
Çünkü para harcanmıyor, yalnızca bir amaca ayrılıyor. Gider saysaydım giderler
şişer, tasarruf oranı düşük görünür ve motor yanlış "harcama arttı"
önerileri üretirdi.

**18. Kullanıcı yanlış bir tutar girerse?**
Metin kutusuna girilen tutar `parse_amount` ile ayrıştırılıyor; geçersizse
(ör. "abc", "12,345", negatif) Türkçe bir hata mesajı çıkıyor ve hiçbir şey
kaydedilmiyor. Model de ayrıca doğruluyor: tutar sıfırdan büyük ve 10 milyon
liranın altında olmalı, tarih ileri bir tarih olamaz, açıklama en fazla 200
karakter.

**19. Performans nasıl? Çok veri olursa yavaşlar mı?**
1.494 işlemlik 24 aylık veriyle ölçtüm: öneri motoru 0,25 saniye, en ağır
sayfa (Analiz) 0,8 saniye. On binlerce işlemde JSON'un tamamını her kayıtta
yazmak yavaşlar; telefon sürümü bu yüzden veritabanı kullanıyor.

**20. Kodda hangi tasarım desenlerini kullandın ve neden?**
Repository (depolamayı soyutlamak, testte bellek içi depo kullanmak),
Dependency Injection (repository ve "bugün" dışarıdan veriliyor; testler sabit
tarihle deterministik), Service Layer (iş kuralları tek yerde), Strategy +
Registry (öneri kuralları; yeni kural eklemek motoru değiştirmiyor), Template
Method (`save` önce doğrular sonra alt sınıfın `_write`'ını çağırır).

**21. Kodda TODO ya da yarım kalmış bir yer var mı?**
Hayır. Kodda `TODO` ya da yer tutucu yok. Kapsam dışı bıraktıklarımı
`gelecek_calismalar.md` belgesinde nasıl ekleneceğiyle birlikte yazdım.

**22. Sabit eşik yerine neden göreli eşikler?**
"100 ₺'den fazla artış" yüksek enflasyonda birkaç ayda anlamsızlaşır. Ayrıca
geliri farklı öğrenciler için aynı tutar aynı anlama gelmez. Bu yüzden
"gelirin %1'i", "giderin %3'ü", "ortalama gelirin %30'u" gibi eşikler
kullandım. Hepsi `config.py`'de tek yerde.

**23. Demo verisi gerçek mi?**
Hayır, Ayşe personasına göre üretilmiş yapay veri. Seed'li rastgele üreteçle
üretildiği için aynı seed ve aynı gün her zaman birebir aynı veriyi veriyor.
Tutarlar 2026 sonu için makul tahminler ve hepsi `demo/amounts.py` dosyasında.
Bazı olaylar bilinçli yerleştirildi (telefon ekranı, doğum günü yemeği) ve
yakalandıkları testle kanıtlandı.

**24. Bu uygulamayı başkası kullanmak isterse verisi güvende mi?**
Veri yalnızca kendi bilgisayarında, `data/` klasöründe. Hiçbir sunucuya
gönderilmiyor; Streamlit'in kullanım istatistikleri de kapalı
(`gatherUsageStats = false`). Birden çok cihazda kullanmak isteyen telefon
sürümünde hesap açar.

**25. Canlı sürümde herkes aynı veriyi mi görüyor? Biri silerse ne olur?**
Hayır. Canlıda `PARAPUSULA_PUBLIC_DEMO` bayrağı açık. Her ziyaretçi Ayşe'nin
demo verisiyle dolu, kendine ait bir bellek içi kopya alıyor; ekledikleri ya
da sildikleri yalnızca kendi sekmelerinde kalıyor. Bunu kodda tek satırla
yapabildim, çünkü servisler repository'yi dışarıdan alıyor: yerelde
`JsonRepository`, canlıda `MemoryRepository` veriliyor. Gerçek çok kullanıcılı
sürüm telefon sürümüdür: giriş sistemi ve veritabanı oradadır.
