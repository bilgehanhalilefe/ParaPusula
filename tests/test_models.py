"""Model testleri: doğrulama hataları ve JSON dönüşümleri."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from parapusula.app_data import AppData, CpiData, Settings
from parapusula.defaults import default_app_data, default_categories, other_category_id
from parapusula.enums import (
    Frequency,
    PaymentMethod,
    TransactionKind,
    TransactionSource,
)
from parapusula.exceptions import ValidationError
from parapusula.models import (
    CategorizationRule,
    Category,
    Goal,
    GoalContribution,
    RecurringRule,
    Transaction,
)
from parapusula.validation import validate_app_data
from tests.conftest import make_tx


def test_transaction_valid_roundtrip() -> None:
    tx = make_tx(45050, date(2026, 5, 14), description="  Haftalık alışveriş  ")
    assert tx.description == "Haftalık alışveriş"
    assert tx.signed_amount == -45050
    again = Transaction.from_dict(tx.to_dict())
    assert again == tx


@pytest.mark.parametrize("amount", [0, -100, 1.5, "100", True, 1_000_000_001])
def test_transaction_rejects_invalid_amount(amount: object) -> None:
    with pytest.raises(ValidationError):
        make_tx(amount, date(2026, 5, 1))  # type: ignore[arg-type]


def test_transaction_rejects_future_date_and_long_description() -> None:
    with pytest.raises(ValidationError, match="ileri"):
        make_tx(100, date.today() + timedelta(days=1))
    with pytest.raises(ValidationError, match="200"):
        make_tx(100, date(2026, 5, 1), description="a" * 201)
    make_tx(100, date(2026, 5, 1), description="a" * 200)


def test_transaction_rejects_bad_enums_and_dates() -> None:
    with pytest.raises(ValidationError):
        Transaction(kind="borc", amount=100, date=date(2026, 1, 1), category_id="market")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Transaction(
            kind=TransactionKind.EXPENSE,
            amount=100,
            date="2026-13-01",  # type: ignore[arg-type]
            category_id="market",
        )
    with pytest.raises(ValidationError):
        Transaction(kind=TransactionKind.EXPENSE, amount=100, date=12, category_id="market")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        make_tx(100, date(2026, 1, 1), category_id="  ")


def test_enum_labels_are_turkish() -> None:
    assert PaymentMethod.DEBIT_CARD.label == "Banka kartı"
    assert PaymentMethod.TRANSFER.label == "Havale/EFT"
    assert TransactionKind.INCOME.label == "Gelir"
    assert TransactionKind.EXPENSE.label == "Gider"
    assert TransactionSource.IMPORT.label == "İçe aktarma"
    assert Frequency.WEEKLY.label == "Haftalık"


def test_category_validation() -> None:
    category = Category(id="market", name="Market", kind="expense", color="#4C9F70", icon="🛒")  # type: ignore[arg-type]
    assert category.kind is TransactionKind.EXPENSE
    assert category.label == "🛒 Market"
    assert Category.from_dict(category.to_dict()) == category
    with pytest.raises(ValidationError):
        Category(id="x", name="X", kind=TransactionKind.EXPENSE, color="kırmızı")
    with pytest.raises(ValidationError):
        Category(id="x", name="", kind=TransactionKind.EXPENSE)
    assert Category(id="x", name="X", kind=TransactionKind.EXPENSE, icon="").icon == "📁"


def test_recurring_rule_validation() -> None:
    rule = RecurringRule(
        name="Müzik",
        kind=TransactionKind.EXPENSE,
        amount=9900,
        category_id="abonelikler",
        frequency=Frequency.MONTHLY,
        day=31,
        start_date=date(2026, 1, 15),
    )
    assert RecurringRule.from_dict(rule.to_dict()) == rule
    with pytest.raises(ValidationError):
        RecurringRule(
            "H", TransactionKind.EXPENSE, 100, "market", Frequency.WEEKLY, 8, date(2026, 1, 1)
        )
    with pytest.raises(ValidationError):
        RecurringRule(
            "M", TransactionKind.EXPENSE, 100, "market", Frequency.MONTHLY, 0, date(2026, 1, 1)
        )
    with pytest.raises(ValidationError):
        RecurringRule(
            "M", TransactionKind.EXPENSE, 100, "market", Frequency.MONTHLY, "5", date(2026, 1, 1)
        )  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="Bitiş"):
        RecurringRule(
            "M",
            TransactionKind.EXPENSE,
            100,
            "market",
            Frequency.MONTHLY,
            5,
            date(2026, 2, 1),
            end_date=date(2026, 1, 1),
        )


def test_goal_and_contribution() -> None:
    goal = Goal(
        name="Laptop",
        target_amount=3_000_000,
        target_date=date(2027, 6, 30),
        contributions=[GoalContribution(date(2026, 5, 1), 250000)],
    )
    assert goal.saved_amount == 250000
    assert Goal.from_dict(goal.to_dict()) == goal
    with pytest.raises(ValidationError):
        GoalContribution(date.today() + timedelta(days=3), 100)
    with pytest.raises(ValidationError):
        Goal(name="X", target_amount=0, target_date=date(2027, 1, 1))


def test_categorization_rule_validation() -> None:
    rule = CategorizationRule(keyword="migros", category_id="market", priority=10)
    assert CategorizationRule.from_dict(rule.to_dict()) == rule
    with pytest.raises(ValidationError):
        CategorizationRule(keyword="", category_id="market")
    with pytest.raises(ValidationError):
        CategorizationRule(keyword="a", category_id="market", priority=-1)
    with pytest.raises(ValidationError):
        CategorizationRule(keyword="a", category_id="market", priority=1.5)  # type: ignore[arg-type]


def test_settings_validation() -> None:
    assert Settings().budget_warning_ratio == Decimal("0.8")
    assert Settings.from_dict({"budget_warning_ratio": 0.75}).budget_warning_ratio == Decimal(
        "0.75"
    )
    with pytest.raises(ValidationError):
        Settings(budget_warning_ratio=Decimal("1.5"))
    with pytest.raises(ValidationError):
        Settings(currency="USD")
    with pytest.raises(ValidationError):
        Settings(budget_warning_ratio="abc")  # type: ignore[arg-type]


def test_cpi_data_validation() -> None:
    cpi = CpiData.from_dict({"source": "TÜİK", "is_sample": False, "values": {"2026-01": 100.5}})
    assert cpi.values["2026-01"] == Decimal("100.5")
    assert CpiData.from_dict(cpi.to_dict()) == cpi
    with pytest.raises(ValidationError):
        CpiData.from_dict({"values": {"2026-01": -1}})
    with pytest.raises(ValidationError):
        CpiData.from_dict({"values": {"2026-13": 100}})
    with pytest.raises(ValidationError):
        CpiData.from_dict({"values": {"2026-01": "abc"}})
    with pytest.raises(ValidationError):
        CpiData.from_dict([])  # type: ignore[arg-type]


def test_default_categories() -> None:
    categories = default_categories()
    expense = [c for c in categories if c.kind is TransactionKind.EXPENSE]
    income = [c for c in categories if c.kind is TransactionKind.INCOME]
    assert len(expense) == 13
    assert len(income) == 5
    assert len({c.color for c in categories}) == len(categories)
    assert other_category_id(TransactionKind.EXPENSE) == "diger"
    assert other_category_id(TransactionKind.INCOME) == "diger_gelir"


def test_app_data_roundtrip(small_data: AppData) -> None:
    again = AppData.from_dict(small_data.to_dict())
    assert again.to_dict() == small_data.to_dict()
    with pytest.raises(ValidationError):
        AppData.from_dict({"categories": []})


def test_validate_app_data_detects_inconsistencies() -> None:
    data = default_app_data()
    validate_app_data(data)

    data.transactions.append(make_tx(100, date(2026, 1, 1), category_id="yok"))
    with pytest.raises(ValidationError, match="kategorisi"):
        validate_app_data(data)

    data = default_app_data()
    data.transactions.append(make_tx(100, date(2026, 1, 1), category_id="burs_kyk"))
    with pytest.raises(ValidationError, match="uyumlu"):
        validate_app_data(data)

    data = default_app_data()
    data.budgets = {"2026-1": {"market": 100}}
    with pytest.raises(ValidationError):
        validate_app_data(data)

    data = default_app_data()
    data.budgets = {"2026-01": {"yok": 100}}
    with pytest.raises(ValidationError):
        validate_app_data(data)

    data = default_app_data()
    data.categories.append(data.categories[0])
    with pytest.raises(ValidationError, match="Aynı"):
        validate_app_data(data)

    data = default_app_data()
    data.categorization_rules.append(CategorizationRule(keyword="x", category_id="yok"))
    with pytest.raises(ValidationError):
        validate_app_data(data)

    data = default_app_data()
    data.recurring_rules.append(
        RecurringRule(
            "Burs", TransactionKind.INCOME, 100, "market", Frequency.MONTHLY, 1, date(2026, 1, 1)
        )
    )
    with pytest.raises(ValidationError):
        validate_app_data(data)
