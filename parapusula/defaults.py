"""Varsayılan kategoriler ve boş uygulama verisi.

Her kategorinin rengi sabittir ve bütün grafiklerde aynı renk kullanılır.
Renkler hem açık hem koyu temada okunabilecek orta tonlardan seçilmiştir.
"""

from parapusula.app_data import AppData, Settings
from parapusula.config import SCHEMA_VERSION
from parapusula.enums import TransactionKind
from parapusula.models import CategorizationRule, Category

OTHER_EXPENSE_CATEGORY_ID = "diger"
OTHER_INCOME_CATEGORY_ID = "diger_gelir"

# (kimlik, ad, renk, simge)
DEFAULT_EXPENSE_CATEGORIES: tuple[tuple[str, str, str, str], ...] = (
    ("market", "Market", "#4C9F70", "🛒"),
    ("yemek_kafe", "Yemek & Kafe", "#E07A5F", "🍔"),
    ("ulasim", "Ulaşım", "#3D85C6", "🚌"),
    ("kira_yurt", "Kira & Yurt", "#8E6C8A", "🏠"),
    ("faturalar", "Faturalar", "#F2A541", "💡"),
    ("abonelikler", "Abonelikler", "#9B5DE5", "📺"),
    ("egitim", "Eğitim & Kırtasiye", "#2A9D8F", "📚"),
    ("saglik", "Sağlık", "#E63946", "💊"),
    ("giyim", "Giyim", "#F15BB5", "👕"),
    ("eglence", "Eğlence", "#FF9F1C", "🎉"),
    ("teknoloji", "Teknoloji", "#457B9D", "💻"),
    ("kisisel_bakim", "Kişisel Bakım", "#C9A227", "🧴"),
    (OTHER_EXPENSE_CATEGORY_ID, "Diğer", "#8D99AE", "📦"),
)

DEFAULT_INCOME_CATEGORIES: tuple[tuple[str, str, str, str], ...] = (
    ("burs_kyk", "Burs/KYK", "#2E7D32", "🎓"),
    ("harclik", "Harçlık", "#00A6A6", "👪"),
    ("maas", "Maaş/Yarı zamanlı iş", "#1565C0", "💼"),
    ("serbest_is", "Serbest iş", "#6A4C93", "🧑‍💻"),
    (OTHER_INCOME_CATEGORY_ID, "Diğer gelir", "#7CB518", "💰"),
)

# Ekstre içe aktarırken kullanılabilecek yaygın anahtar kelimeler:
# (anahtar kelime, kategori, öncelik). Eşleştirme Türkçe normalizasyondan sonra
# yapıldığı için büyük/küçük harf ve Türkçe karakter farkı önemli değildir.
SUGGESTED_KEYWORD_RULES: tuple[tuple[str, str, int], ...] = (
    ("migros", "market", 10),
    ("a101", "market", 10),
    ("bim", "market", 5),
    ("şok market", "market", 10),
    ("carrefour", "market", 10),
    ("getir", "market", 5),
    ("getir yemek", "yemek_kafe", 20),
    ("yemeksepeti", "yemek_kafe", 10),
    ("trendyol yemek", "yemek_kafe", 20),
    ("starbucks", "yemek_kafe", 10),
    ("kahve dünyası", "yemek_kafe", 10),
    ("simit sarayı", "yemek_kafe", 10),
    ("burger", "yemek_kafe", 5),
    ("kafe", "yemek_kafe", 5),
    ("cafe", "yemek_kafe", 5),
    ("yemekhane", "yemek_kafe", 10),
    ("istanbulkart", "ulasim", 10),
    ("kentkart", "ulasim", 10),
    ("iett", "ulasim", 10),
    ("metro", "ulasim", 5),
    ("bitaksi", "ulasim", 10),
    ("taksi", "ulasim", 5),
    ("turkcell", "faturalar", 10),
    ("vodafone", "faturalar", 10),
    ("türk telekom", "faturalar", 10),
    ("spotify", "abonelikler", 10),
    ("netflix", "abonelikler", 10),
    ("youtube", "abonelikler", 10),
    ("d&r", "egitim", 10),
    ("kırtasiye", "egitim", 10),
    ("eczane", "saglik", 10),
    ("lc waikiki", "giyim", 10),
    ("defacto", "giyim", 10),
    ("sinema", "eglence", 10),
    ("steam", "eglence", 10),
    ("teknosa", "teknoloji", 10),
    ("mediamarkt", "teknoloji", 10),
    ("gratis", "kisisel_bakim", 10),
    ("watsons", "kisisel_bakim", 10),
    ("kyk", "burs_kyk", 20),
    ("burs", "burs_kyk", 10),
    ("maaş", "maas", 10),
    ("harçlık", "harclik", 10),
)


def other_category_id(kind: TransactionKind) -> str:
    """Türe göre "Diğer" kategorisinin kimliğini verir."""
    if kind is TransactionKind.INCOME:
        return OTHER_INCOME_CATEGORY_ID
    return OTHER_EXPENSE_CATEGORY_ID


def default_categories() -> list[Category]:
    """Varsayılan gelir ve gider kategorilerinin yeni bir listesini verir."""
    categories: list[Category] = []
    for kind, definitions in (
        (TransactionKind.EXPENSE, DEFAULT_EXPENSE_CATEGORIES),
        (TransactionKind.INCOME, DEFAULT_INCOME_CATEGORIES),
    ):
        for category_id, name, color, icon in definitions:
            categories.append(
                Category(
                    id=category_id,
                    name=name,
                    kind=kind,
                    color=color,
                    icon=icon,
                    is_default=True,
                )
            )
    return categories


def suggested_categorization_rules() -> list[CategorizationRule]:
    """Önerilen anahtar kelime kurallarının yeni bir listesini verir."""
    return [
        CategorizationRule(keyword=keyword, category_id=category_id, priority=priority)
        for keyword, category_id, priority in SUGGESTED_KEYWORD_RULES
    ]


def default_app_data() -> AppData:
    """Varsayılan kategorilerle boş bir uygulama verisi oluşturur."""
    return AppData(
        schema_version=SCHEMA_VERSION,
        settings=Settings(),
        categories=default_categories(),
        budgets={},
        transactions=[],
        recurring_rules=[],
        goals=[],
        categorization_rules=[],
    )
