# Gelecek çalışmalar

Bilinçli olarak kapsam dışı bırakılanlar ve nasıl eklenebilecekleri.
Katmanlı mimari sayesinde bunların çoğu mevcut kodu bozmadan eklenebilir.

## 1. Çoklu kullanıcı ve giriş sistemi

**Telefon sürümünde yapıldı:** her kişinin parolalı hesabı ve ayrı defteri vardır
(`server/accounts.py`). Masaüstü sürümü bilinçli olarak tek kişiliktir.

**Masaüstünde bugün ne var:** Canlı sürümde (`PARAPUSULA_PUBLIC_DEMO=1`) her ziyaretçi
kendi bellek içi demo kopyasıyla çalışır; ziyaretçiler birbirinin verisini
görmez ama veri kalıcı değildir.

**Sıradaki adım:** Masaüstü sürümünün de aynı hesaba bağlanması. `build_repository()`
yerel dosya yerine `server/ledger.py` içindeki depoyu açar; servisler değişmez.

## 2. Bulut senkronizasyonu ve veritabanı

**Telefon sürümünde yapıldı:** SQLite ve PostgreSQL, FastAPI ve sürüm numarasıyla
çakışma çözümü (`server/ledger.py`).

**Sıradaki adım:**
- On binlerce işlemde her kayıtta bütün dosyayı yazmak yerine yalnızca
  değişen satırlar yazılır (veritabanına geçişin asıl kazancı).

## 3. Mobil uygulama

**Yapıldı:** PWA olarak (`public/`, `server/`; bkz. `telefon_surumu.md`).

**Sıradaki adımlar:**
- Android'de galeriden "Paylaş" ile fişi doğrudan ParaPusula'ya göndermek
  (`share_target`; iPhone henüz desteklemiyor).
- Fişteki ürünleri ayrı kategorilere bölmek (market fişindeki şampuan → Kişisel Bakım).
- Gerçek fişlerden oluşan bir ölçüm kümesi biriktirmek.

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
| Bildirim saati | Kullanıcının seçtiği saatte sabah bildirimi (ücretsiz planda günde tek zamanlanmış iş var) |
| Paylaşılan harcamalar | Ev arkadaşlarıyla bölünen faturalar için "borç/alacak" takibi |
| Daha zengin tahmin | Mevsimsellik (dönem başı kitap masrafı, yaz tatili) için geçen yılın aynı ayını da hesaba katmak |
| Erişilebilirlik | Bütçe çubuklarında renge ek olarak desen (aşım şimdiden "X aşıldı" metniyle, öneri dereceleri simgeyle de belirtiliyor); grafikler için ekran okuyucu etiketleri |
| Devreden para | Önceki aylardan kalan parayı günlük paya katmak için başlangıç bakiyesi girişi |
