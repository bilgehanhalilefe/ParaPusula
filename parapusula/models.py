"""Alan (domain) modelleri: Transaction, Category, RecurringRule, Goal, CategorizationRule.

Bütün modeller ``dataclass`` olarak tanımlanır ve oluşturuldukları anda kendi
alanlarını doğrular (``__post_init__``). Kayıtlar arası tutarlılık
``parapusula.validation.validate_app_data`` ile denetlenir. Her modelde JSON'a
yazmak için ``to_dict`` ve JSON'dan okumak için ``from_dict`` bulunur.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from parapusula.config import MAX_DESCRIPTION_LENGTH, MAX_KEYWORD_LENGTH
from parapusula.enums import Frequency, PaymentMethod, TransactionKind, TransactionSource
from parapusula.exceptions import ValidationError
from parapusula.utils.dates import parse_iso_datetime
from parapusula.validation import (
    as_date,
    as_enum,
    as_optional_date,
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

    def __post_init__(self) -> None:
        self.kind = as_enum(TransactionKind, self.kind, "İşlem türü")
        self.amount = validate_amount(self.amount)
        self.date = ensure_not_future(as_date(self.date, "İşlem tarihi"), "İşlem tarihi")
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
        """JSON sözlüğünden işlem oluşturur."""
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
        )


@dataclass
class RecurringRule:
    """Düzenli tekrarlanan gelir ya da gider kuralı (abonelik, burs vb.).

    ``day`` alanının anlamı sıklığa göre değişir:
        * Aylık ve yıllık: ayın günü (1-31). Kısa aylarda ayın son gününe kayar.
        * Haftalık: haftanın günü (1 = Pazartesi ... 7 = Pazar).
    Yıllık kurallarda ay, başlangıç tarihinin ayıdır.
    """

    name: str
    kind: TransactionKind
    amount: int
    category_id: str
    frequency: Frequency
    day: int
    start_date: date
    end_date: date | None = None
    last_generated: date | None = None
    active: bool = True
    payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD
    id: str = field(default_factory=new_id)

    def __post_init__(self) -> None:
        self.name = validate_name(self.name, "Kural adı")
        self.kind = as_enum(TransactionKind, self.kind, "İşlem türü")
        self.amount = validate_amount(self.amount)
        self.category_id = validate_name(self.category_id, "Kategori")
        self.frequency = as_enum(Frequency, self.frequency, "Sıklık")
        self.payment_method = as_enum(PaymentMethod, self.payment_method, "Ödeme yöntemi")
        if isinstance(self.day, bool) or not isinstance(self.day, int):
            raise ValidationError("Gün bir tam sayı olmalı.")
        max_day = 7 if self.frequency is Frequency.WEEKLY else 31
        if not 1 <= self.day <= max_day:
            raise ValidationError(f"Gün 1 ile {max_day} arasında olmalı.")
        self.start_date = as_date(self.start_date, "Başlangıç tarihi")
        self.end_date = as_optional_date(self.end_date, "Bitiş tarihi")
        self.last_generated = as_optional_date(self.last_generated, "Son üretim tarihi")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValidationError("Bitiş tarihi başlangıç tarihinden önce olamaz.")

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind.value,
            "amount": self.amount,
            "category_id": self.category_id,
            "frequency": self.frequency.value,
            "day": self.day,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "last_generated": self.last_generated.isoformat() if self.last_generated else None,
            "active": self.active,
            "payment_method": self.payment_method.value,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "RecurringRule":
        """JSON sözlüğünden kural oluşturur."""
        return cls(
            id=raw["id"],
            name=raw["name"],
            kind=raw["kind"],
            amount=raw["amount"],
            category_id=raw["category_id"],
            frequency=raw["frequency"],
            day=raw["day"],
            start_date=raw["start_date"],
            end_date=raw.get("end_date"),
            last_generated=raw.get("last_generated"),
            active=bool(raw.get("active", True)),
            payment_method=raw.get("payment_method", PaymentMethod.DEBIT_CARD.value),
        )


@dataclass
class GoalContribution:
    """Bir hedefe ayrılan para.

    Katkı bir işlem değildir: gelir ya da gider oluşturmaz, yalnızca zaten
    biriktirilmiş paranın hangi hedefe ayrıldığını gösterir.
    """

    date: date
    amount: int

    def __post_init__(self) -> None:
        self.date = ensure_not_future(as_date(self.date, "Katkı tarihi"), "Katkı tarihi")
        self.amount = validate_amount(self.amount, "Katkı tutarı")

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {"date": self.date.isoformat(), "amount": self.amount}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "GoalContribution":
        """JSON sözlüğünden katkı oluşturur."""
        return cls(date=raw["date"], amount=raw["amount"])


@dataclass
class Goal:
    """Birikim hedefi (ör. laptop almak)."""

    name: str
    target_amount: int
    target_date: date
    contributions: list[GoalContribution] = field(default_factory=list)
    id: str = field(default_factory=new_id)

    def __post_init__(self) -> None:
        self.name = validate_name(self.name, "Hedef adı")
        self.target_amount = validate_amount(self.target_amount, "Hedef tutarı")
        self.target_date = as_date(self.target_date, "Hedef tarihi")

    @property
    def saved_amount(self) -> int:
        """Şimdiye kadar ayrılan toplam tutar (kuruş)."""
        return sum(contribution.amount for contribution in self.contributions)

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {
            "id": self.id,
            "name": self.name,
            "target_amount": self.target_amount,
            "target_date": self.target_date.isoformat(),
            "contributions": [item.to_dict() for item in self.contributions],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Goal":
        """JSON sözlüğünden hedef oluşturur."""
        return cls(
            id=raw["id"],
            name=raw["name"],
            target_amount=raw["target_amount"],
            target_date=raw["target_date"],
            contributions=[
                GoalContribution.from_dict(item) for item in raw.get("contributions", [])
            ],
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
