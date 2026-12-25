# Mimari

ParaPusula katmanlı bir mimariyle yazıldı. Her katman yalnızca altındaki
katmanı tanır; bağımlılık yönü hep yukarıdan aşağıyadır.

## Katmanlar ve bağımlılık yönü

```mermaid
flowchart TD
    PUB["public/ — telefon arayüzü<br/>(HTML, CSS, JavaScript)"]
    SRV["server/ — FastAPI<br/>(oturum, JSON, bildirim)"]
    UI["ui/ — Streamlit sayfaları<br/>(panel, işlemler, bütçeler, analiz…)"]
    SVC["parapusula/services/ — iş kuralları<br/>(TransactionService, BudgetService, ImportService…)"]
    INS["parapusula/insights/ — öneri motoru<br/>(InsightEngine, 15 kural)"]
    STO["parapusula/storage/ — kalıcılık<br/>(Repository, JsonRepository, MemoryRepository)"]
    MOD["parapusula/models.py, plans.py, app_data.py — veri modelleri"]
    UTL["parapusula/utils/ — money, dates, text"]

    PUB -- "/api" --> SRV
    SRV --> SVC
    SRV --> INS
    SRV --> STO
    UI --> SVC
    UI --> INS
    SVC --> STO
    INS --> SVC
    SVC --> MOD
    STO --> MOD
    MOD --> UTL
    SVC --> UTL
```

| Katman | Sorumluluk | Bilmediği şeyler |
|---|---|---|
| `public/` | Telefondaki ekranlar, fiş fotoğrafını metne çevirmek, internetsiz çalışma | Hesap formülleri, veritabanı |
| `server/` | Kim olduğunu doğrulamak, kişinin defterini açmak, sonuçları JSON'a çevirmek, bildirim göndermek | Hesap formülleri |
| `ui/` | Kullanıcıdan girdi almak, sonuçları göstermek, hataları Türkçe mesaja çevirmek | Dosya biçimi, hesap formülleri |
| `services/` | İş kuralları: doğrulama, bütçe devralma, tahmin, içe aktarma, analiz | Streamlit, verinin nerede saklandığı |
| `insights/` | Hazır özetlere bakıp öneri üretmek | Hesap yapmak (hesaplar bağlamda hazırdır) |
| `storage/` | Veriyi okumak/yazmak, yedek, göç, atomik yazma | İş kuralları |
| `models.py` | Alanların geçerliliği (tutar > 0, ileri tarih yok…) | Kalıcılık |
| `utils/` | Kuruş ↔ ₺ dönüşümü, Türkçe tarih ve metin işlemleri | Her şey |

**Kural:** `parapusula/` paketi `streamlit` içe aktarmaz. Böylece çekirdek
mantık arayüzden bağımsız test edilir. Telefon sürümü bunun kanıtıdır: ikinci bir
arayüz eklenirken servislerin hesap kodu değişmedi, yalnızca `Repository` arayüzünün
veritabanı hâli (`server/ledger.py`) yazıldı.

## Sınıf diyagramı

```mermaid
classDiagram
    direction LR

    class AppData {
        +int schema_version
        +Settings settings
        +list~Category~ categories
        +dict budgets
        +list~Transaction~ transactions
        +list~RecurringRule~ recurring_rules
        +list~Goal~ goals
        +list~CategorizationRule~ categorization_rules
        +category_map()
    }
    class Category {
        +str id
        +str name
        +TransactionKind kind
        +str color
        +str icon
        +bool archived
    }
    class Transaction {
        +str id
        +TransactionKind kind
        +int amount
        +date date
        +str category_id
        +PaymentMethod payment_method
        +TransactionSource source
        +str recurring_rule_id
        +str import_hash
    }
    class RecurringRule {
        +str name
        +int amount
        +Frequency frequency
        +int day
        +date start_date
        +date last_generated
    }
    class Goal {
        +str name
        +int target_amount
        +date target_date
        +list~GoalContribution~ contributions
        +saved_amount
    }
    class CategorizationRule {
        +str keyword
        +str category_id
        +int priority
    }

    AppData "1" *-- "*" Category
    AppData "1" *-- "*" Transaction
    AppData "1" *-- "*" RecurringRule
    AppData "1" *-- "*" Goal
    AppData "1" *-- "*" CategorizationRule
    Transaction --> Category : category_id
    Transaction ..> RecurringRule : recurring_rule_id
    RecurringRule --> Category
    CategorizationRule --> Category

    class Repository {
        <<abstract>>
        +get_data() AppData
        +save()
        +refresh() bool
        +replace_data(data)
        #_load()* AppData
        #_write(data)*
        +load_cpi()* CpiData
        +save_cpi(cpi)*
    }
    class JsonRepository {
        +create_backup()
        +list_backups()
        +restore_backup(name)
    }
    class MemoryRepository
    Repository <|-- JsonRepository
    Repository <|-- MemoryRepository

    class ServiceContainer {
        +TransactionService transactions
        +CategoryService categories
        +BudgetService budgets
        +RecurringService recurring
        +GoalService goals
        +CategorizationRuleService rules
        +ImportService importer
        +InflationService inflation
        +InsightEngine engine
        +insights(month)
    }
    ServiceContainer o-- Repository

    class InsightRule {
        <<abstract>>
        +str rule_id
        +evaluate(context)* list~Insight~
    }
    class InsightEngine {
        +run(context) list~Insight~
    }
    InsightEngine o-- "*" InsightRule
    InsightRule <|-- BudgetExceededRule
    InsightRule <|-- MonthEndDeficitRule
    InsightRule <|-- UnusualSpendingRule
    InsightRule <|-- WeekendSpendingRule
```

(Bütün tutar alanları kuruş cinsinden `int`'tir. Diyagramda 15 kuraldan
yalnızca dördü gösterildi; hepsi aynı arayüzü uygular.)

## Sıralama diyagramı: işlem ekleme

```mermaid
sequenceDiagram
    actor K as Kullanıcı
    participant P as ui/pages/islemler.py
    participant M as utils/money.py
    participant TS as TransactionService
    participant TX as Transaction (model)
    participant R as JsonRepository
    participant D as Disk
    participant BS as BudgetService

    K->>P: Formu doldurur, "Kaydet"
    P->>M: parse_amount("1.250,50")
    M-->>P: 125050 (kuruş)
    P->>TS: add(kind, amount, day, category_id, …)
    TS->>TS: kategori var mı, türü uyumlu mu, arşivde mi?
    TS->>TX: Transaction(...)  «__post_init__ doğrular»
    TS->>R: save()
    R->>R: validate_app_data()
    R->>D: mevcut dosyanın yedeği (backups/)
    R->>D: geçici dosyaya yaz + fsync
    R->>D: os.replace(geçici, parapusula.json)  «atomik»
    R-->>TS: tamam
    TS-->>P: Transaction
    P->>BS: expense_alert(kategori, ay, tutar)
    BS-->>P: BudgetAlert ya da None
    P-->>K: "Gider kaydedildi" (+ varsa bütçe uyarısı)
```

Herhangi bir adımda `ValidationError` ya da `StorageError` çıkarsa
`ui_errors()` hatayı yakalar ve kullanıcıya Türkçe mesajı gösterir; dosya
eski hâliyle kalır.

## Sıralama diyagramı: ekstre içe aktarma

```mermaid
sequenceDiagram
    actor K as Kullanıcı
    participant P as ui/pages/ice_aktar.py
    participant SR as statement_reader
    participant IS as ImportService
    participant C as Categorizer
    participant TS as TransactionService
    participant R as Repository

    K->>P: CSV/XLSX yükler
    P->>SR: read_statement(bytes, ad)
    SR->>SR: kodlama (UTF-8 / cp1254) ve ayırıcı (; ,) algılama
    SR-->>P: RawStatement (sütunlar, satırlar)
    P->>SR: suggest_mapping(sütunlar)
    SR-->>P: önerilen ColumnMapping
    K->>P: Eşlemeyi onaylar, "Önizle"
    P->>IS: preview(statement, mapping)
    loop her satır
        IS->>IS: tarih ve tutarı ayrıştır
        IS->>IS: import_hash = sha256(tarih|tutar|açıklama|tekrar sırası)
        IS->>C: categorize(açıklama, tür)
        C-->>IS: kategori (kural ya da "Diğer")
    end
    IS-->>P: PreviewRow listesi (Eklenecek / Zaten kayıtlı / Hatalı)
    K->>P: Kategorileri düzeltir (isteğe bağlı kural ekler), "Kaydet"
    P->>IS: commit(satırlar)
    IS->>TS: existing_import_hashes()  «son kez mükerrer kontrolü»
    IS->>TS: add_many(yeni işlemler)
    TS->>R: save()  «tek kayıt, tek yedek»
    IS-->>P: ImportResult (eklenen, mükerrer, kategorisiz, hatalı)
    P-->>K: Özet mesajı
```

## Tasarım desenleri ve projede nerede oldukları

| Desen | Nerede | Neden |
|---|---|---|
| **Repository** | `storage/base.py` (`Repository`), `json_repository.py`, `memory_repository.py` | Servisler verinin JSON dosyasında mı bellekte mi olduğunu bilmez. Testler `MemoryRepository` ile hızlı ve diske dokunmadan çalışır. SQLite'a geçmek yalnızca yeni bir alt sınıf yazmak demektir. |
| **Template Method** | `Repository.save()` → doğrula → `_write()` | Doğrulama her depolama türünde aynıdır; yalnızca yazma adımı değişir. |
| **Dependency Injection** | `build_services(repo, clock)`, her servisin kurucusu | Servisler repository'yi ve "bugün"ü dışarıdan alır. Testlerde sabit tarihli saat (`clock=lambda: date(2026, 6, 20)`) verilerek sonuçlar deterministik olur. |
| **Service Layer** | `services/*_service.py` | İş kuralları arayüzden ayrıdır; aynı kural (ör. arşivli kategoriye işlem eklenemez) her yerde tek bir noktadan uygulanır. |
| **Strategy** | `insights/base.py` (`InsightRule`) ve `insights/rules/` | Her öneri kuralı aynı `evaluate(context)` arayüzünü uygulayan bağımsız bir stratejidir. |
| **Registry** | `insights/registry.py` (`@register_rule`) | Yeni kural yazıp dekoratörle işaretlemek yeterlidir; motora dokunulmaz (açık/kapalı ilkesi). |
| **Facade / Container** | `services/container.py` (`ServiceContainer`) | Arayüz tek bir nesne üzerinden bütün servislere ulaşır; servislerin nasıl kurulduğunu bilmez. |
| **Value Object** | `MonthlySummary`, `BudgetStatus`, `Insight`, `GoalProgress` (dondurulmuş dataclass'lar) | Hesap sonuçları değiştirilemez; yanlışlıkla güncellenip tutarsız hâle gelemez. |
| **Migration chain** | `storage/migrations.py` | Eski sürüm dosyalar adım adım (v0 → v1 → …) güncel şemaya taşınır. |

## Hata yönetimi

```mermaid
flowchart LR
    A[ParaPusulaError<br/>user_message] --> B[ValidationError]
    A --> C[NotFoundError]
    A --> D[StorageError]
    A --> E[DataImportError]
```

- Çekirdek paket yalnızca bu hataları fırlatır; her birinin kullanıcıya
  gösterilecek Türkçe bir `user_message` alanı vardır.
- Arayüzdeki `ui_errors()` bağlam yöneticisi `ParaPusulaError` hatalarını
  `st.error(user_message)` ile gösterir. Beklenmeyen hataları tam ayrıntısıyla
  `logs/app.log` dosyasına yazar ve kullanıcıya genel bir Türkçe mesaj gösterir.
  Ham traceback hiçbir zaman gösterilmez
  (`.streamlit/config.toml`: `showErrorDetails = "none"`).
- Öneri motorunda bir kural hata verirse günlüğe yazılır ve diğer kurallar
  çalışmaya devam eder.

## Oturum durumu

Streamlit her etkileşimde sayfa betiğini baştan çalıştırır. Servisleri her
seferinde yeniden kurmamak için `ui/state.py` bunları tarayıcı oturumu başına
bir kez kurar ve `st.session_state["services"]` içinde tutar. İlk kurulumda
vadesi gelen düzenli işlemler oluşturulur. Veri toptan değiştiğinde (demo
yükleme, yedekten dönme, sıfırlama) `reset_services()` aynı repository ile
servisleri yeniden kurar; böylece önbellekler (ör. TÜFE) tazelenir.

`get_services()` her çalıştırmada `repo.refresh()` çağırır: başka bir sekmede kayıt
yapıldıysa veri yeniden yüklenir (bkz. `kararlar.md` 23).

## Telefon sürümünde bir fişin yolculuğu

```mermaid
sequenceDiagram
    actor K as Kullanıcı
    participant T as Telefon arayüzü
    participant W as Fiş okuyucu (Web Worker)
    participant S as server/ (FastAPI)
    participant P as parapusula/receipts
    participant D as Veritabanı
    K->>T: Fişi çeker
    T->>W: Fotoğrafın noktaları
    W->>W: Karekod, satır bulma, harf tanıma
    W-->>T: Satırların metni ve yeri
    T->>S: POST /api/receipts/read (yalnızca metin)
    S->>P: read(boxes, codes)
    P-->>S: tutar, tarih, mağaza, kategori
    S-->>T: Onay ekranının içeriği
    K->>T: Kaydet
    T->>S: POST /api/transactions
    S->>D: Defterin yeni sürümü
    S-->>T: Kayıt ve varsa limit uyarısı
    S-)K: Limit aşıldıysa bildirim
```

Fotoğraf `Telefon arayüzü` ile `Fiş okuyucu` arasında kalır; ikisi de telefondadır.
