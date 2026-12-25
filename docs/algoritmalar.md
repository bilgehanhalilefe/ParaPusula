# Algoritmalar

Bütün formüller, eşikler ve küçük sayısal örnekler. Eşik değerleri
`parapusula/config.py` içinde sabit olarak durur. Tutarlar kodda kuruş
cinsinden tam sayıdır; buradaki örnekler okunaklı olsun diye TL ile yazıldı.

---

## 1. Tutar ayrıştırma ve biçimlendirme (`utils/money.py`)

**Ayrıştırma kuralları** (`parse_amount`):

| Giriş | Kural | Sonuç (kuruş) |
|---|---|---|
| `1234` | Tam sayı | 123400 |
| `1234,5` | Yalnızca virgül → ondalık | 123450 |
| `1.234,56` | Nokta ve virgül birlikte → sondaki ondalık | 123456 |
| `1234.56` | Yalnızca nokta, binlik gruplama değil → ondalık | 123456 |
| `1.234` | Yalnızca nokta, geçerli binlik gruplama → binlik | 123400 |
| `12.50` | Yalnızca nokta, binlik gruplama değil → ondalık | 1250 |
| `1 234,56 ₺` | Boşluk, ₺ ve TL atılır | 123456 |
| `12,345` | 3 ondalık basamak → **hata** | — |
| `abc`, `-5` | Geçersiz ya da negatif → **hata** | — |
| `0` | Ayrıştırılır; işlem kaydedilirken model "tutar sıfırdan büyük olmalı" hatası verir | 0 |

**Biçimlendirme:** `format_amount(123456)` → `"1.234,56 ₺"`;
`format_percent(Decimal("0.35"))` → `"%35"`; negatif oran `"-%12"`.

**Yuvarlama:** Bölme sonuçları `ROUND_HALF_UP` ile kuruşa yuvarlanır
(0,5 kuruş yukarı). Örnek: 100,00 ₺ / 3 = 33,333… → 33,33 ₺; 0,125 ₺ → 0,13 ₺.

## 2. Aylık özet ve değişim

```
net            = gelir − gider
tasarruf oranı = net / gelir          (gelir = 0 ise "hesaplanamaz")
aylık değişim  = (bu ay − geçen ay) / geçen ay   (geçen ay = 0 ise "yeni")
```

**Örnek:** Gelir 17.600 ₺, gider 15.300 ₺ → net 2.300 ₺, tasarruf oranı
2.300 / 17.600 = %13. Market gideri 2.000 ₺'den 2.700 ₺'ye çıktıysa değişim
(2.700 − 2.000) / 2.000 = **+%35**. Geçen ay market gideri 0 ise "yeni" etiketi
gösterilir.

**Yarım kalan ay:** İçinde bulunulan ay, geçen ayın **aynı dönemiyle**
karşılaştırılır. Ayın 17'sinde, bu ayın 1-17 günleri geçen ayın 1-17
günleriyle karşılaştırılır (`monthly_summary(..., until_day=17)`).

## 3. Ay sonu tahmini (`services/forecast.py`)

Yalnızca içinde bulunulan ay için:

```
düzenli      = bu ay vadesi gelmiş + ay sonuna kadar vadesi gelecek düzenli giderler
değişken     = bu ay şimdiye kadarki düzenli olmayan giderler
günlük hız   = (değişken − tek seferlik harcamalar) / geçen gün sayısı
               (geçen gün < 5 ise: önceki 3 ayın değişken gideri / o ayların gün sayısı)
tahmini gider = düzenli + değişken + günlük hız × kalan gün
tahmini net   = (şimdiye kadarki gelir + ay sonuna kadar vadesi gelecek düzenli gelirler)
                − tahmini gider
```

**Örnek (Ayşe, 30 günlük bir ayın 10'u):**

| Kalem | Hesap | Tutar |
|---|---|---|
| Düzenli gider | yurt 5.000 + telefon 450 (vadesi geldi) + müzik 109 + video 230 (gelecek) | 5.789 ₺ |
| Değişken gider | 1-10 arası market, kafe, ulaşım… | 3.000 ₺ |
| Günlük hız | 3.000 / 10 | 300 ₺ |
| Tahmini gider | 5.789 + 3.000 + 300 × 20 | 14.789 ₺ |
| Gelir | harçlık 9.000 + KYK 4.000 + 1 pazar ücreti 1.400 | 14.400 ₺ |
| Gelecek düzenli gelir | 3 pazar × 1.400 | 4.200 ₺ |
| **Tahmini net** | 14.400 + 4.200 − 14.789 | **+3.811 ₺** |

Mesaj: "Bu hızla ay sonunu **3.811,00 ₺** artıyla kapatacaksın."

**Neden ay başında geri dönüş var?** Ayın 2'sinde tek bir 400 ₺'lik market
alışverişi günlük hızı 200 ₺ gösterir ve tahmini çarpıtır. İlk 5 günde son 3
ayın ortalaması daha güvenilirdir.

### 3.1 Tek seferlik harcamalar

```
işlem tek seferliktir  ⇔  tutar × gün sayısı > 7 × diğer değişken harcamaların toplamı
```

Yani bir işlem, tek başına bir haftalık olağan harcamayı aşıyorsa günlük hıza
katılmaz (gider toplamında kalır). Bu ay ile önceki 3 ay birlikte
değerlendirilir; en az 5 başka işlem yoksa karar verilmez.

**Örnek:** Ayın ilk 8 gününde günde 200 ₺ harcandı, 8. gün 12.500 ₺'lik telefon
tamiri yapıldı. Eski hesap tamiri her gün tekrarlanacak sayıp 52.875 ₺ öngörüyordu.
Yeni hesap: 1.600 + 12.500 + 200 × 22 = **18.500 ₺**.

## 4. Gelecek ay tahmini: ağırlıklı hareketli ortalama

```
tahmin(kategori) = Σ ağırlıkᵢ × değişken giderᵢ / Σ ağırlıkᵢ  +  gelecek ayın düzenli giderleri
ağırlıklar (en yeniden eskiye): 0,5 / 0,3 / 0,2
```

- İçinde bulunulan ay tamamlanmadığı için kullanılmaz; son 3 **tam** ay kullanılır.
- Verisi olmayan aylar atlanır, kalan ağırlıklar toplamı 1 olacak şekilde ölçeklenir.
- En az 2 aylık veri gerekir.
- Tek seferlik harcamalar (bkz. 3.1) ortalamaya katılmaz; haftanın günleri ortalamasında
  da aynı kural geçerlidir.

**Örnek:** Market (en yeniden eskiye) 3.000, 2.600, 2.800 ₺ →
0,5 × 3.000 + 0,3 × 2.600 + 0,2 × 2.800 = 1.500 + 780 + 560 = **2.840 ₺**.
Yalnızca 2 ay varsa (3.000 ve 2.600) ağırlıklar 0,5/0,8 = 0,625 ve 0,3/0,8 =
0,375 olur → 1.875 + 975 = **2.850 ₺**. Yurt kategorisine düzenli kuraldan 5.000 ₺
doğrudan eklenir.

## 5. Olağandışı harcama tespiti (`services/anomaly.py`)

Düzenli işlemler hariç tutulur (kira her ay aynıdır, aykırı değer değildir).

### 5.1 İşlem düzeyi: robust z-skoru

```
geçmiş = aynı kategorideki, işlemden ÖNCEKİ son 6 ayın harcamaları
geçmiş < 8 işlem ise değerlendirme yapılmaz
medyan = geçmişin medyanı
MAD    = medyan(|xᵢ − medyan|)
z      = 0,6745 × (x − medyan) / MAD
olağandışı ⇔ z > 3,5  VE  x ≥ 1,5 × medyan
MAD = 0 ise IQR yöntemi: olağandışı ⇔ x > Q3 + 1,5 × (Q3 − Q1)  VE  x ≥ 1,5 × medyan
```

**Örnek:** Yemek & Kafe geçmişi (TL): 150, 160, 165, 170, 175, 180, 185, 190, 200, 210.

- Medyan = (175 + 180) / 2 = **177,5**
- Sapmalar: 27,5 · 17,5 · 12,5 · 7,5 · 2,5 · 2,5 · 7,5 · 12,5 · 22,5 · 32,5
  → sıralı ortadaki iki değer 12,5 ve 12,5 → **MAD = 12,5**

| Yeni harcama | z | ≥ 1,5 × medyan (266,25)? | Sonuç |
|---|---|---|---|
| 1.850 ₺ (doğum günü yemeği) | 0,6745 × 1.672,5 / 12,5 = **90,3** | Evet | 🔍 Olağandışı |
| 260 ₺ | 0,6745 × 82,5 / 12,5 = **4,45** | Hayır | Normal (pratikte önemsiz) |
| 230 ₺ | 0,6745 × 52,5 / 12,5 = **2,83** | Hayır | Normal |

**Neden 0,6745?** Normal dağılımda MAD ≈ 0,6745 × σ'dır. Bu katsayı, robust
skoru alışılmış z-skoru ölçeğine getirir. **Neden 3,5?** Iglewicz ve
Hoaglin'in (1993) önerdiği eşiktir.

**IQR örneği (MAD = 0):** Geçmiş 100, 100, 100, 100, 100, 100, 120, 150 →
medyan 100, sapmaların yarısından fazlası 0 olduğu için MAD = 0. Q1 = 100,
Q3 = 105 (doğrusal ara değer), IQR = 5 → üst sınır 105 + 7,5 = 112,5. 200 ₺'lik
harcama hem sınırı hem 1,5 × 100 = 150 ₺'yi aştığı için olağandışıdır.

**Neden klasik z-skoru değil?** Geçmişte bir kez 2.000 ₺ harcanmışsa ortalama
ve standart sapma şişer, yeni bir 1.500 ₺'lik harcama "normal" görünür
(maskeleme). Medyan ve MAD buna dayanıklıdır.

### 5.2 Kategori-ay düzeyi

```
geçmiş  = kategorinin önceki en fazla 6 aylık toplamları (veri girilmeye başlanan aydan sonra;
          harcama olmayan aylar 0)
geçmiş < 4 ay ise değerlendirme yapılmaz
olağandışı ⇔ bu ayın toplamı > ortalama + 2 × örneklem standart sapması
```

**Örnek:** Ulaşım geçmişi 400, 450, 500, 450 ₺ → ortalama 450, standart sapma
√((50² + 0² + 50² + 0²) / 3) = √1.666,7 ≈ 40,8 → eşik 450 + 81,6 = **531,6 ₺**.
Bu ay 600 ₺ ise işaretlenir.

## 6. Enflasyon düzeltmesi (`services/inflation.py`)

```
reel tutar = nominal × TÜFE[baz ay] / TÜFE[ay]
varsayılan baz ay = TÜFE verisi olan en son ay
TÜFE değeri olmayan aylar, not düşülerek hesaba katılmaz
```

**Örnek:** Ocak gideri 10.000 ₺, Haziran gideri 11.000 ₺. TÜFE Ocak = 100,
Haziran = 112, baz ay Haziran.

- Ocak'ın Haziran fiyatlarıyla reel değeri: 10.000 × 112 / 100 = **11.200 ₺**
- Haziran'ın reel değeri: 11.000 × 112 / 112 = 11.000 ₺
- Nominal değişim: +%10. Reel değişim: (11.000 − 11.200) / 11.200 = **−%1,8**

Cümle: "Ocak 2026 – Haziran 2026 arasında aylık gider nominalde %10,0 arttı,
reelde %1,8 azaldı." Yani harcama tutarı artmış görünse de, fiyatlar daha çok
arttığı için gerçekte daha az şey satın alınmıştır.

Analiz sayfasında yarım kalan ay bu karşılaştırmaya katılmaz.

## 7. Haftanın günleri ve hafta sonu oranı

```
ortalama günlük harcama(gün) = o güne denk gelen toplam harcama / dönemde o günden kaç tane olduğu
hafta sonu oranı = hafta sonu ortalaması / hafta içi ortalaması
```

Bölen **gün sayısıdır, işlem sayısı değil.** Düzenli işlemler hariçtir.

**Örnek:** 30 günlük bir ayda 4 pazartesi var ve pazartesileri toplam 400 ₺
harcanmış → 100 ₺/gün. 5 cumartesi ve 4 pazar var, hafta sonu toplam 2.700 ₺ →
2.700 / 9 = 300 ₺/gün. Hafta içi 21 günde 2.100 ₺ → 100 ₺/gün. Hafta sonu
oranı = 300 / 100 = **3,0** (≥ 1,5 olduğu için öneri üretilir).

İşlem sayısına bölseydik, pazartesi 10 tane 40 ₺'lik kahve alan biri
"ortalama 40 ₺" görürdü. Oysa o gün aslında 400 ₺ harcamıştır.

## 8. Bütçe düzeyleri

```
kullanım oranı = harcanan / limit
oran < uyarı eşiği (varsayılan %80)  → yeşil
uyarı eşiği ≤ oran ≤ %100            → sarı (limite yaklaşıldı)
oran > %100                          → kırmızı (aşıldı)
```

**Örnek:** Market limiti 3.000 ₺. 2.100 ₺ (%70) → yeşil; 2.400 ₺ (%80) → sarı;
3.000 ₺ (%100) → sarı; 3.150 ₺ (%105) → kırmızı.

**Devralma:** Aralık için bütçe kaydedilmemişse, bütçesi olan en son önceki
ayın limitleri geçerlidir.

**Anlık uyarı:** Gider eklenince uyarı yalnızca düzey kötüleştiyse verilir
(yeşilden sarıya, sarıdan kırmızıya). Zaten kırmızı olan kategoride her
harcamada tekrar uyarılmaz.

## 9. Düzenli işlemler

**Gerçekleşme tarihleri:**
- Aylık: her ayın `day`'i; ay daha kısaysa ayın son günü (31 → 28 Şubat, 30 Nisan).
- Haftalık: `day` = ISO hafta günü (1 Pazartesi … 7 Pazar).
- Yıllık: başlangıç tarihinin ayında, `day`'inde.

**Aylık karşılık** (sabit gider yükü için):

```
aylık: tutar     haftalık: tutar × 52 / 12     yıllık: tutar / 12
sabit gider yükü = aktif düzenli giderlerin aylık karşılığı / ortalama aylık gelir
```

**Örnek:** Haftalık 1.400 ₺ → 1.400 × 52 / 12 = 6.066,67 ₺/ay. Ayşe'nin düzenli
giderleri 5.789 ₺/ay, ortalama geliri 19.000 ₺ → yük 5.789 / 19.000 = **%30,5**
(≥ %30 olduğu için uyarı üretilir).

**Ortalama aylık gelir:** Referans aydan önceki 3 aydan gelir girilmiş
olanların ortalamasıdır. Hiçbirinde gelir yoksa referans ayın geliri kullanılır.

**Tekrarsızlık:** Üretim `last_generated` tarihinden sonrasını kapsar ve aynı
(kural, tarih) için işlem zaten varsa atlanır.

## 10. Hedefler (`services/goal_service.py`)

```
kalan               = hedef − biriken
kalan ay            = bu aydan hedef ayına ay farkı (en az 1)
gereken aylık tutar = ⌈kalan / kalan ay⌉   (kuruşa yukarı yuvarlanır)
son 3 ayın hızı     = bu ay dahil son 3 aydaki katkılar / 3
tahmini bitiş       = bu ay + ⌈kalan / hız⌉ ay   (hız 0 ise tahmin yok)
durum: kalan = 0 → Tamamlandı
       hız ≥ gereken ve hedef tarihi geçmemiş → Yolunda
       değilse → Geride
```

**Örnek (Ayşe'nin laptop hedefi):** Hedef 45.000 ₺, biriken 6.000 ₺ → kalan
39.000 ₺. Aralık'tan Ağustos'a 8 ay → gereken 39.000 / 8 = **4.875 ₺/ay**. Son 3
ayda (Ekim, Kasım, Aralık) toplam 2.000 ₺ katkı → hız 666,67 ₺/ay < 4.875 →
**Geride**. Bu hızla ⌈39.000 / 666,67⌉ = 59 ay sürer.

## 11. Ekstre içe aktarma

**Mükerrer kontrolü:**

```
import_hash = sha256(tarih | işaretli tutar | normalize açıklama | tekrar sırası)
```

**Örnek:** Ekstrede 09.11.2026 tarihli iki ayrı "IETT OTOBUS −27,00" satırı
var. İlkinin tekrar sırası 0, ikincisinin 1 → iki farklı özet → **ikisi de
eklenir**. Aynı dosya tekrar yüklenince sıralar yine 0 ve 1 çıkar, ikisi de
kayıtlı özetlerle eşleşir → **ikisi de atlanır**.

**İşaret:** Eksi tutar gider, artı tutar gelirdir ("işaretleri ters çevir"
seçeneğiyle tersine döner). Borç/alacak sütunları varsa tutar = alacak − borç.

**Otomatik kategori:** Açıklama normalize edilir (Türkçe küçük harf + ASCII
katlama: "MİGROS" → "migros"). İçinde geçen anahtar kelimelerden önce
**önceliği** yüksek olan, eşitse **daha uzun** olan kazanır. Kuralın
kategorisi işlemin türüyle uyumlu olmalıdır. Hiçbiri eşleşmezse "Diğer".

**Örnek:** "GETIR YEMEK 3412". Kurallar: `getir` → Market (öncelik 5),
`getir yemek` → Yemek & Kafe (öncelik 20). İkisi de geçiyor; öncelik 20 > 5 →
**Yemek & Kafe**.

## 12. Öneri motoru (`insights/`)

**Akış:** `build_context()` bütün özetleri bir kez hesaplar → her kural
`evaluate(context)` ile 0 ya da daha fazla öneri döndürür → motor aynı `id`'li
önerilerden önceliği yüksek olanı tutar → (öncelik, önem derecesi, başlık)
sırasına göre azalan şekilde sıralar. Hata veren kural atlanır ve günlüğe yazılır.

| # | Kural (`rule_id`) | Tetiklenme koşulu | Önem | Öncelik |
|---|---|---|---|---|
| 1 | `category_increase` | Artış ≥ %25 **ve** artış tutarı ≥ bu ayın toplam giderinin %3'ü | Uyarı | 70 |
| 2 | `category_decrease` | Düşüş ≥ %25 **ve** düşüş tutarı ≥ geçen ayın toplam giderinin %3'ü | Olumlu | 35 |
| 3 | `budget_near_limit` | Uyarı eşiği ≤ kullanım ≤ %100 | Uyarı | 75 |
| 4 | `budget_exceeded` | Kullanım > %100 | Kritik | 95 |
| 5 | `month_end_deficit` | Bu ay için tahmini net < 0 | Kritik | 100 |
| 6 | `savings_rate_change` | Tasarruf oranı ≥ 5 yüzde puan değişti (bu ay için tahmini oran) | Olumlu / Uyarı | 45 / 65 |
| 7 | `weekend_spending` | Hafta sonu günlük ortalaması ≥ 1,5 × hafta içi | Bilgi | 50 |
| 8 | `small_frequent_expenses` | Gelirin %1'inden küçük (gelir yoksa kategori medyanının altında) harcamalar bir kategoride ≥ 10 adet **ve** kategori toplamının ≥ %30'u | Bilgi | 48 |
| 9 | `fixed_cost_load` | Düzenli giderlerin aylık karşılığı ≥ ortalama gelirin %30'u | Uyarı | 60 |
| 10 | `largest_expense` | Ayın düzenli olmayan en büyük harcaması | Bilgi | 30 |
| 11 | `unusual_spending` | Olağandışı işlem (en fazla 3) ya da olağandışı kategori toplamı | Uyarı | 80 / 72 |
| 12 | `real_spending_change` | Son iki tam ay arasında reel değişim ≥ %5 (artış uyarı, azalış olumlu) | Uyarı / Olumlu | 42 |
| 13 | `goal_status` | Her hedef: tamamlandı / yolunda / geride | Olumlu / Uyarı | 25 / 32 / 68 |
| 14 | `no_income` | Bu ay hiç gelir girilmemiş (geçmiş aylarda yalnızca gider varsa) | Uyarı | 85 |
| 15 | `other_category_share` | "Diğer" kategorisinin giderdeki payı ≥ %15 | Bilgi | 40 |

**Mesaj dili:** Değişken kelimelere (kategori adı, tutar, yüzde) ek
getirilmez, çünkü ünlü uyumu hatalı çıkar ("Ulaşım'e"). Kalıp:
"Ulaşım kategorisinde harcama geçen ayın aynı dönemine göre %35 arttı."

**Örnek (kural 8):** Aylık gelir 17.600 ₺ → "küçük" eşiği 176 ₺. Yemek &
Kafe'de 176 ₺'den küçük 14 harcama var, toplamları 1.400 ₺. Kategori toplamı
3.500 ₺ → pay %40. 14 ≥ 10 ve %40 ≥ %30 olduğu için öneri üretilir.

## 13. Türkçe metin normalizasyonu (`utils/text.py`)

```
turkish_lower:      İ → i, I → ı, sonra lower()
normalize_for_match: turkish_lower + ı→i, ş→s, ğ→g, ü→u, ö→o, ç→c + boşlukları sadeleştir
```

**Örnek:** "MIGROS", "MİGROS", "Migros" → hepsi `"migros"`. Aramada "sut"
yazmak "Süt" içeren açıklamayı bulur.

## 14. Günlük pay (`services/allowance.py`)

```
harcanabilir = (şimdiye kadarki gelir + ay içinde beklenen düzenli gelir)
               − bu ayın bütün düzenli giderleri − değişken harcama
günlük pay   = (harcanabilir + bugünkü değişken harcama) / kalan gün (bugün dahil)
bugün kalan  = günlük pay − bugünkü değişken harcama
```

**Örnek:** 20 Haziran. Gelir 5.000 ₺, yurt 1.500 ₺, değişken harcama 1.300 ₺ (100 ₺'si
bugün). Harcanabilir 2.200 ₺; günlük pay (2.200 + 100) / 11 = **209,09 ₺**; bugün
kalan **109,09 ₺**.

Bugünkü harcama paya geri eklenir, yoksa pay her kahveden sonra yeniden bölünür ve
gün içinde sabit bir hedef kalmazdı. Önceki aylardan devreden para hesaba katılmaz.

## 15. Limit önerisi ve kısma planı (`services/planning.py`)

```
önerilen limit = medyan(son 3 tam ay: düzenli + değişken × (1 − kısma oranı)), 50 ₺'nin katına yukarı
aylık kazanç   = Σ olağan aylık değişken harcama × kısma oranı
bu ay kazanç   = günlük hız × kalan gün × (kısılan tutar / toplam olağan harcama)
hedef süresi   = ⌈kalan / (son 3 ayın katkı hızı + aylık kazanç)⌉ ay
```

**Örnek:** Market üç ayda 1.000, 1.100 ve 9.000 ₺ → medyan 1.100 ₺. %10 kısma ile
990 ₺, yuvarlanınca **1.000 ₺**. Ortalama alınsaydı tek olağandışı ay limiti
3.700 ₺'ye çıkarırdı.

## 16. Fiş çözümleme (`receipts/`)

**Satır dizme.** Eğik fotoğrafta "TOPLAM" ile karşısındaki tutar aynı yükseklikte değildir.
Yazının eğimi önce düzlemle (a + b·x + c·y), sonra yakındaki satırların sapmasıyla kestirilir;
her parça bu eğim izlenerek solundaki parçaya bağlanır.

**Tutar.** Her kanıt geçtiği sayıya puan verir, en çok puan alan sayı seçilir:

| Kanıt | Puan |
|---|---|
| GENEL TOPLAM, ÖDENECEK TUTAR | 5 |
| TOPLAM | 4 |
| Kart çekimi; nakit − para üstü; ara toplam − indirim; ürünlerin toplamı | 2,5 |
| POS satırındaki TUTAR | 2 |
| Nakit (para üstü yazmıyorsa) | 1,5 |
| ARA TOPLAM | 1 |

Toplam puan **6 ve üstüyse** tutar "kesin"dir; bu, etiketli bir satır ile en az bir bağımsız
kanıt demektir.

**Örnek:** TOPLAM 118,40 (4) + KREDİ KARTI 118,40 (2,5) + ürünler 118,40 (2,5) = 9 → kesin.
TOPLAM 113,40 (4) ama KREDİ KARTI 118,40 (2,5) → 113,40 seçilir, kesin sayılmaz, 118,40 da
gösterilir.

**Kaymış satırlar.** Çok buruşuk kâğıtta tutarlar bir satır kayabilir. Toplam bölümünde etiket
ve tutar sayısı eşitse sırayla da eşlenir; iki okumadan kanıtı tutarlı olan seçilir.

**Etiketler** benzerlikle tanınır (`T0PLAM` ≈ `TOPLAM`, oran ≥ 0,82). Sayıların içindeki
harfler rakama çevrilir (`118,4O` → `118,40`).

**Kategori** sırayla denenir: kullanıcının kuralı → bilinen marka → mağazanın türü
("eczanesi") → ürünler (tutarı büyük ürünün oyu ağırdır).

## 17. Harcama hızı: pusulanın ibresi (`services/pace.py`)

```
ay payı  = beklenen gelir − ayın bütün düzenli giderleri
beklenen = ay payı × geçen gün / ayın gün sayısı
sapma    = (değişken harcama − beklenen) / ay payı      (−1 ile 1 arasında)
```

Sapma ±0,04 içindeyse "Rotandasın"; üstündeyse ibre sağa, altındaysa sola yatar.

**Örnek:** Ay payı 6.000 ₺, 30 günlük ayın 15. günü → beklenen 3.000 ₺. Harcanan 4.200 ₺ ise
sapma (4.200 − 3.000) / 6.000 = 0,20: plandan hızlı.

## 18. Fiş, ekstre ve elle girişin çakışması

| Var olan kayıt | Yeni gelen | Aynı sayılması için |
|---|---|---|
| Fiş | Ekstre satırı | Tutar aynı, en çok 3 gün fark (kart harcaması ekstreye geç düşer) |
| Elle | Ekstre satırı | Tutar aynı, en çok 1 gün fark |
| Düzenli ödeme | Ekstre satırı | Tutar aynı, en çok 3 gün fark |
| Ekstre | Fiş | Tutar aynı, en çok 3 gün fark; kullanıcı uyarılır, karar onundur |

Eşleşme bire birdir: tek bir fiş, ekstredeki aynı tutarlı iki satırdan yalnızca birini karşılar.
