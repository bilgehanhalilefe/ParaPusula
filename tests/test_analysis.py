"""analysis modülü testleri: aylık özet, değişim, kategori tabloları, haftanın günleri."""

from datetime import date
from decimal import Decimal

import pandas as pd

from parapusula.app_data import AppData
from parapusula.enums import TransactionSource
from parapusula.services.analysis import (
    average_monthly_income,
    category_change_table,
    category_month_table,
    category_totals,
    compute_change,
    daily_heatmap,
    monthly_summaries,
    monthly_summary,
    months_with_data,
    top_expenses,
    weekday_averages,
    weekend_ratio,
)
from parapusula.services.frames import transactions_to_frame
from tests.conftest import income, make_tx


def test_monthly_summary(small_data: AppData) -> None:
    frame = transactions_to_frame(small_data.transactions)
    april = monthly_summary(frame, "2026-04")
    assert (april.income, april.expense, april.net) == (800000, 270000, 530000)
    assert april.savings_rate == Decimal("0.6625")
    empty = monthly_summary(frame, "2025-01")
    assert empty.savings_rate is None  # gelir 0 → hesaplanamaz
    assert [s.month for s in monthly_summaries(frame, ["2026-04", "2026-05"])] == [
        "2026-04",
        "2026-05",
    ]
    assert months_with_data(frame) == ["2026-04", "2026-05", "2026-06"]
    assert months_with_data(transactions_to_frame([])) == []


def test_monthly_summary_until_day_counts_only_first_days() -> None:
    frame = transactions_to_frame(
        [
            income(500000, date(2026, 5, 1)),
            make_tx(10000, date(2026, 5, 10)),
            make_tx(20000, date(2026, 5, 11)),
            income(70000, date(2026, 5, 25)),
        ]
    )
    partial = monthly_summary(frame, "2026-05", until_day=10)
    assert (partial.income, partial.expense) == (500000, 10000)
    full = monthly_summary(frame, "2026-05")
    assert (full.income, full.expense) == (570000, 30000)


def test_frame_keeps_amounts_as_int64(small_data: AppData) -> None:
    frame = transactions_to_frame(small_data.transactions)
    assert str(frame["amount"].dtype) == "int64"
    assert str(transactions_to_frame([])["amount"].dtype) == "int64"


def test_compute_change_including_zero_previous() -> None:
    change = compute_change(120, 100)
    assert change.ratio == Decimal("0.2")
    assert change.difference == 20
    assert not change.is_new
    assert compute_change(80, 100).ratio == Decimal("-0.2")
    new = compute_change(100, 0)
    assert new.is_new
    assert new.ratio is None
    same = compute_change(0, 0)
    assert same.ratio == 0
    assert not same.is_new


def test_category_totals_and_tables(small_data: AppData) -> None:
    frame = transactions_to_frame(small_data.transactions)
    assert category_totals(frame, "2026-05") == {
        "kira_yurt": 150000,
        "market": 120000,
        "yemek_kafe": 30000,
    }
    assert category_totals(frame, "2026-05", until_day=5) == {"kira_yurt": 150000, "market": 120000}

    months = ["2026-04", "2026-05", "2026-06"]
    table = category_month_table(frame, months)
    assert table.loc["market"].tolist() == [100000, 120000, 60000]
    assert table.loc["yemek_kafe"].tolist() == [20000, 30000, 0]
    assert str(table.dtypes.iloc[0]) == "int64"

    changes = category_change_table(table)
    assert list(changes.columns) == ["2026-05", "2026-06"]
    assert changes.at["market", "2026-05"] == Decimal("0.2")
    assert changes.at["market", "2026-06"] == Decimal("-0.5")
    assert changes.at["yemek_kafe", "2026-06"] == Decimal("-1")


def _weekday_frame() -> pd.DataFrame:
    # 1 Haziran 2026 pazartesi. 1-14 Haziran: her günden 2 tane.
    return transactions_to_frame(
        [
            make_tx(10000, date(2026, 6, 1)),
            make_tx(10000, date(2026, 6, 1)),
            make_tx(10000, date(2026, 6, 1)),
            make_tx(30000, date(2026, 6, 6), "eglence"),
            make_tx(
                150000,
                date(2026, 6, 2),
                "kira_yurt",
                source=TransactionSource.RECURRING,
                recurring_rule_id="kural",
            ),
        ]
    )


def test_weekday_average_divides_by_day_count_not_transaction_count() -> None:
    stats = weekday_averages(_weekday_frame(), date(2026, 6, 1), date(2026, 6, 14))
    monday = stats[0]
    assert monday.total == 30000
    assert monday.day_count == 2
    assert monday.average == Decimal(15000)  # işlem sayısına bölünseydi 10.000 olurdu
    assert stats[1].total == 0  # düzenli kira hariç tutulur
    assert stats[5].average == Decimal(15000)
    # Hafta sonu: 30.000 / 4 gün = 7.500; hafta içi: 30.000 / 10 gün = 3.000
    assert weekend_ratio(stats) == Decimal("2.5")


def test_weekend_ratio_without_weekday_spending() -> None:
    frame = transactions_to_frame([make_tx(100, date(2026, 6, 6))])
    stats = weekday_averages(frame, date(2026, 6, 1), date(2026, 6, 7))
    assert weekend_ratio(stats) is None


def test_daily_heatmap() -> None:
    heatmap = daily_heatmap(_weekday_frame(), date(2026, 6, 3), date(2026, 6, 14))
    assert heatmap.shape == (7, 2)
    first_week = heatmap.columns[0]
    assert first_week == date(2026, 6, 1)
    assert heatmap.isna().at[0, first_week]  # 1 Haziran dönem dışında
    assert heatmap.at[5, first_week] == 30000
    assert heatmap.at[2, first_week] == 0


def test_top_expenses(small_data: AppData) -> None:
    frame = transactions_to_frame(small_data.transactions)
    top = top_expenses(frame, date(2026, 4, 1), date(2026, 6, 30), count=3)
    assert top["amount"].tolist() == [150000, 150000, 150000]
    assert len(top_expenses(frame, date(2026, 4, 1), date(2026, 4, 30))) == 3


def test_average_monthly_income() -> None:
    frame = transactions_to_frame(
        [
            income(300000, date(2026, 3, 1)),
            income(600000, date(2026, 5, 1)),
            income(999999, date(2026, 6, 1)),
        ]
    )
    # Haziran için: Mart-Mayıs arasında gelirli aylar Mart ve Mayıs → 450.000
    assert average_monthly_income(frame, "2026-06") == 450000
    only_current = transactions_to_frame([income(100000, date(2026, 6, 1))])
    assert average_monthly_income(only_current, "2026-06") == 100000
    assert average_monthly_income(transactions_to_frame([]), "2026-06") == 0
