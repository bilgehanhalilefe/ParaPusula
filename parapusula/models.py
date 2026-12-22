"""Alan (domain) modelleri: Transaction, Category, RecurringRule, Goal, CategorizationRule.

RecurringRule, Goal ve GoalContribution ``parapusula.plans`` içinde tanımlanır
ve buradan yeniden dışa aktarılır. Bütün modeller ``dataclass`` olarak
tanımlanır ve oluşturuldukları anda kendi alanlarını doğrular
(``__post_init__``). Kayıtlar arası tutarlılık
``parapusula.validation.validate_app_data`` ile denetlenir. Her modelde JSON'a
yazmak için ``to_dict`` ve JSON'dan okumak için ``from_dict`` bulunur.
"""

import re
from dataclasses import InitVar, dataclass, field
from datetime import date
from typing import Any

from parapusula.config import MAX_DESCRIPTION_LENGTH, MAX_KEYWORD_LENGTH
from parapusula.enums import Frequency, PaymentMethod, TransactionKind, TransactionSource
from parapusula.exceptions import ValidationError
from parapusula.plans import Goal, GoalContribution, RecurringRule
from parapusula.utils.dates import parse_iso_datetime
from parapusula.validation import (
    as_date,
    as_enum,
    ensure_not_future,
    new_id,
    now_iso,
    validate_amount,
    validate_name,
)

__all__ = [
    "CategorizationRule",
    "Category",
    "Frequency",
    "Goal",
    "GoalContribution",
    "PaymentMethod",
    "RecurringRule",
    "Transaction",
    "TransactionKind",
    "TransactionSource",
]

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass
class Category:
    """Gelir ya da gider kategorisi.

    Attributes:
        id: Okunabilir kısa kimlik (ör. "market").
        name: Görünen ad (ör. "Market").
        kind: Kategorinin türü (gelir/gider).
        color: Bütün grafiklerde kullanılan sabit renk ("#RRGGBB").
        icon: Emoji simge.
        is_default: Uygulamayla gelen varsayılan kategori mi.
        archived: Arşivlenmiş kategoriler yeni girişlerde görünmez, geçmişte kalır.
    """

    id: str
    name: str
    kind: TransactionKind
    color: str = "#8D99AE"
    icon: str = "📁"
    is_default: bool = False
    archived: bool = False

    def __post_init__(self) -> None:
        self.id = validate_name(self.id, "Kategori kimliği")
        self.name = validate_name(self.name, "Kategori adı")
        self.kind = as_enum(TransactionKind, self.kind, "Kategori türü")
        if not _HEX_COLOR.match(str(self.color)):
            raise ValidationError(f"'{self.color}' geçerli bir renk değil (#RRGGBB bekleniyor).")
        self.icon = str(self.icon or "").strip()[:4] or "📁"

    @property
    def label(self) -> str:
        """Simgeyle birlikte görünen ad: "🛒 Market"."""
        return f"{self.icon} {self.name}"

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind.value,
            "color": self.color,
            "icon": self.icon,
            "is_default": self.is_default,
            "archived": self.archived,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Category":
        """JSON sözlüğünden kategori oluşturur."""
        return cls(
            id=raw["id"],
            name=raw["name"],
            kind=raw["kind"],
            color=raw.get("color", "#8D99AE"),
            icon=raw.get("icon", "📁"),
            is_default=bool(raw.get("is_default", False)),
            archived=bool(raw.get("archived", False)),
        )


@dataclass
class Transaction:
    """Tek bir gelir ya da gider işlemi.

    Tutar her zaman pozitif ve kuruş cinsindendir (45050 = 450,50 ₺); yönü
    ``kind`` belirler.
    """

    kind: TransactionKind
    amount: int
    date: date
    category_id: str
    description: str = ""
    payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD
    source: TransactionSource = TransactionSource.MANUAL
    recurring_rule_id: str | None = None
    import_hash: str | None = None
    id: str = field(default_factory=new_id)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    allow_future: InitVar[bool] = False

    def __post_init__(self, allow_future: bool) -> None:
        self.kind = as_enum(TransactionKind, self.kind, "İşlem türü")
        self.amount = validate_amount(self.amount)
        self.date = as_date(self.date, "İşlem tarihi")
        if not allow_future:
            ensure_not_future(self.date, "İşlem tarihi")
        self.category_id = validate_name(self.category_id, "Kategori")
        self.description = str(self.description or "").strip()
        if len(self.description) > MAX_DESCRIPTION_LENGTH:
            raise ValidationError(f"Açıklama en fazla {MAX_DESCRIPTION_LENGTH} karakter olabilir.")
        self.payment_method = as_enum(PaymentMethod, self.payment_method, "Ödeme yöntemi")
        self.source = as_enum(TransactionSource, self.source, "Kaynak")
        parse_iso_datetime(self.created_at)
        parse_iso_datetime(self.updated_at)

    @property
    def signed_amount(self) -> int:
        """Gelirde artı, giderde eksi tutar (kuruş)."""
        return self.amount if self.kind is TransactionKind.INCOME else -self.amount

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {
            "id": self.id,
            "kind": self.kind.value,
            "amount": self.amount,
            "date": self.date.isoformat(),
            "category_id": self.category_id,
            "description": self.description,
            "payment_method": self.payment_method.value,
            "source": self.source.value,
            "recurring_rule_id": self.recurring_rule_id,
            "import_hash": self.import_hash,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Transaction":
        """JSON sözlüğünden işlem oluşturur.

        İleri tarih denetimi yalnızca yeni girişte yapılır. Bilgisayarın saati geri
        kalmışsa daha önce kaydedilmiş veri "bozuk" sayılmamalıdır.
        """
        return cls(
            id=raw["id"],
            kind=raw["kind"],
            amount=raw["amount"],
            date=raw["date"],
            category_id=raw["category_id"],
            description=raw.get("description", ""),
            payment_method=raw.get("payment_method", PaymentMethod.DEBIT_CARD.value),
            source=raw.get("source", TransactionSource.MANUAL.value),
            recurring_rule_id=raw.get("recurring_rule_id"),
            import_hash=raw.get("import_hash"),
            created_at=raw.get("created_at") or now_iso(),
            updated_at=raw.get("updated_at") or now_iso(),
            allow_future=True,
        )


@dataclass
class CategorizationRule:
    """Ekstre içe aktarırken açıklamada geçen anahtar kelimeye göre kategori atama kuralı.

    Birden çok kural eşleşirse önceliği (``priority``) yüksek olan kazanır.
    """

    keyword: str
    category_id: str
    priority: int = 10
    id: str = field(default_factory=new_id)

    def __post_init__(self) -> None:
        self.keyword = validate_name(self.keyword, "Anahtar kelime", MAX_KEYWORD_LENGTH)
        self.category_id = validate_name(self.category_id, "Kategori")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise ValidationError("Öncelik bir tam sayı olmalı.")
        if not 0 <= self.priority <= 1000:
            raise ValidationError("Öncelik 0 ile 1000 arasında olmalı.")

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {
            "id": self.id,
            "keyword": self.keyword,
            "category_id": self.category_id,
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CategorizationRule":
        """JSON sözlüğünden kural oluşturur."""
        return cls(
            id=raw["id"],
            keyword=raw["keyword"],
            category_id=raw["category_id"],
            priority=raw.get("priority", 10),
        )
