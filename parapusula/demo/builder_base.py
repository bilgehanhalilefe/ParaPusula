"""Demo üretecinin temel sınıfı (deterministik yardımcılar)."""

import random
import uuid
from datetime import date

from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.models import Transaction
from parapusula.utils.dates import (
    add_months,
    clamp_day,
    month_end,
    month_key,
    month_start,
    parse_month_key,
)

EXPENSE, INCOME = TransactionKind.EXPENSE, TransactionKind.INCOME


class DemoBuilderBase:
    """Demo üretecinin ortak yardımcıları: deterministik kimlik, tutar ve işlem ekleme.

    Bütün rastgelelik tek bir ``random.Random(seed)`` nesnesinden gelir; bu
    yüzden aynı seed ve aynı gün her zaman birebir aynı veriyi üretir.
    """

    def __init__(self, today: date, months: int, seed: int) -> None:
        self.rng = random.Random(seed)
        self.today = today
        self.current_month = month_key(today)
        self.start_month = add_months(self.current_month, -months)
        self.start = month_start(self.start_month)
        self.transactions: list[Transaction] = []

    # -- küçük yardımcılar -------------------------------------------------
    def _id(self) -> str:
        return str(uuid.UUID(int=self.rng.getrandbits(128), version=4))

    def _amount(self, bounds: tuple[int, int]) -> int:
        """Aralıktan üçgen dağılımlı kuruş tutarı (iki düzgün sayının ortalaması)."""
        low, high = bounds[0] * 100, bounds[1] * 100
        return (self.rng.randint(low, high) + self.rng.randint(low, high)) // 2

    def _method(self) -> PaymentMethod:
        options = [PaymentMethod.DEBIT_CARD, PaymentMethod.CASH, PaymentMethod.CREDIT_CARD]
        return self.rng.choices(options, weights=[6, 2, 2])[0]

    def _add(
        self,
        day: date,
        category_id: str,
        amount: int,
        description: str,
        *,
        kind: TransactionKind = EXPENSE,
        method: PaymentMethod | None = None,
        rule_id: str | None = None,
    ) -> None:
        if not self.start <= day <= self.today:
            return
        stamp = f"{day.isoformat()}T{self.rng.randint(8, 22):02d}:{self.rng.randint(0, 59):02d}:00"
        self.transactions.append(
            Transaction(
                id=self._id(),
                kind=kind,
                amount=amount,
                date=day,
                category_id=category_id,
                description=description,
                payment_method=method or self._method(),
                source=TransactionSource.RECURRING if rule_id else TransactionSource.MANUAL,
                recurring_rule_id=rule_id,
                created_at=stamp,
                updated_at=stamp,
            )
        )

    def _day_in(self, month: str, day: int) -> date:
        year, month_number = parse_month_key(month)
        return clamp_day(year, month_number, day)

    def _random_day(self, month: str) -> date:
        return self._day_in(month, self.rng.randint(1, month_end(month).day))
