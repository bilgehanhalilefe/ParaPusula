"""forecast modülü testleri: ay sonu ve gelecek ay tahmini."""

from datetime import date
from decimal import Decimal

import pandas as pd

from parapusula.enums import Frequency, TransactionKind, TransactionSource
from parapusula.models import RecurringRule
from parapusula.services.forecast import (
    fallback_daily_rate,
    month_end_forecast,
    next_month_forecast,
)
from parapusula.services.frames import transactions_to_frame
from tests.conftest import income, make_tx


def _rule(name: str, kind: TransactionKind, amount: int, category: str, day: int) -> RecurringRule:
    return RecurringRule(
        name=name,
        kind=kind,
        amount=amount,
        category_id=category,
        frequency=Frequency.MONTHLY,
        day=day,
        start_date=date(2026, 1, 1),
        id=name,
    )


RULES = [
    _rule("yurt", TransactionKind.EXPENSE, 150000, "kira_yurt", 1),
    _rule("telefon", TransactionKind.EXPENSE, 45000, "faturalar", 25),
    _rule("is", TransactionKind.INCOME, 100000, "maas", 28),
]


def _june_frame() -> pd.DataFrame:
    return transactions_to_frame(
        [
            make_tx(
                150000,
                date(2026, 6, 1),
                "kira_yurt",
                source=TransactionSource.RECURRING,
                recurring_rule_id="yurt",
            ),
            make_tx(25000, date(2026, 6, 4), "market"),
            make_tx(15000, date(2026, 6, 18), "yemek_kafe"),
            income(500000, date(2026, 6, 1)),
        ]
    )


def test_month_end_forecast_separates_recurring_and_variable() -> None:
    forecast = month_end_forecast(_june_frame(), RULES, date(2026, 6, 20))
    assert forecast.elapsed_days == 20
    assert forecast.remaining_days == 10
    assert forecast.recurring_expense == 150000 + 45000  # gerçekleşen yurt + gelecek telefon
    assert forecast.variable_expense == 40000
    assert forecast.daily_rate == Decimal(2000)
    assert not forecast.used_fallback
    assert forecast.projected_expense == 195000 + 40000 + 20000
    assert forecast.income_so_far == 500000
    assert forecast.expected_recurring_income == 100000
    assert forecast.projected_net == 600000 - 255000


def test_month_end_forecast_ignores_inactive_rules() -> None:
    inactive = _rule("pasif", TransactionKind.EXPENSE, 99999, "faturalar", 30)
    inactive.active = False
    forecast = month_end_forecast(_june_frame(), [*RULES, inactive], date(2026, 6, 20))
    assert forecast.recurring_expense == 195000


def test_early_month_uses_three_month_history() -> None:
    frame = transactions_to_frame(
        [
            make_tx(30000, date(2026, 4, 10)),  # Nisan: 30 gün
            make_tx(31000, date(2026, 5, 10)),  # Mayıs: 31 gün
            make_tx(5000, date(2026, 6, 2)),
            make_tx(
                150000,
                date(2026, 5, 1),
                "kira_yurt",
                source=TransactionSource.RECURRING,
                recurring_rule_id="yurt",
            ),
        ]
    )
    rate = fallback_daily_rate(frame, "2026-06")
    assert rate == Decimal(61000) / Decimal(61)  # düzenli kira hariç; Mart'ta veri yok
    forecast = month_end_forecast(frame, [], date(2026, 6, 3))
    assert forecast.used_fallback
    assert forecast.daily_rate == Decimal(1000)
    assert forecast.projected_expense == 5000 + 1000 * 27


def test_early_month_without_history_keeps_current_rate() -> None:
    frame = transactions_to_frame([make_tx(3000, date(2026, 6, 2))])
    forecast = month_end_forecast(frame, [], date(2026, 6, 3))
    assert not forecast.used_fallback
    assert forecast.daily_rate == Decimal(1000)


def test_next_month_weighted_average() -> None:
    frame = transactions_to_frame(
        [
            make_tx(80000, date(2026, 3, 5)),
            make_tx(100000, date(2026, 4, 5)),
            make_tx(120000, date(2026, 5, 5)),
            make_tx(99999, date(2026, 6, 5)),  # içinde bulunulan ay kullanılmaz
            make_tx(
                150000,
                date(2026, 5, 1),
                "kira_yurt",
                source=TransactionSource.RECURRING,
                recurring_rule_id="yurt",
            ),
        ]
    )
    forecast = next_month_forecast(frame, RULES, "2026-06")
    assert forecast.month == "2026-07"
    assert forecast.has_enough_data
    assert forecast.months_used == ["2026-05", "2026-04", "2026-03"]
    items = {item.category_id: item for item in forecast.items}
    # 0,5 × 120.000 + 0,3 × 100.000 + 0,2 × 80.000 = 106.000
    assert items["market"].variable == 106000
    assert items["kira_yurt"].recurring == 150000
    assert items["kira_yurt"].variable == 0  # düzenli işlem ortalamaya girmez
    assert items["faturalar"].total == 45000
    assert forecast.total == 106000 + 150000 + 45000


def test_next_month_renormalizes_weights_and_requires_two_months() -> None:
    two_months = transactions_to_frame(
        [make_tx(100000, date(2026, 4, 5)), make_tx(200000, date(2026, 5, 5))]
    )
    forecast = next_month_forecast(two_months, [], "2026-06")
    # (0,5 × 200.000 + 0,3 × 100.000) / 0,8 = 162.500
    assert forecast.items[0].variable == 162500

    one_month = transactions_to_frame([make_tx(100000, date(2026, 5, 5))])
    insufficient = next_month_forecast(one_month, RULES, "2026-06")
    assert not insufficient.has_enough_data
    assert insufficient.items == []
    assert insufficient.total == 0
