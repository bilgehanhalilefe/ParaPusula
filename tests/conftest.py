"""Ortak test fixture'ları.

Testler gerçek ``data/`` klasörüne asla dokunmaz: ya bellek içi repository
ya da pytest'in her test için verdiği geçici klasör (``tmp_path``) kullanılır.
Tarihler sabittir (``FIXED_TODAY``); böylece testler hangi gün çalışırsa
çalışsın aynı sonucu verir.
"""

from datetime import date
from decimal import Decimal

import pytest

from parapusula.app_data import AppData, CpiData
from parapusula.defaults import default_app_data
from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.models import Transaction
from parapusula.storage.memory_repository import MemoryRepository

FIXED_TODAY = date(2026, 6, 20)


def make_tx(
    amount: int,
    day: date,
    category_id: str = "market",
    kind: TransactionKind = TransactionKind.EXPENSE,
    description: str = "",
    source: TransactionSource = TransactionSource.MANUAL,
    recurring_rule_id: str | None = None,
    payment_method: PaymentMethod = PaymentMethod.DEBIT_CARD,
) -> Transaction:
    """Testlerde kısa yoldan işlem oluşturur."""
    return Transaction(
        kind=kind,
        amount=amount,
        date=day,
        category_id=category_id,
        description=description,
        source=source,
        recurring_rule_id=recurring_rule_id,
        payment_method=payment_method,
    )


def income(
    amount: int, day: date, category_id: str = "burs_kyk", description: str = ""
) -> Transaction:
    """Testlerde kısa yoldan gelir işlemi oluşturur."""
    return make_tx(amount, day, category_id, TransactionKind.INCOME, description)


@pytest.fixture
def today() -> date:
    """Testlerin "bugün" kabul ettiği sabit tarih."""
    return FIXED_TODAY


@pytest.fixture
def empty_data() -> AppData:
    """Varsayılan kategorilerle boş veri."""
    return default_app_data()


@pytest.fixture
def small_data() -> AppData:
    """Üç aylık küçük ve deterministik veri seti (Nisan-Haziran 2026)."""
    data = default_app_data()
    data.transactions = [
        income(500000, date(2026, 4, 1), "burs_kyk", "KYK bursu"),
        income(300000, date(2026, 4, 5), "harclik", "Harçlık"),
        make_tx(100000, date(2026, 4, 3), "market", description="Migros"),
        make_tx(20000, date(2026, 4, 4), "yemek_kafe", description="Kahve"),
        make_tx(150000, date(2026, 4, 1), "kira_yurt", description="Yurt"),
        income(500000, date(2026, 5, 1), "burs_kyk", "KYK bursu"),
        make_tx(120000, date(2026, 5, 3), "market", description="Migros"),
        make_tx(30000, date(2026, 5, 9), "yemek_kafe", description="Kahve"),
        make_tx(150000, date(2026, 5, 1), "kira_yurt", description="Yurt"),
        income(500000, date(2026, 6, 1), "burs_kyk", "KYK bursu"),
        make_tx(60000, date(2026, 6, 2), "market", description="BİM"),
        make_tx(150000, date(2026, 6, 1), "kira_yurt", description="Yurt"),
    ]
    data.budgets = {"2026-04": {"market": 110000, "yemek_kafe": 25000}}
    return data


@pytest.fixture
def memory_repo(small_data: AppData) -> MemoryRepository:
    """Küçük veri setiyle dolu bellek içi repository."""
    cpi = CpiData(
        source="Test",
        is_sample=False,
        values={"2026-04": Decimal("100"), "2026-05": Decimal("110"), "2026-06": Decimal("121")},
    )
    return MemoryRepository(small_data, cpi)


@pytest.fixture
def empty_repo() -> MemoryRepository:
    """Boş bellek içi repository."""
    return MemoryRepository()
