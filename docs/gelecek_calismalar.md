# Gelecek çalışmalar

Bilinçli olarak kapsam dışı bırakılanlar ve nasıl eklenebilecekleri.
Katmanlı mimari sayesinde bunların çoğu mevcut kodu bozmadan eklenebilir.

## 1. Çoklu kullanıcı ve giriş sistemi

**Neden yok:** Uygulama tek bir öğrencinin kendi bilgisayarında çalışmak
üzere tasarlandı; kimlik doğrulama, parola saklama ve yetkilendirme kapsamı
büyütürdü.

**Bugün ne var:** Canlı sürümde (`PARAPUSULA_PUBLIC_DEMO=1`) her ziyaretçi
kendi bellek içi demo kopyasıyla çalışır; ziyaretçiler birbirinin verisini
görmez ama veri kalıcı değildir.

**Nasıl eklenir:**
- Her kullanıcı için ayrı bir veri dosyası (`data/<kullanici_id>/parapusula.json`)
  ya da veritabanında `user_id` sütunu.
- `JsonRepository` zaten dosya yolunu dışarıdan alıyor. `build_services`,
  giriş yapan kullanıcıya göre doğru repository ile çağrılır.
- Giriş için Streamlit'in OIDC desteği (`st.login`) ya da bir kimlik sağlayıcı;
  parolalar asla düz metin saklanmaz (bcrypt/argon2).

## 2. Bulut senkronizasyonu ve veritabanı

**Neden yok:** Yerel JSON, tek kullanıcı ve birkaç bin işlem için yeterli ve
basit. Bulut, gizlilik ve sunucu maliyeti getirir.

**Nasıl eklenir:**
- Önce `SqliteRepository` (yerel, tek dosya, eşzamanlı yazma güvenliği) yazılır.
  `Repository` arayüzündeki `_load`, `_write`, `load_cpi`, `save_cpi`
  metotlarını uygulamak yeterlidir; servisler değişmez.
- Bulut için aynı arayüzle `PostgresRepository` ve bir API katmanı (FastAPI)
  yazılır. Çakışmaları çözmek için her kayda `updated_at` zaten var; "son
  yazan kazanır" ya da alan bazlı birleştirme uygulanabilir.
- On binlerce işlemde her kayıtta bütün dosyayı yazmak yerine yalnızca
  değişen satırlar yazılır (veritabanına geçişin asıl kazancı).

## 3. Mobil uygulama

**Neden yok:** Streamlit masaüstü tarayıcı için uygun; mobilde çalışır ama
yerel bir uygulama deneyimi sunmaz.

**Nasıl eklenir:** Çekirdek paket (`parapusula/`) Streamlit'e bağımlı
olmadığı için bir REST API'nin (FastAPI) arkasına konabilir. Mobil istemci
(Flutter ya da React Native) bu API'yi kullanır. Hızlı işlem girişi (tek
dokunuşla "kahve 85 ₺") mobilin asıl katkısı olur.

## 4. Gerçek banka API entegrasyonu

**Neden yok:** Bankaların açık bankacılık API'leri lisans, sözleşme ve
güvenlik denetimi gerektirir. Kullanıcının banka kimlik bilgilerini saklamak
ciddi bir sorumluluktur.

**Nasıl eklenir:**
- İçe aktarma zaten `RawStatement → ColumnMapping → PreviewRow → commit`
  hattından geçiyor. Bir banka API istemcisi, API yanıtını `RawStatement`'a
  çeviren yeni bir "okuyucu" olarak eklenir; mükerrer kontrolü,
  kategorilendirme ve önizleme olduğu gibi kullanılır.
- Kimlik bilgileri işletim sisteminin anahtar zincirinde (`keyring`) saklanır,
  veri dosyasına yazılmaz.

## 5. Döviz ve çoklu para birimi

**Neden yok:** Hedef kitle Türkiye'deki öğrenciler; bütün tutarlar TL.

**Nasıl eklenir:**
- `Transaction`'a `currency` alanı (varsayılan "TRY") ve şema göçü
  (`migrations.py`'ye v1 → v2 adımı). `Settings.currency` alanı zaten var.
- Kurlar için `tufe.json`'a benzer bir `kurlar.json` (kullanıcı girer ya da
  içe aktarır).
- Analizler "ana para birimine çevrilmiş" tutarlarla çalışır. Kuruş gibi en
  küçük birim kuralı korunur (ör. sent).

## 6. Makine öğrenmesiyle kategorilendirme

**Neden yok:** Tek bir kullanıcının verisi az; kurallar açıklanabilir ve
test edilebilir.

**Nasıl eklenir:**
- Kullanıcının elle düzelttiği her içe aktarma satırı etiketli bir örnektir
  (açıklama → kategori). Yeterli örnek biriktiğinde açıklamalardan karakter
  n-gram TF-IDF + lojistik regresyon gibi küçük, yerel bir model eğitilebilir.
- `Categorizer` arayüzü korunur: önce kurallar, kural eşleşmezse model,
  modelin güveni düşükse "Diğer". Böylece açıklanabilirlik kaybolmaz.
- Önizlemede modelin önerisi "tahmini" olarak işaretlenir.

## 7. İnternetten otomatik veri çekme (TÜFE dahil)

**Neden yok:** Spesifikasyon gereği; ayrıca resmî veriyi bir web sayfasından
kazımak kırılgandır ve verinin doğruluğu garanti edilemez.

**Nasıl eklenir:** TÜİK ya da TCMB EVDS'nin resmî API'si (anahtar gerektirir)
için bir istemci yazılır. Gelen değerler `InflationService.set_values` ile
kaydedilir ve kaynak alanına API adı ve çekilme tarihi yazılır. Kullanıcı yine
onay verir; otomatik güncelleme isteğe bağlı olur.

## 8. Daha küçük iyileştirmeler

| Fikir | Nasıl |
|---|---|
| Bütçe önerisi | Son 3 ayın kategori ortalamalarının %90'ını başlangıç limiti olarak önermek (`next_month_forecast` zaten var) |
| Bildirimler | Düzenli ödemeden bir gün önce masaüstü bildirimi (ayrı bir zamanlayıcı süreç gerekir) |
| Fiş fotoğrafı | OCR ile fişten tutar ve işyeri okuma; içe aktarma hattına yeni bir okuyucu |
| Paylaşılan harcamalar | Ev arkadaşlarıyla bölünen faturalar için "borç/alacak" takibi |
| Daha zengin tahmin | Mevsimsellik (dönem başı kitap masrafı, yaz tatili) için geçen yılın aynı ayını da hesaba katmak |
| Erişilebilirlik | Bütçe çubuklarında renge ek olarak desen (aşım şimdiden "X aşıldı" metniyle, öneri dereceleri simgeyle de belirtiliyor); grafikler için ekran okuyucu etiketleri |
| Dışa aktarma | Aylık raporu PDF olarak indirme |
