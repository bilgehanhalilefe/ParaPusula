# Kod turu

Bu rehber, ParaPusula'nın kodunu ilk kez okuyan biri için yazıldı. Önce
hangi dosyanın ne yaptığını, sonra bir işlemin formdan JSON dosyasına
yolculuğunu, en son da öneri motoruna yeni bir kuralın nasıl ekleneceğini
anlatır.

## Nereden başlamalı?

Önerilen okuma sırası:

1. `parapusula/utils/money.py`: Bütün projede para nasıl temsil ediliyor
   (kuruş, `int`)?
2. `parapusula/models.py`: Bir işlem, kategori, hedef neye benziyor? Hangi
   alanlar doğrulanıyor?
3. `parapusula/storage/base.py` ve `json_repository.py`: Veri nasıl okunup
   yazılıyor?
4. `parapusula/services/transaction_service.py`: En basit servis.
5. `parapusula/services/container.py`: Servisler nasıl bir araya geliyor?
6. `ui/pages/islemler.py`: Arayüz servisleri nasıl kullanıyor?
7. `parapusula/insights/`: Öneri motoru.

## Hangi dosya ne yapar?

### Çekirdek: `parapusula/`

| Dosya | Görevi |
|---|---|
| `config.py` | Dosya yolları, sınırlar ve **bütün eşik değerleri**. Bir eşiği değiştirmek istiyorsan buraya bak. |
| `exceptions.py` | `ParaPusulaError` ve alt sınıfları; her birinin Türkçe `user_message` alanı var. |
| `enums.py` | `TransactionKind` (gelir/gider), `PaymentMethod`, `TransactionSource`, `Frequency`; her birinin Türkçe `.label` alanı var. |
| `validation.py` | Ortak doğrulama fonksiyonları (`validate_amount`, `ensure_not_future`…) ve bütün verinin tutarlılık kontrolü (`validate_app_data`). |
| `models.py` | `Category`, `Transaction`, `CategorizationRule`. Her biri `__post_init__` içinde kendini doğrular ve `to_dict`/`from_dict` ile JSON'a dönüşür. `plans.py`'deki modelleri de yeniden dışa aktarır; bu yüzden bütün modeller `from parapusula.models import …` ile alınır. |
| `plans.py` | Geleceğe dönük modeller: `RecurringRule`, `Goal`, `GoalContribution` (`models.py` 300 satırı aşmasın diye ayrıldı). |
| `app_data.py` | `AppData`: bütün verinin kökü. Ayrıca `Settings` ve `CpiData`. |
| `defaults.py` | Varsayılan 18 kategori (renk ve simgeleriyle) ve önerilen anahtar kelime kuralları. |
| `logging_setup.py` | `logs/app.log`, boyutla dönen (`RotatingFileHandler`) günlük. |

### Fiş okuma: `parapusula/receipts/`

| Dosya | Görevi |
|---|---|
| `layout.py` | Fotoğrafta dağınık duran metin parçalarını fişteki satırlara dizer |
| `tokens.py` | Satırdaki tutar, tarih, saat ve etiketleri (TOPLAM, KDV…) tanır |
| `shops.py` | Mağaza adını düzeltir, marka ve ürünlerden kategori bulur |
| `invoice_code.py` | e-Arşiv faturanın karekodunu okur |
| `reader.py` | Kanıtları puanlayıp tutarı seçer; `ReceiptService` dışarıya açılan sınıftır |

### Yardımcılar: `parapusula/utils/`

| Dosya | Görevi |
|---|---|
| `clock.py` | "Bugün" ve "şimdi"; sunucuda Türkiye saatini kullanır |
| `money.py` | `parse_amount` ("1.250,50" → 125050), `format_amount` (125050 → "1.250,50 ₺"), `format_percent`, `round_to_kurus` |
| `dates.py` | Ay anahtarları ("2026-12"), ay aritmetiği, ay sonuna kaydırma, Türkçe ay ve gün adları, "16.12.2026" biçimi |
| `text.py` | Türkçe büyük/küçük harf dönüşümü ve eşleştirme için normalizasyon |

### Depolama: `parapusula/storage/`

| Dosya | Görevi |
|---|---|
| `base.py` | `Repository` soyut sınıfı: `get_data`, `save`, `refresh`, `replace_data`, başarısız kayıtta geri alma, yedekleme arayüzü |
| `json_repository.py` | Gerçek depolama: atomik yazma, yedek alma ve döndürme, bozuk dosyada kurtarma, başka sekmedeki değişikliği algılama, TÜFE dosyası |
| `memory_repository.py` | Testler için bellek içi depolama |
| `serialization.py` | `AppData` ↔ JSON metni; okurken göç ve doğrulama |
| `migrations.py` | Şema göç zinciri (v0 → v1 …) |

### Servisler: `parapusula/services/`

| Dosya | Görevi |
|---|---|
| `container.py` | `ServiceContainer` ve `build_services(repo, clock)`: bütün servisleri tek yerden kurar |
| `common.py` | `Clock` tipi ve `system_clock` |
| `frames.py` | İşlemleri pandas `DataFrame`'ine çevirir (tutarlar `int64` kuruş) ve filtre yardımcıları |
| `transaction_service.py` | İşlem ekleme, güncelleme, silme, listeleme, CSV dışa aktarma |
| `transaction_filter.py` | Filtre ölçütleri (`TransactionFilter`) ve toplamlar |
| `csv_export.py` | `;` ayraçlı, Excel'de Türkçe karakterleri doğru açılan CSV |
| `category_service.py` | Kategori ekleme, düzenleme, arşivleme, silme ve işlem taşıma |
| `budget_service.py` | Limitler, devralma, kullanım düzeyleri, harcama sonrası anlık uyarı |
| `schedule.py` | Düzenli kuralların gerçekleşme tarihleri (saf fonksiyonlar) |
| `recurring_service.py` | Düzenli kurallar, vadesi gelenlerin tekrarsız üretimi, yaklaşan ödemeler, sabit gider yükü |
| `goal_service.py` | Hedefler, katkılar, ilerleme hesabı |
| `analysis.py` | Aylık özet, değişim, kategori tabloları, haftanın günleri, ısı haritası, en büyük harcamalar |
| `forecast.py` | Ay sonu ve gelecek ay tahmini, tek seferlik harcamaların ayıklanması |
| `allowance.py` | Bugün harcanabilecek pay |
| `planning.py` | Geçmişten limit önerisi ve kısma planı |
| `report.py` | Aylık PDF raporu |
| `anomaly.py` | Olağandışı işlem ve kategori-ay tespiti |
| `inflation.py` | Reel tutar, TÜFE verisinin yönetimi ve içe aktarılması |
| `csv_reading.py` | Kodlama, ayırıcı ve başlık satırı algılama |
| `statement_reader.py` | CSV/XLSX ekstre okuma, sütun eşleme önerisi, tarih ve tutar ayrıştırma |
| `categorization.py` | Anahtar kelime kurallarıyla otomatik kategori |
| `importer.py` | İçe aktarma önizlemesi, mükerrer kontrolü, var olan kayıtlarla eşleştirme, kaydetme |

### Öneri motoru: `parapusula/insights/`

| Dosya | Görevi |
|---|---|
| `base.py` | `Insight` veri sınıfı, `Severity`, `InsightRule` soyut sınıfı |
| `context.py` | `InsightContext`: kuralların ihtiyaç duyduğu her şey önceden hesaplanmış olarak burada |
| `registry.py` | `@register_rule` dekoratörü ve kayıtlı kural listesi |
| `engine.py` | `InsightEngine`: kuralları çalıştırır, tekrarları eler, sıralar |
| `rules/*.py` | 15 kural: `spending`, `budget`, `habits`, `goals`, `inflation`, `data_quality` |

### Demo: `parapusula/demo/`

| Dosya | Görevi |
|---|---|
| `amounts.py` | Demonun bütün tutarları ve olasılıkları |
| `builder_base.py` | Seed'li rastgele üreteç, deterministik kimlik, yardımcılar |
| `generator.py` | Ayşe'nin 6 ayı: düzenli işlemler, günlük hayat, senaryolar, hedefler |
| `sample_cpi.py` | Yapay (örnek) TÜFE serisi |

### Telefon sürümü: `server/` ve `public/`

Dosya dosya liste [telefon_surumu.md](telefon_surumu.md) içindedir. Okumaya şu sırayla başla:

1. `server/routes/ledger.py`: bir harcama nasıl kaydediliyor, limit uyarısı nasıl çıkıyor?
2. `server/ledger.py`: defter veritabanından nasıl açılıp tek seferde kaydediliyor?
3. `public/js/main.js`: hangi adres hangi ekranı açıyor?
4. `public/js/sheets/entry.js`: fiş çekmeden onaya kadar bütün akış.
5. `public/js/ocr/pipeline.js`: fotoğraftan metne.

### Masaüstü arayüzü: `ui/` ve `app.py`

| Dosya | Görevi |
|---|---|
| `app.py` | Sayfa ayarları, günlük kurulumu, `st.navigation` ile sayfa grupları |
| `ui/state.py` | Servislerin oturumda tutulması, `build_repository()` (yerelde JSON dosyası, herkese açık deneme modunda oturum başına bellek içi demo), bildirim mesajları, `ui_errors()` hata yakalayıcı |
| `ui/components.py` | Özet şeridi, bütçe ve dağılım çubukları, notlar, işlem tablosu, iki adımlı onay |
| `ui/charts.py` | Plotly grafikleri (Türkçe sayı biçimi, ₺'li etiketler) |
| `ui/theme.py` | Renk paleti, ortak CSS, logo |
| `ui/pages/*.py` | On sayfa |
| `ui/settings_categories.py`, `ui/settings_data.py` | Ayarlar sayfasının sekmeleri |

## Bir işlemin yolculuğu: formdan JSON dosyasına

Ayşe İşlemler sayfasında "Gider, 1.250,50, bugün, Market, Migros, Banka kartı"
girip **Kaydet**'e bastı. Adım adım ne olur?

1. **Sayfa yeniden çalışır.** Streamlit, düğmeye basılınca
   `ui/pages/islemler.py` betiğini baştan çalıştırır. `get_services()`
   (`ui/state.py`) oturumdaki hazır `ServiceContainer`'ı döndürür; servisler
   yeniden kurulmaz.

2. **Form değerleri okunur.** `add_form()` içinde `st.form_submit_button`
   `True` döner. Tutar bir metin kutusundan gelir: `"1.250,50"`.

3. **Tutar ayrıştırılır.** `parse_amount("1.250,50")` (`utils/money.py`)
   nokta ve virgülün ikisini de görür, sondakini (virgül) ondalık sayar ve
   **125050** (kuruş) döndürür. Geçersiz girişte `ValidationError` fırlatır.

4. **Servis çağrılır.** `services.transactions.add(kind=EXPENSE,
   amount=125050, day=..., category_id="market", ...)`
   (`transaction_service.py`).

5. **Kategori kontrol edilir.** `_check_category`: kategori var mı, türü gider
   mi, arşivlenmiş mi?

6. **Model oluşturulur ve kendini doğrular.** `Transaction(...)` →
   `__post_init__`: tutar 0'dan büyük ve üst sınırın altında mı, tarih ileri
   bir tarih değil mi, açıklama 200 karakteri aşıyor mu? Kimlik (`uuid4`) ve
   zaman damgaları otomatik atanır.

7. **Bellekteki veriye eklenir:** `repo.get_data().transactions.append(tx)`.

8. **Kaydedilir:** `repo.save()` (`storage/base.py`)
   - `validate_app_data()` bütün verinin tutarlılığını denetler (benzersiz
     kimlikler, var olan kategoriler, uyumlu türler…).
   - `JsonRepository._write()` önce mevcut dosyanın yedeğini
     `data/backups/parapusula-20261217-143005-123456.json` olarak alır ve
     10'dan eski yedekleri siler.
   - `serialize_app_data()` veriyi JSON metnine çevirir (`ensure_ascii=False`
     sayesinde Türkçe karakterler olduğu gibi kalır).
   - `atomic_write_text()` metni geçici bir dosyaya yazar, `fsync` yapar ve
     `os.replace` ile `data/parapusula.json`'ın yerine koyar.

9. **Bütçe uyarısı kontrol edilir.** Sayfa
   `services.budgets.expense_alert("market", "2026-12", 125050)` çağırır.
   Market harcaması bu gider ile %80'i geçtiyse uyarı mesajı döner.

10. **Kullanıcıya bildirilir.** `flash("Gider kaydedildi: 1.250,50 ₺")` ve
    varsa uyarı mesajı oturuma eklenir, `st.rerun()` sayfayı yeniden çizer,
    `show_flash()` mesajları gösterir.

Dosyada işlem şöyle görünür:

```json
{
  "id": "5f0c3c1e-…",
  "kind": "expense",
  "amount": 125050,
  "date": "2026-12-17",
  "category_id": "market",
  "description": "Migros",
  "payment_method": "debit_card",
  "source": "manual",
  "recurring_rule_id": null,
  "import_hash": null,
  "created_at": "2026-12-17T14:30:05",
  "updated_at": "2026-12-17T14:30:05"
}
```

Herhangi bir adımda hata olursa `ui_errors()` Türkçe mesajı gösterir. Dosyaya
hiçbir şey yazılmaz ya da yazma yarıda kaldıysa eski dosya olduğu gibi durur.

## Öneri motoruna yeni bir kural eklemek

Örnek: "Bu ay kredi kartıyla yapılan harcamalar toplam giderin %50'sini
geçtiyse uyar."

**1. Eşiği `config.py`'ye ekle:**

```python
INSIGHT_CREDIT_CARD_SHARE: Decimal = Decimal("0.50")
```

**2. Kuralı yaz** (ör. `parapusula/insights/rules/habits.py` içine ya da yeni
bir dosyaya):

```python
@register_rule
class CreditCardShareRule(InsightRule):
    """Kredi kartıyla yapılan harcamaların payı yüksekse uyarır."""

    rule_id = "credit_card_share"
    description = "Kredi kartı payı yüksek"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        expenses = context.month_frame[context.month_frame["kind"] == "expense"]
        total = int(expenses["amount"].sum())
        card = int(expenses.loc[expenses["payment_method"] == "credit_card", "amount"].sum())
        share = safe_ratio(card, total)
        if share is None or share < INSIGHT_CREDIT_CARD_SHARE:
            return []
        return [
            Insight(
                id=self.rule_id,
                title="Kredi kartı kullanımın yüksek",
                message=(
                    f"Bu ayki giderlerinin {format_percent(share)} kadarı kredi kartıyla "
                    "yapıldı. Ekstre gelmeden önce limitini kontrol etmek isteyebilirsin."
                ),
                severity=Severity.WARNING,
                priority=55,
                value=share,
            )
        ]
```

Kurallar hesap yapmaz; gereken özetler `InsightContext` içindedir. Yeni bir
özet gerekiyorsa `context.py`'deki `build_context()` içinde bir kez hesaplanıp
bağlama eklenmelidir.

**3. Yeni bir dosya açtıysan** `parapusula/insights/rules/__init__.py` içinde
içe aktar. Böylece modül yüklenir ve dekoratör kuralı kaydeder.

**4. Test yaz** (`tests/test_insights.py` ya da `tests/test_insights_rules_9_15.py`;
ortak bağlam kurucu `tests/insight_support.py` içindeki `ctx()`): biri
tetiklenen, biri tetiklenmeyen iki durum.

**5. Bitti.** Motora, arayüze ya da başka bir koda dokunmak gerekmez. Kural
Öneriler sayfasında ve (önceliği yeterince yüksekse) Özet sayfasında görünür.

## Testler

| Dosya | Neyi kanıtlar |
|---|---|
| `tests/conftest.py` | Sabit tarih (`2026-06-20`), küçük deterministik veri seti, bellek içi repository |
| `test_money.py`, `test_text.py`, `test_dates.py` | Türkçe biçim, normalizasyon, ay aritmetiği |
| `test_config.py` | Herkese açık deneme modu bayrağının okunması |
| `test_models.py` | Doğrulama hataları |
| `test_json_repository.py` | Kaydet-yükle, Türkçe karakter, yazma hatasında eski dosyanın sağlam kalması, yedek döndürme, bozuk dosyadan kurtarma, göç |
| `test_*_service.py` | Servislerin iş kuralları |
| `test_analysis.py`, `test_forecast.py`, `test_anomaly.py`, `test_inflation.py` | Formüller |
| `test_importer.py` | Kodlama/ayırıcı algılama, Türkçe tutarlar, borç/alacak, mükerrerler, kural önceliği |
| `test_insights.py`, `test_insights_rules_9_15.py`, `test_insight_engine.py` | Her kural için tetiklenen ve tetiklenmeyen durum (kurallar 1-8 ve 9-15); motorun sıralama ve tekrar eleme davranışı |
| `test_receipts.py` | Fiş çözümleme: eğik ve buruşuk fiş, çelişen tutarlar, kategori, karekod, çift kayıt |
| `test_notices.py`, `test_clock.py` | Bildirimlerin ne zaman ve hangi metinle çıktığı; Türkiye saati |
| `test_server_accounts.py` | Parola, oturum, deneme sınırı, hesapların birbirinden ayrılığı, istek denetimi |
| `test_server_ledger.py` | İşlem, plan, analiz, yedek, ekstre uç noktaları; iki cihazın aynı anda yazması |
| `test_server_push.py` | Bildirimin şifrelenip gönderilmesi (sahte taşıyıcı mesajı çözer), sabah denetimi |
| `test_public_files.py` | Arayüzün çağırdığı adreslerin varlığı, dış siteye istek olmaması, yayın ayarları |
| `test_demo.py` | Aynı seed → aynı veri; yerleştirilen anomaliler yakalanıyor; en az 6 öneri; betik Windows'un tek baytlı konsol kodlamasında da çökmüyor |
| `test_ui_smoke.py` | Her sayfa demo verisiyle ve boş veriyle hatasız açılıyor |
| `test_ui_flows.py` | Düğme ve formlarla uçtan uca akışlar: bütçe kopyalama, hedef ve katkı ekleme, onaylı silme, onaylı demo yükleme, iki aşamalı sıfırlama, kategori ekleme, uyarı eşiği; herkese açık deneme modunda ziyaretçilerin verisinin birbirinden ayrı olması |

Çalıştırmak için: `pytest`. Belirli bir dosya için: `pytest tests/test_money.py -q`.
