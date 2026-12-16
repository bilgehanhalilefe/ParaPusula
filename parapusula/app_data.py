"""Uygulamanın bütün verisini ve ayarlarını taşıyan sınıflar.

``AppData``, ``data/parapusula.json`` dosyasının bellekteki karşılığıdır.
``CpiData`` ise ayrı tutulan ``data/tufe.json`` dosyasının karşılığıdır.
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from parapusula.config import (
    CURRENCY,
    DEFAULT_BUDGET_WARNING_RATIO,
    MAX_WARNING_RATIO,
    MIN_WARNING_RATIO,
)
from parapusula.exceptions import ValidationError
from parapusula.models import (
    CategorizationRule,
    Category,
    Goal,
    RecurringRule,
    Transaction,
)
from parapusula.utils.dates import parse_month_key


@dataclass
class Settings:
    """Kullanıcı ayarları."""

    currency: str = CURRENCY
    budget_warning_ratio: Decimal = DEFAULT_BUDGET_WARNING_RATIO

    def __post_init__(self) -> None:
        if self.currency != CURRENCY:
            raise ValidationError("Şimdilik yalnızca Türk lirası (TRY) destekleniyor.")
        try:
            ratio = Decimal(str(self.budget_warning_ratio))
        except InvalidOperation as exc:
            raise ValidationError("Bütçe uyarı eşiği geçerli bir sayı değil.") from exc
        if not MIN_WARNING_RATIO <= ratio <= MAX_WARNING_RATIO:
            raise ValidationError("Bütçe uyarı eşiği %50 ile %99 arasında olmalı.")
        self.budget_warning_ratio = ratio

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir.

        Eşik bir para değeri değil bir orandır; JSON'da okunaklı olsun diye
        sayı olarak yazılır, okunurken metin üzerinden ``Decimal``'e çevrilir.
        """
        return {"currency": self.currency, "budget_warning_ratio": float(self.budget_warning_ratio)}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Settings":
        """JSON sözlüğünden ayarları oluşturur."""
        ratio = raw.get("budget_warning_ratio", DEFAULT_BUDGET_WARNING_RATIO)
        return cls(currency=raw.get("currency", CURRENCY), budget_warning_ratio=Decimal(str(ratio)))


@dataclass
class CpiData:
    """TÜFE (tüketici fiyat endeksi) verisi.

    Attributes:
        source: Verinin kaynağı (ör. "TÜİK").
        is_sample: Değerler yapay örnek mi; örnekse arayüz uyarı gösterir.
        values: Ay anahtarı → endeks değeri.
    """

    source: str = "TÜİK"
    is_sample: bool = False
    values: dict[str, Decimal] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir (endeks bir para değeri değildir)."""
        return {
            "source": self.source,
            "is_sample": self.is_sample,
            "values": {key: float(value) for key, value in sorted(self.values.items())},
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CpiData":
        """JSON sözlüğünden TÜFE verisini oluşturur ve doğrular."""
        if not isinstance(raw, dict):
            raise ValidationError("TÜFE dosyasının yapısı hatalı.")
        values: dict[str, Decimal] = {}
        for key, value in dict(raw.get("values", {})).items():
            parse_month_key(key)
            try:
                index = Decimal(str(value))
            except InvalidOperation as exc:
                raise ValidationError(f"{key} için TÜFE değeri geçerli değil.") from exc
            if not index.is_finite() or index <= 0:
                raise ValidationError(f"{key} için TÜFE değeri sıfırdan büyük olmalı.")
            values[key] = index
        return cls(
            source=str(raw.get("source", "TÜİK")),
            is_sample=bool(raw.get("is_sample", False)),
            values=values,
        )


@dataclass
class AppData:
    """Uygulamanın bütün verisi.

    Bütçeler: {"YYYY-MM": {kategori_id: kuruş}}.
    """

    schema_version: int
    settings: Settings
    categories: list[Category]
    budgets: dict[str, dict[str, int]]
    transactions: list[Transaction]
    recurring_rules: list[RecurringRule]
    goals: list[Goal]
    categorization_rules: list[CategorizationRule]

    def category_map(self) -> dict[str, Category]:
        """Kategori kimliği → kategori sözlüğü."""
        return {category.id: category for category in self.categories}

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {
            "schema_version": self.schema_version,
            "settings": self.settings.to_dict(),
            "categories": [category.to_dict() for category in self.categories],
            "budgets": {
                month: dict(sorted(limits.items()))
                for month, limits in sorted(self.budgets.items())
            },
            "transactions": [transaction.to_dict() for transaction in self.transactions],
            "recurring_rules": [rule.to_dict() for rule in self.recurring_rules],
            "goals": [goal.to_dict() for goal in self.goals],
            "categorization_rules": [rule.to_dict() for rule in self.categorization_rules],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AppData":
        """JSON sözlüğünden bütün veriyi oluşturur (alan doğrulamasıyla birlikte).

        Raises:
            ValidationError: Eksik ya da hatalı bir alan varsa.
        """
        try:
            return cls(
                schema_version=int(raw["schema_version"]),
                settings=Settings.from_dict(raw.get("settings", {})),
                categories=[Category.from_dict(item) for item in raw.get("categories", [])],
                budgets={
                    str(month): {str(cat): limit for cat, limit in dict(limits).items()}
                    for month, limits in dict(raw.get("budgets", {})).items()
                },
                transactions=[Transaction.from_dict(item) for item in raw.get("transactions", [])],
                recurring_rules=[
                    RecurringRule.from_dict(item) for item in raw.get("recurring_rules", [])
                ],
                goals=[Goal.from_dict(item) for item in raw.get("goals", [])],
                categorization_rules=[
                    CategorizationRule.from_dict(item)
                    for item in raw.get("categorization_rules", [])
                ],
            )
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise ValidationError(f"Veri dosyasında eksik ya da hatalı alan var: {exc}") from exc
