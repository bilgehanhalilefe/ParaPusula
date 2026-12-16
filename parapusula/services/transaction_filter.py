"""İşlem listesi filtresi ve filtrelenen satırların toplamı."""

from dataclasses import dataclass, field
from datetime import date

from parapusula.enums import PaymentMethod, TransactionKind
from parapusula.models import Transaction
from parapusula.utils.text import normalize_for_match


@dataclass(frozen=True)
class TransactionFilter:
    """İşlem listesi için filtre ölçütleri. Boş bırakılan ölçüt uygulanmaz.

    Açıklama araması Türkçe karakterlere duyarsızdır: "kahve dunyasi"
    araması "Kahve Dünyası" açıklamasını bulur.
    """

    start_date: date | None = None
    end_date: date | None = None
    kinds: frozenset[TransactionKind] = field(default_factory=frozenset)
    category_ids: frozenset[str] = field(default_factory=frozenset)
    payment_methods: frozenset[PaymentMethod] = field(default_factory=frozenset)
    min_amount: int | None = None
    max_amount: int | None = None
    search: str = ""

    def matches(self, tx: Transaction) -> bool:
        """İşlemin bütün ölçütlere uyup uymadığını söyler."""
        checks = (
            self.start_date is None or tx.date >= self.start_date,
            self.end_date is None or tx.date <= self.end_date,
            not self.kinds or tx.kind in self.kinds,
            not self.category_ids or tx.category_id in self.category_ids,
            not self.payment_methods or tx.payment_method in self.payment_methods,
            self.min_amount is None or tx.amount >= self.min_amount,
            self.max_amount is None or tx.amount <= self.max_amount,
        )
        if not all(checks):
            return False
        needle = normalize_for_match(self.search)
        return not needle or needle in normalize_for_match(tx.description)


@dataclass(frozen=True)
class Totals:
    """Bir işlem kümesinin gelir, gider ve net toplamı (kuruş)."""

    income: int
    expense: int
    count: int

    @property
    def net(self) -> int:
        """Gelir − gider."""
        return self.income - self.expense


def compute_totals(transactions: list[Transaction]) -> Totals:
    """İşlem listesinin toplamlarını hesaplar."""
    income = sum(tx.amount for tx in transactions if tx.kind is TransactionKind.INCOME)
    expense = sum(tx.amount for tx in transactions if tx.kind is TransactionKind.EXPENSE)
    return Totals(income=income, expense=expense, count=len(transactions))
