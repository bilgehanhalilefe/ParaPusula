"""Uygulama genelindeki sabitler, dosya yolları ve eşik değerleri.

Bütün eşikler burada tek yerde durur; böylece bir eşiği değiştirmek için
kodun içinde arama yapmak gerekmez. Para eşikleri sabit TL değil, göreli
(gelirin ya da giderin yüzdesi) olarak tanımlanır ki enflasyonla eskimesin.
"""

import os
from decimal import Decimal
from pathlib import Path

# ---------------------------------------------------------------------------
# Dosya yolları
# ---------------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
# PARAPUSULA_DATA_DIR ortam değişkeni verilirse veri oraya yazılır (testler ve deneme için).
DATA_DIR: Path = Path(os.environ.get("PARAPUSULA_DATA_DIR") or PROJECT_ROOT / "data")
DATA_FILE: Path = DATA_DIR / "parapusula.json"
CPI_FILE: Path = DATA_DIR / "tufe.json"
BACKUP_DIR: Path = DATA_DIR / "backups"
LOG_DIR: Path = Path(os.environ.get("PARAPUSULA_LOG_DIR") or PROJECT_ROOT / "logs")
LOG_FILE_NAME: str = "app.log"
SAMPLE_DATA_DIR: Path = PROJECT_ROOT / "sample_data"
FONT_DIR: Path = PROJECT_ROOT / "static" / "fonts"
IMAGE_DIR: Path = PROJECT_ROOT / "static" / "img"
SAMPLE_CPI_FILE: Path = SAMPLE_DATA_DIR / "tufe_ornek.json"

# ---------------------------------------------------------------------------
# Herkese açık deneme modu
# ---------------------------------------------------------------------------
PUBLIC_DEMO_ENV: str = "PARAPUSULA_PUBLIC_DEMO"
_TRUE_VALUES = frozenset({"1", "true", "yes", "evet", "on"})


def is_public_demo() -> bool:
    """Herkese açık deneme modu açık mı?

    ``PARAPUSULA_PUBLIC_DEMO=1`` ortam değişkeniyle açılır (Streamlit Community
    Cloud'da "Secrets" bölümüne yazılan üst düzey değerler de ortam değişkeni
    olur). Bu modda her tarayıcı oturumu kendi bellek içi demo verisiyle
    çalışır; veri diske yazılmaz ve ziyaretçiler birbirinin verisini görmez.
    Değer her çağrıda okunur, çünkü Streamlit sırları uygulama başladıktan
    sonra ortama ekleyebilir.
    """
    return os.environ.get(PUBLIC_DEMO_ENV, "").strip().lower() in _TRUE_VALUES


# ---------------------------------------------------------------------------
# Veri ve doğrulama
# ---------------------------------------------------------------------------
SCHEMA_VERSION: int = 1
CURRENCY: str = "TRY"
MAX_AMOUNT_KURUS: int = 1_000_000_000  # 10.000.000,00 ₺: tek işlem için makul üst sınır
MIN_YEAR: int = 2000  # Daha eskisi yanlış yazılmış bir yıldır.
MAX_RECURRING_PAST_YEARS: int = 5  # Düzenli ödeme en çok bu kadar geriden başlatılabilir
MAX_DESCRIPTION_LENGTH: int = 200
MAX_NAME_LENGTH: int = 60
MAX_KEYWORD_LENGTH: int = 60
BACKUP_KEEP_COUNT: int = 10
LOG_MAX_BYTES: int = 1_000_000
LOG_BACKUP_COUNT: int = 3

# ---------------------------------------------------------------------------
# Bütçe
# ---------------------------------------------------------------------------
DEFAULT_BUDGET_WARNING_RATIO: Decimal = Decimal("0.8")
MIN_WARNING_RATIO: Decimal = Decimal("0.5")
MAX_WARNING_RATIO: Decimal = Decimal("0.99")
AVERAGE_INCOME_MONTHS: int = 3  # "ortalama gelir" hesabında kullanılan ay sayısı

# ---------------------------------------------------------------------------
# Ay sonu ve gelecek ay tahmini
# ---------------------------------------------------------------------------
FORECAST_MIN_ELAPSED_DAYS: int = 5
FORECAST_FALLBACK_MONTHS: int = 3
# Bir haftalık olağan harcamayı tek başına aşan işlem "tek seferlik" sayılır.
ONE_OFF_DAYS: int = 7
ONE_OFF_MIN_OTHERS: int = 5  # karar vermek için gereken en az başka işlem sayısı
NEXT_MONTH_WEIGHTS: tuple[Decimal, ...] = (Decimal("0.5"), Decimal("0.3"), Decimal("0.2"))
NEXT_MONTH_MIN_MONTHS: int = 2

# ---------------------------------------------------------------------------
# Olağandışı harcama tespiti
# ---------------------------------------------------------------------------
ANOMALY_LOOKBACK_MONTHS: int = 6
ANOMALY_MIN_SAMPLES: int = 8
# Pratik anlamlılık: olağandışı sayılması için tutar, kategori medyanının en az
# bu katı olmalı. Küçük örneklemde MAD küçük çıkabildiği için robust z-skoru tek
# başına 289 ₺ yerine 384 ₺ gibi önemsiz farkları da işaretleyebiliyor.
ANOMALY_MIN_RATIO_TO_MEDIAN: Decimal = Decimal("1.5")
ROBUST_Z_CONSTANT: Decimal = Decimal("0.6745")
ROBUST_Z_THRESHOLD: Decimal = Decimal("3.5")
IQR_MULTIPLIER: Decimal = Decimal("1.5")
MONTHLY_ANOMALY_MIN_MONTHS: int = 4
MONTHLY_ANOMALY_LOOKBACK_MONTHS: int = 6
MONTHLY_ANOMALY_STD_MULTIPLIER: Decimal = Decimal("2")

# ---------------------------------------------------------------------------
# Öneri motoru eşikleri (hepsi göreli)
# ---------------------------------------------------------------------------
INSIGHT_CATEGORY_CHANGE_RATIO: Decimal = Decimal("0.25")  # %25 artış/azalış
INSIGHT_CATEGORY_MIN_SHARE: Decimal = Decimal("0.03")  # aylık toplam giderin %3'ü
INSIGHT_SAVINGS_RATE_CHANGE: Decimal = Decimal("0.05")  # 5 yüzde puan
INSIGHT_WEEKEND_RATIO: Decimal = Decimal("1.5")
INSIGHT_SMALL_EXPENSE_INCOME_RATIO: Decimal = Decimal("0.01")  # aylık gelirin %1'i
INSIGHT_SMALL_EXPENSE_MIN_COUNT: int = 10
INSIGHT_SMALL_EXPENSE_MIN_SHARE: Decimal = Decimal("0.30")
INSIGHT_FIXED_COST_RATIO: Decimal = Decimal("0.30")
INSIGHT_OTHER_CATEGORY_SHARE: Decimal = Decimal("0.15")
INSIGHT_MAX_ANOMALIES: int = 3
INSIGHT_REAL_CHANGE_MIN: Decimal = Decimal("0.05")
DASHBOARD_TOP_INSIGHTS: int = 3

# ---------------------------------------------------------------------------
# Ekstre eşleştirme, bütçe önerisi ve kısma planı
# ---------------------------------------------------------------------------
IMPORT_MATCH_DAYS: int = 3  # banka, düzenli ödemeyi hafta sonu yüzünden birkaç gün kaydırabilir
MANUAL_MATCH_DAYS: int = 1
SUGGESTION_MONTHS: int = 3
SUGGESTION_MIN_MONTHS: int = 2
SUGGESTION_ROUND_KURUS: int = 5_000  # öneriler 50 ₺'nin katına yukarı yuvarlanır

# ---------------------------------------------------------------------------
# Arayüz
# ---------------------------------------------------------------------------
UPCOMING_DAYS: int = 7
RECENT_TRANSACTION_COUNT: int = 10
DEFAULT_ANALYSIS_MONTHS: int = 6
PUBLIC_DEMO_NOTICE: str = (
    "Herkese açık deneme sürümü. Gördüğün veriler örnek (Ayşe); yaptığın "
    "değişiklikler yalnızca bu sekmede kalır, sayfayı kapatınca silinir."
)
SAMPLE_CPI_WARNING: str = (
    "Örnek TÜFE verisi kullanılıyor. Gerçek analiz için TÜİK'in aylık endeks "
    "değerlerini Ayarlar sayfasından girin."
)
