# ParaPusula

Kısıtlı bütçeyle yaşayan üniversite öğrencileri için bütçe takip ve analiz
uygulaması. Aynı hesaplama kodunu kullanan iki sürümü vardır:

| | Telefon sürümü | Masaüstü sürümü |
|---|---|---|
| Nasıl açılır | **`telefon.bat`** ya da internetteki adresi | **`baslat.bat`** |
| Arayüz | PWA: iPhone ve Android'de ana ekrana kurulur | Streamlit, tarayıcıda |
| Öne çıkan | Fişi çekince tutarı kendisi yazar, bildirim gönderir, internetsiz açılır | Ayrıntılı analiz tabloları, kısma planı, TÜFE |
| Veri nerede | Kişiye özel hesapta: SQLite ya da PostgreSQL | Bilgisayarda JSON dosyası, internete gitmez |

İki sürüm arasında yedek dosyasıyla (JSON) veri taşınabilir.

ParaPusula üç soruya cevap verir:

1. **Param nereye gidiyor?** Gelir ve giderleri kategori bazında kaydeder,
   banka ekstresini içe aktarır, harcamaları grafiklerle analiz eder.
2. **Ay sonunu getirebilecek miyim?** Kategori bütçeleri, düzenli ödemeler ve
   bugünkü harcama hızına göre ay sonu tahmini sunar.
3. **Nereden kısabilirim?** Kural tabanlı öneri motoru, verine bakarak somut
   ve Türkçe öneriler üretir.

## Telefon sürümü

- **Fiş okuma.** Fotoğraftaki yazıları telefonun içinde çalışan bir model okur; tutar,
  tarih, mağaza ve kategori dolar, kullanıcı onaylar. Fotoğraf telefondan çıkmaz.
- **Bildirim.** Limite yaklaşınca ve aşınca, düzenli ödemeden bir gün önce, ay sonunda
  açık görününce. Uygulama kapalıyken de gelir.
- **PWA.** Mağazaya gerek kalmadan iPhone'da ana ekrana eklenir, tam ekran açılır.
- **İnternetsiz.** Son kayıtlar görünür, yeni harcama bağlantı gelince gönderilir.
- **Çift kayıt önleme.** Fişle girilen alışveriş sonra banka ekstresinde de çıkarsa ikinci
  kez yazılmaz.

<img src="public/img/ekran-ozet.png" width="240" alt="Özet ekranı: bugünün payı ve pusula"> <img src="public/img/ekran-fis.png" width="240" alt="Fiş onay ekranı: okunan tutar, tarih ve mağaza">

Ayrıntılar: [docs/telefon_surumu.md](docs/telefon_surumu.md). Kalıcı adres almak için:
[docs/yayinlama.md](docs/yayinlama.md).

## Özellikler (masaüstü sürümü)

| Alan | Neler var |
|---|---|
| Günlük pay | "Bugün ne kadar harcayabilirim?": gelir, düzenli ödemeler ve kalan güne göre bugünün payı; hedeflere ayrılacak para düşülünce kalan pay |
| İşlemler | Ekleme, düzenleme, silme (onaylı); tarih, tür, kategori, ödeme yöntemi, tutar aralığı ve açıklama filtreleri (Türkçe karakterlere duyarsız arama); filtrelenen satırların toplamı; CSV dışa aktarma |
| Bütçeler | Kategori bazlı aylık limitler, önceki aydan otomatik devralma, "geçen ayı kopyala", son 3 ayın harcamasından **limit önerisi**, limit/harcanan/kalan/yüzde tablosu ve yatay çubuk grafik, Özet'te bugünün yerini de gösteren ilerleme çubukları, bütçe/gelir oranı |
| Düzenli ödemeler | Aylık, haftalık, yıllık kurallar; vadesi gelenler uygulama açılışında otomatik ve **tekrarsız** oluşturulur; sabit gider yükü |
| Hedefler | Birikim hedefleri, katkılar, kalan tutar, gereken aylık tutar, son 3 ayın hızına göre tahmini bitiş tarihi |
| Analiz | Kategori dağılımı, aylık trend, kategori × ay tablosu ve değişim, haftanın günleri, ısı haritası, en büyük 10 harcama, tasarruf oranı, gelecek ay tahmini, enflasyona göre reel harcama, olağandışı harcamalar, **aylık PDF raporu** |
| Öneriler | 15 kurallı öneri motoru (bütçe aşımı, ay sonu açığı, olağandışı harcama, hafta sonu harcaması, küçük ama sık harcamalar, hedef durumu…) |
| Kısma planı | Bir kategoriyi kısmanın ay sonuna, yıllık birikime ve hedeflerin bitişine etkisi |
| Ekstre yükle | CSV ve XLSX ekstre; kodlama ve ayırıcı algılama; tablodan önceki hesap bilgisi satırlarını atlama; sütun eşleme; anahtar kelime kurallarıyla otomatik kategori; mükerrer satırların ve düzenli ödemeyle zaten girilmiş kayıtların çift sayılmaması; düzeltmeden kural oluşturma |
| Güvenlik | Atomik dosya yazma, her kayıttan önce zaman damgalı yedek (son 10), bozuk dosyada en yeni yedekten otomatik kurtarma, iki sekme açıkken veri kaybını önleme, başarısız kayıtta geri alma, şema sürümü ve göç zinciri |

> **Hedef katkıları işlem değildir.** Bir hedefe katkı eklemek, işlem listesine
> gider yazmaz; yalnızca biriken paranın hangi hedefe ayrıldığını kaydeder.
> Para zaten hesabındadır; katkı onun "etiketidir". Böylece giderler
> şişmez ve tasarruf oranı çarpıtılmaz.

## Ekran görüntüleri

Sunumdan önce demo verisiyle aşağıdaki ekran görüntülerini alıp
`docs/img/` klasörüne koyabilirsin:

| Dosya | Sayfa | Gösterilecek bölüm |
|---|---|---|
| `docs/img/panel.png` | Özet | Bugünün payı, ay sonu tahmini, bütçe çubukları |
| `docs/img/analiz.png` | Analiz → Kategoriler | Kategori dağılımı ve kategori × ay tablosu |
| `docs/img/oneriler.png` | Öneriler | Önem derecesine göre gruplanmış öneriler |
| `docs/img/ice_aktar.png` | Ekstre yükle | `sample_data/ornek_ekstre.csv` önizlemesi |

## Kurulum

Gereksinim: **Python 3.11 veya üstü** (3.12 ile geliştirildi; temiz kurulum 3.11 ve
3.12'de denendi). numpy 2.5 Python 3.12 istediği için `requirements.txt` 3.11'de
otomatik olarak numpy 2.4.6'yı seçer.

### Windows (PowerShell)

```powershell
cd ParaPusula
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> PowerShell betik çalıştırmayı engellerse bir kez şunu çalıştır:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### macOS / Linux

```bash
cd ParaPusula
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Çalıştırma

Windows'ta kurulumdan sonra çift tıklamak yeterli: telefon sürümü için **`telefon.bat`**,
masaüstü sürümü için **`baslat.bat`**. Komut satırından:

```bash
python -m server                       # telefon sürümü; karekod sayfasını açar
python scripts/generate_demo_data.py   # isteğe bağlı: masaüstü için 6 aylık demo verisi
streamlit run app.py                   # masaüstü sürümü
```

Tarayıcı kendiliğinden açılır (açılmazsa `http://localhost:8501`). Hiç veri
yoksa karşılama ekranı "Demo verisini yükle" düğmesini sunar.

## Demo verisi

Demo, **Ayşe** personasına göre üretilir: 20 yaşında, bilgisayar mühendisliği
2. sınıf öğrencisi; yurtta kalıyor; aile harçlığı, KYK bursu ve hafta sonu
kafe işi geliri var. Veri, betiğin çalıştırıldığı günden geriye 6 ayı kapsar;
böylece demo her zaman güncel görünür.

```bash
python scripts/generate_demo_data.py --months 6 --seed 42
```

| Seçenek | Anlamı |
|---|---|
| `--months` | Kaç ay geriye gidileceği (3-24, varsayılan 6) |
| `--seed` | Rastgelelik tohumu; aynı tohum ve aynı gün her zaman aynı veriyi verir |
| `--data-file` | Verinin yazılacağı dosya (varsayılan `data/parapusula.json`) |
| `--tufe-ornek` | Örnek TÜFE dosyasını `sample_data/tufe_ornek.json` olarak yeniden üretir |

Mevcut veri varsa üzerine yazılmadan önce `data/backups/` klasörüne yedeklenir.
Aynı işlem uygulamada **Ayarlar → Veri ve yedekler → Demo verisini yükle** ile de yapılabilir.

Demoya bilinçli olarak yerleştirilmiş durumlar:

- 2 ay önce 12.500 ₺'lik telefon ekranı değişimi (olağandışı işlem)
- Geçen ay 1.850 ₺'lik doğum günü yemeği (olağandışı işlem)
- 3 ay önce konser bileti (eğlence bütçesi aşılır)
- Her ay bir taksi yolculuğu daha (ulaşım harcaması aydan aya artar)
- Biri geride, biri yolunda iki birikim hedefi

> **TÜFE verisi hakkında:** `sample_data/tufe_ornek.json` **yapay** bir seridir
> (100'den başlayıp her ay %2 artar) ve `"is_sample": true` olarak işaretlidir.
> TÜİK verisi değildir. Gerçek analiz için **Ayarlar → TÜFE** sekmesinden
> TÜİK'in yayımladığı endeks değerlerini gir ya da `ay;endeks` sütunlu bir CSV
> içe aktar.

## Testler ve kod kalitesi

```bash
pytest          # 530+ test; parapusula/ ve server/ kapsamı en az %85 olmalı (şu an ~%98)
ruff check .    # lint
ruff format .   # biçimlendirme
```

Testler gerçek `data/` klasörüne dokunmaz: depolama testleri `tmp_path`,
arayüz duman testleri bellek içi repository kullanır. Kapsam eşiği
`pyproject.toml` içinde `--cov-fail-under=85` ile zorunludur. Arayüz
(`ui/`) kapsam hesabının dışındadır ama her sayfa `tests/test_ui_smoke.py`
içinde demo verisiyle ve boş veriyle Streamlit `AppTest` aracılığıyla açılır;
`tests/test_ui_flows.py` ise düğmelere basıp formları doldurarak onaylı silme,
demo yükleme ve sıfırlama gibi akışları uçtan uca dener.

Telefon sürümünün testleri `test_receipts.py` (fiş çözümleme), `test_notices.py`
(bildirim kuralları), `test_server_*.py` (hesap, defter, bildirim gönderimi) ve
`test_public_files.py` (arayüz dosyaları ve yayın ayarları) içindedir. Sunucu testleri
geçici bir SQLite dosyasıyla çalışır; `PARAPUSULA_TEST_POSTGRES` değişkenine bir adres
verilirse aynı testler PostgreSQL ile yapılır.

## Klasör yapısı

```text
ParaPusula/
├── app.py                      # Streamlit giriş noktası ve sayfa yönlendirme
├── parapusula/                 # Çekirdek paket (streamlit içe aktarmaz)
│   ├── config.py               # Yollar, sınırlar ve bütün eşik değerleri
│   ├── exceptions.py           # Özel hata sınıfları (Türkçe kullanıcı mesajlı)
│   ├── enums.py, models.py     # Veri modelleri ve doğrulama
│   ├── plans.py                # Düzenli işlem ve hedef modelleri
│   ├── app_data.py             # Bütün uygulama verisi (AppData) ve ayarlar
│   ├── defaults.py             # Varsayılan kategoriler ve önerilen kurallar
│   ├── validation.py           # Ortak doğrulama fonksiyonları
│   ├── logging_setup.py        # logs/app.log, RotatingFileHandler
│   ├── utils/                  # money, dates, text (Türkçe biçim ve normalizasyon)
│   ├── storage/                # Repository arayüzü, JSON ve bellek içi gerçekleştirmeler, göçler
│   ├── services/               # İş kuralları: işlem, kategori, bütçe, analiz, tahmin, günlük pay, PDF raporu…
│   ├── insights/               # Öneri motoru: bağlam, kayıt defteri, motor ve 15 kural
│   ├── receipts/               # Fiş metninden tutar, tarih, mağaza ve kategori çıkarma
│   └── demo/                   # Ayşe demo verisi üreteci ve örnek TÜFE
├── server/                     # Telefon sürümünün sunucusu (FastAPI)
├── public/                     # Telefon arayüzü (HTML, CSS, JavaScript) ve okuma modelleri
├── ui/                         # Streamlit arayüzü
│   ├── pages/                  # panel, islemler, butceler, analiz, oneriler, kisma_plani,
│   │                           # duzenli_islemler, hedefler, ice_aktar, ayarlar
│   ├── components.py, charts.py, state.py, settings_*.py
├── scripts/                    # demo verisi üreteci, telefon önbellek listesi
├── telefon.bat, baslat.bat     # çift tıklayarak açma
├── vercel.json                 # yayın ayarları
├── sample_data/                # ornek_ekstre.csv, tufe_ornek.json (yapay)
├── tests/                      # pytest testleri
├── docs/                       # mimari, kararlar, algoritmalar, kod turu, sunum rehberi
├── data/                       # Kullanıcı verisi (git'e eklenmez)
└── logs/                       # Uygulama günlüğü (git'e eklenmez)
```

## Belgeler

| Belge | İçerik |
|---|---|
| [docs/telefon_surumu.md](docs/telefon_surumu.md) | Telefon sürümü: fiş okuma, bildirim, güvenlik |
| [docs/yayinlama.md](docs/yayinlama.md) | Telefonda deneme ve internete koyma adımları |
| [docs/mimari.md](docs/mimari.md) | Katmanlar, Mermaid diyagramları, tasarım desenleri |
| [docs/kararlar.md](docs/kararlar.md) | Mühendislik kararları, alternatifler ve gerekçeleri |
| [docs/algoritmalar.md](docs/algoritmalar.md) | Bütün formüller ve sayısal örnekler |
| [docs/kod_turu.md](docs/kod_turu.md) | Kodu ilk kez okuyan biri için rehber |
| [docs/sunum_rehberi.md](docs/sunum_rehberi.md) | Slayt taslağı, canlı demo senaryosu, olası sorular |
| [docs/gelecek_calismalar.md](docs/gelecek_calismalar.md) | Kapsam dışı bırakılanlar ve nasıl eklenebilecekleri |

## Veri nerede?

| Dosya | İçerik |
|---|---|
| `data/parapusula.json` | Bütün kategoriler, işlemler, bütçeler, düzenli işlemler, hedefler, kurallar |
| `data/tufe.json` | Kullanıcının girdiği TÜFE değerleri (yoksa örnek veri kullanılır) |
| `data/backups/` | Her kayıttan önce alınan zaman damgalı yedekler (son 10) |
| `data/mobil.db` | `telefon.bat` ile çalışan telefon sürümünün hesapları ve kayıtları |
| `logs/app.log` | Uygulama günlüğü |

Veri klasörü `PARAPUSULA_DATA_DIR`, günlük klasörü `PARAPUSULA_LOG_DIR` ortam
değişkeniyle değiştirilebilir. `PARAPUSULA_PUBLIC_DEMO=1` verilirse hiçbir şey
diske yazılmaz (aşağıdaki "Masaüstü sürümünü canlıya alma" bölümüne bak).

## Masaüstü sürümünü canlıya alma (Streamlit Community Cloud)

Telefon sürümünün yayınlanması ayrı anlatılır: [docs/yayinlama.md](docs/yayinlama.md).
Masaüstü sürümü ücretsiz olarak `https://<ad>.streamlit.app` adresinde yayınlanabilir.

1. Projeyi GitHub'a yükle (`app.py` deponun kökünde olmalı).
2. [share.streamlit.io](https://share.streamlit.io) adresine GitHub hesabınla gir →
   **Create app** → depoyu, `main` dalını ve ana dosya olarak `app.py`'yi seç.
3. **Advanced settings** içinde Python sürümü olarak **3.12** seç ve **Secrets**
   kutusuna şu satırı yaz:

   ```toml
   PARAPUSULA_PUBLIC_DEMO = "1"
   ```

4. **Deploy**. İlk kurulum birkaç dakika sürer; sonra adres paylaşılabilir.

**Neden `PARAPUSULA_PUBLIC_DEMO`?** Yerelde bütün veri tek bir JSON dosyasında
durur. Herkese açık bir sunucuda bu dosyayı bütün ziyaretçiler paylaşırdı: biri
"Tüm veriyi sıfırla"ya basınca herkesin verisi giderdi. Ayrıca bulut sunucusu
her yeniden başladığında dosya sıfırlanır. Bu bayrak açıkken her ziyaretçi
Ayşe'nin demo verisiyle dolu, **kendine ait bellek içi bir kopya** alır;
yaptığı değişiklikler yalnızca o sekmede kalır ve sayfa kapanınca silinir. Kenar
çubuğunda bunu belirten kısa bir not görünür.

Ücretsiz planda uygulama uzun süre ziyaret edilmezse uyku moduna geçer; ilk
açılışta "uyandır" düğmesine basmak gerekir ve yaklaşık bir dakika sürer.

## Görünüm ve fontlar

Tema `.streamlit/config.toml` içinde tanımlıdır (açık ve koyu mod). Bütün
uygulamada tek yazı ailesi vardır: Archivo. Rakamları eşit genişlikte olduğu için
tutarlar alt alta hizalanır. Yazı tipi `static/fonts/`, logo ve sekme simgesi
`static/img/` klasöründen yerel olarak sunulur; uygulama açılırken başka bir
sunucuya istek gitmez. Archivo, SIL Open Font License 1.1 ile dağıtılır; lisans
metni `static/fonts/OFL-Archivo.txt` dosyasındadır.

Telefon sürümünde kullanılan modellerin ve kütüphanelerin lisansları `public/models/`,
`public/vendor/` ve `public/img/` klasörlerindedir.
