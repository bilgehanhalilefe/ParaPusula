# Telefon sürümü

Hocanın sunumdaki dört notu üzerine yazıldı: mobil olsun, fişin fotoğrafı
çekilince tutarı kendisi algılasın, bildirim göndersin, iPhone'a PWA olarak
kurulabilsin.

Hesaplama kodu (`parapusula/`) masaüstü sürümüyle ortaktır; tahmin, limit ve
öneri kuralları iki sürümde de aynı sonucu verir. Yeni yazılan iki parça vardır:
sunucu (`server/`) ve telefon arayüzü (`public/`).

## Parçalar

```mermaid
flowchart LR
  subgraph Telefon
    A[Arayüz<br/>HTML, CSS, JavaScript] --> B[Fiş okuyucu<br/>PP-OCRv5 modeli]
    A --> C[(Telefon deposu<br/>IndexedDB)]
    S[Servis çalışanı<br/>sw.js]
  end
  subgraph Sunucu
    D[FastAPI<br/>server/] --> E[Hesaplama<br/>parapusula/]
    D --> F[(PostgreSQL<br/>ya da SQLite)]
  end
  A <-- JSON --> D
  D -- şifreli bildirim --> G[Apple / Google<br/>bildirim taşıyıcısı]
  G --> S
```

| Parça | Teknoloji | Neden |
|---|---|---|
| Arayüz | HTML, CSS, JavaScript, lit-html | Mağazaya girmeden kurulur, iPhone ve Android'de aynı kod çalışır |
| Sunucu | FastAPI | Hesaplama kodu Python'da; aynı dilde ince bir katman yeterli |
| Veritabanı | SQLAlchemy ile PostgreSQL (internette), SQLite (bilgisayarda) | Aynı kod ikisinde de çalışır |
| Fiş okuma | PP-OCRv5 (PaddleOCR) ve ONNX Runtime Web | Telefonda çalışır, ücretsizdir, fotoğraf dışarı çıkmaz |
| Karekod | ZXing-C++ | e-Arşiv faturadaki tutarı kesin okur |
| Bildirim | Web Push (VAPID) | Uygulama kapalıyken de ulaşır |

## Fiş nasıl okunur?

1. **Fotoğraf.** Telefonun kamerası açılır. Fotoğraf en çok 2000 piksele küçültülür.
2. **Karekod.** e-Arşiv faturaysa karekodun içindeki `odenecek` alanı alınır; bu tutar kesindir.
3. **Satır bulma.** İlk model fotoğrafta yazı olan bölgeleri işaretler. Bölgeler eğik
   dikdörtgenlere çevrilir. Fotoğraf yan ya da ters çekildiyse döndürülür.
4. **Harf tanıma.** Her satır düzleştirilir, ikinci model harfleri okur. Seçenekler Türkçe
   harfler, rakamlar ve noktalama ile sınırlıdır.
5. **Çözümleme.** Sunucuya yalnızca okunan metin ve satırların yeri gider. Python tarafı
   (`parapusula/receipts/`) tutarı, tarihi, mağazayı ve kategoriyi bulur.
6. **Onay.** Fotoğraftan kesilen tutar satırı, bulunan tutarın hemen altında gösterilir.
   Kullanıcı onaylamadan hiçbir şey kaydedilmez.

3. ve 4. adım telefonda, ayrı bir iş parçacığında (Web Worker) çalışır; bu yüzden
fotoğraf telefondan çıkmaz ve ekran donmaz.

**Bellek.** iPhone çok bellek kullanan sayfayı haber vermeden yeniden başlatır. Okuma
Safari'nin motorunda (WebKit) ölçüldü ve yaklaşık 0,5 GB ek bellekle bitecek hâle getirildi.
Yine de yetmezse uygulama bir sonraki açılışta bunu söyler ve fotoğrafı daha küçük boyda
okur; 150 deneme fişinde küçük boyun doğruluğu aynı çıktı.

### Ne kadar doğru okuyor?

Gerçek fiş fotoğraflarından oluşan, cevapları bilinen bir Türkçe veri kümesi
bulunamadığı için ölçüm **bilgisayarda üretilmiş** fişlerle yapıldı: termal yazıcı
görünümü, eğik çekim, gölge, buruşukluk, silik baskı. Ayarlar 300 fişle yapıldı, sonuç
hiç kullanılmamış 150 fişle ölçüldü.

| 150 yeni fişte | Doğru |
|---|---|
| Tutar | 149 |
| Tarih | 149 |
| Kategori | 150 |
| "Kesin" denip yanlış çıkan tutar | 0 |

Gerçek fişlerde oranın daha düşük olması beklenir. Kendi fişlerinle ölçüp sunumda o sayıyı
söylemen en doğrusudur: 15 farklı fiş çek, tutarı düzeltmeden kaydedebildiklerini say.

## Bildirimler

| Tür | Ne zaman | Başlangıçta |
|---|---|---|
| Limit uyarısı | Bir kategoride limitin %80'i dolunca ve limit aşılınca, kayıt anında | Açık |
| Yaklaşan ödeme | Düzenli ödemeden bir gün önce | Açık |
| Ay sonu açığı | Para yetmeyecek görünürse, haftada en çok bir kez | Açık |
| Haftalık özet | Pazartesi sabahı | Açık |
| Günün harcama payı | Her sabah | Kapalı |
| Kayıt hatırlatması | Üç gün kayıt girilmezse | Kapalı |

Sabah denetimi saat 9'dan sonra bir kez yapılır (`server/jobs.py`). Her bildirimin bir
anahtarı vardır, örneğin `budget:2026-12:market:over`. Aynı anahtar ikinci kez
kaydedilmediği için kimse aynı uyarıyı iki kez almaz.

Bildirim metni, telefonun verdiği anahtarla şifrelenir. Apple ya da Google yalnızca
taşır, içeriğini okuyamaz.

**iPhone'un şartları:** iOS 16.4 ya da üstü, uygulamanın ana ekrana eklenmiş olması ve
iznin bir düğmeye dokununca istenmesi.

## İnternet yokken

- Uygulama açılır; son görülen ekranlar telefondaki depodan gösterilir.
- Yeni harcama telefonda bekler, bağlantı gelince gönderilir. Kaydın kimliğini telefon
  verdiği için aynı istek iki kez gitse de tek kayıt oluşur.
- Fişin yazıları internetsiz okunur ama tutarı bulmak için sunucu gerekir; o durumda
  fotoğraf ekranda kalır ve tutar elle yazılır.

## Güvenlik

| Konu | Önlem |
|---|---|
| Parola | Saklanmaz; scrypt özeti saklanır. Yaygın parolalar kabul edilmez |
| Oturum | Rastgele 256 bitlik değer; çerez JavaScript'e kapalı (`HttpOnly`) ve yalnızca https ile gider |
| Deneme sınırı | Aynı adresten aynı hesaba 15 dakikada en çok 8 yanlış deneme |
| Başkasının verisi | Her sorgu oturum sahibinin kimliğiyle yapılır |
| Başka site adına istek (CSRF) | Uygulamanın eklediği özel başlık yoksa istek reddedilir |
| Sayfaya kod sokma (XSS) | Metinler lit-html ile yazılır; içerik kuralı (CSP) dış kaynağı ve satır içi kodu engeller |
| Bildirim adresi | Yalnızca Apple, Google, Mozilla ve Microsoft taşıyıcılarına istek yapılır |
| Yedek | Günde bir kez, o günün ilk değişikliğinden önceki defter saklanır (son 10) |

## Dosyalar

```text
server/
├── main.py         # uygulamanın kurulduğu yer, hata yanıtları
├── settings.py     # ortam değişkenleri
├── database.py     # tablolar (SQLAlchemy)
├── accounts.py     # hesap, oturum, deneme sınırı
├── passwords.py    # scrypt özeti, kurtarma kodu
├── ledger.py       # Repository arayüzünün veritabanı hâli, sürüm denetimi
├── views.py        # servis sonuçları → JSON
├── push.py         # bildirim gönderimi
├── jobs.py         # sabah denetimi
├── web.py          # güvenlik başlıkları, dosya sunma
├── connect.py      # bilgisayardan telefona bağlanma: tünel ve karekod
└── routes/         # /api/... adresleri

public/
├── index.html, manifest.webmanifest, sw.js
├── css/app.css
├── js/main.js      # başlangıç ve alt menü
├── js/core/        # veri, yönlendirme, biçimlendirme, bildirim izni
├── js/views/       # ekranlar
├── js/sheets/      # alttan açılan formlar
├── js/ui/          # ortak parçalar, grafikler
├── js/ocr/         # fiş okuma
├── models/         # yazı tanıma modelleri (13 MB)
└── vendor/         # lit-html, ONNX Runtime, ZXing
```

Bilgisayarda çalıştırmak için `telefon.bat`, kalıcı olarak yayınlamak için
[yayinlama.md](yayinlama.md).
