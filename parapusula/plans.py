"""Geleceğe dönük planlama modelleri: RecurringRule, Goal, GoalContribution.

``parapusula.models`` modülü 300 satırı aşmasın diye bu sınıflar ayrı bir
dosyada tutulur; ``parapusula.models`` onları yeniden dışa aktarır, bu yüzden
``from parapusula.models import Goal`` gibi içe aktarmalar aynen çalışır.
"""

from dataclasses import InitVar, dataclass, field
from datetime import date
from typing import Any

from parapusula.enums import Frequency, PaymentMethod, TransactionKind
from parapusula.exceptions import ValidationError
from parapusula.validation import (
    as_date,
    as_enum,
    as_optional_date,
    ensure_not_future,
    new_id,
    validate_amount,
    validate_name,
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
    allow_future: InitVar[bool] = False

    def __post_init__(self, allow_future: bool) -> None:
        self.date = as_date(self.date, "Katkı tarihi")
        if not allow_future:
            ensure_not_future(self.date, "Katkı tarihi")
        self.amount = validate_amount(self.amount, "Katkı tutarı")

    def to_dict(self) -> dict[str, Any]:
        """JSON'a yazılacak sözlüğü verir."""
        return {"date": self.date.isoformat(), "amount": self.amount}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "GoalContribution":
        """JSON sözlüğünden katkı oluşturur."""
        return cls(date=raw["date"], amount=raw["amount"], allow_future=True)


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
