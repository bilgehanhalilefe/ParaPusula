"""Öneri motoru kuralları 1-8: her kural için tetiklenen ve tetiklenmeyen birer durum."""

from datetime import date, timedelta

from parapusula.insights.base import Severity
from parapusula.insights.rules.budget import (
    BudgetExceededRule,
    BudgetNearLimitRule,
    MonthEndDeficitRule,
)
from parapusula.insights.rules.habits import (
    SavingsRateChangeRule,
    SmallFrequentExpensesRule,
    WeekendSpendingRule,
)
from parapusula.insights.rules.spending import (
    CategoryDecreaseRule,
    CategoryIncreaseRule,
)
from parapusula.models import Transaction
from parapusula.utils.dates import iter_days
from tests.conftest import income, make_tx
from tests.insight_support import ctx, run


# 1 ----------------------------------------------------------------------
def test_category_increase() -> None:
    triggered = run(
        CategoryIncreaseRule,
        ctx([make_tx(100000, date(2026, 4, 3)), make_tx(130000, date(2026, 5, 3))]),
    )
    assert len(triggered) == 1
    assert triggered[0].severity is Severity.WARNING
    assert "Market kategorisinde harcama geçen aya göre %30 arttı" in triggered[0].message

    small_rise = ctx([make_tx(100000, date(2026, 4, 3)), make_tx(110000, date(2026, 5, 3))])
    assert run(CategoryIncreaseRule, small_rise) == []
    tiny_share = ctx(
        [
            make_tx(1000, date(2026, 4, 3), "yemek_kafe"),
            make_tx(2000, date(2026, 5, 3), "yemek_kafe"),
            make_tx(1000000, date(2026, 5, 1), "kira_yurt"),
        ]
    )
    assert run(CategoryIncreaseRule, tiny_share) == []


def test_current_month_compares_with_same_period() -> None:
    context = ctx(
        [
            make_tx(10000, date(2026, 5, 5)),
            make_tx(99999, date(2026, 5, 25)),
            make_tx(20000, date(2026, 6, 5)),
        ],
        month="2026-06",
    )
    assert context.previous_expense_by_category == {"market": 10000}
    insights = run(CategoryIncreaseRule, context)
    assert "geçen ayın aynı dönemine göre %100 arttı" in insights[0].message


# 2 ----------------------------------------------------------------------
def test_category_decrease() -> None:
    triggered = run(
        CategoryDecreaseRule,
        ctx([make_tx(100000, date(2026, 4, 3)), make_tx(60000, date(2026, 5, 3))]),
    )
    assert triggered[0].severity is Severity.POSITIVE
    assert "%40 azaldı" in triggered[0].message
    assert "400,00 ₺" in triggered[0].message
    calm = ctx([make_tx(100000, date(2026, 4, 3)), make_tx(90000, date(2026, 5, 3))])
    assert run(CategoryDecreaseRule, calm) == []


# 3-4 --------------------------------------------------------------------
def test_budget_near_limit_and_exceeded() -> None:
    budgets = {"2026-05": {"market": 100000}}
    near = ctx([make_tx(85000, date(2026, 5, 3))], budgets=budgets)
    assert len(run(BudgetNearLimitRule, near)) == 1
    assert "bütçenin %85 kadarı kullanıldı" in run(BudgetNearLimitRule, near)[0].message
    assert run(BudgetExceededRule, near) == []

    over = ctx([make_tx(120000, date(2026, 5, 3))], budgets=budgets)
    exceeded = run(BudgetExceededRule, over)
    assert exceeded[0].severity is Severity.CRITICAL
    assert "bütçe 200,00 ₺ aşıldı" in exceeded[0].message
    assert run(BudgetNearLimitRule, over) == []

    calm = ctx([make_tx(50000, date(2026, 5, 3))], budgets=budgets)
    assert run(BudgetNearLimitRule, calm) == []
    assert run(BudgetExceededRule, calm) == []


def test_budget_near_limit_mentions_remaining_days_in_current_month() -> None:
    context = ctx(
        [make_tx(85000, date(2026, 6, 3))], month="2026-06", budgets={"2026-06": {"market": 100000}}
    )
    assert "Ayın bitmesine 10 gün var." in run(BudgetNearLimitRule, context)[0].message


# 5 ----------------------------------------------------------------------
def test_month_end_deficit() -> None:
    deficit = ctx(
        [income(210000, date(2026, 6, 1)), make_tx(200000, date(2026, 6, 10))], month="2026-06"
    )
    insights = run(MonthEndDeficitRule, deficit)
    assert insights[0].severity is Severity.CRITICAL
    assert "açıkla kapatacaksın" in insights[0].message
    assert "Kalan 10 günde günlük harcamanı 10,00 ₺ altında" in insights[0].message
    # Gelir zaten aşıldıysa "0 ₺ harcarsan kapanır" gibi yanlış bir öneri verilmez.
    exhausted = ctx(
        [income(100000, date(2026, 6, 1)), make_tx(200000, date(2026, 6, 10))], month="2026-06"
    )
    (insight,) = run(MonthEndDeficitRule, exhausted)
    assert "açık kapanmaz" in insight.message
    assert "altında tutarsan" not in insight.message

    healthy = ctx(
        [income(1000000, date(2026, 6, 1)), make_tx(200000, date(2026, 6, 10))], month="2026-06"
    )
    assert run(MonthEndDeficitRule, healthy) == []
    past = ctx([make_tx(200000, date(2026, 5, 10))], month="2026-05")
    assert run(MonthEndDeficitRule, past) == []


# 6 ----------------------------------------------------------------------
def test_savings_rate_change_past_months() -> None:
    better = ctx(
        [
            income(100000, date(2026, 4, 1)),
            make_tx(90000, date(2026, 4, 2)),
            income(100000, date(2026, 5, 1)),
            make_tx(50000, date(2026, 5, 2)),
        ]
    )
    improved = run(SavingsRateChangeRule, better)
    assert improved[0].severity is Severity.POSITIVE
    assert "Bu ayki tasarruf oranın %50; geçen ay %10 idi." in improved[0].message

    worse = ctx(
        [
            income(100000, date(2026, 4, 1)),
            make_tx(50000, date(2026, 4, 2)),
            income(100000, date(2026, 5, 1)),
            make_tx(90000, date(2026, 5, 2)),
        ]
    )
    assert run(SavingsRateChangeRule, worse)[0].severity is Severity.WARNING

    same = ctx(
        [
            income(100000, date(2026, 4, 1)),
            make_tx(50000, date(2026, 4, 2)),
            income(100000, date(2026, 5, 1)),
            make_tx(52000, date(2026, 5, 2)),
        ]
    )
    assert run(SavingsRateChangeRule, same) == []
    assert run(SavingsRateChangeRule, ctx([make_tx(100, date(2026, 5, 2))])) == []


def test_savings_rate_uses_forecast_in_current_month() -> None:
    context = ctx(
        [
            income(100000, date(2026, 5, 1)),
            make_tx(90000, date(2026, 5, 2)),
            income(100000, date(2026, 6, 1)),
            make_tx(10000, date(2026, 6, 10)),
        ],
        month="2026-06",
    )
    insights = run(SavingsRateChangeRule, context)
    assert "Bu ayki tahmini tasarruf oranın %85" in insights[0].message


# 7 ----------------------------------------------------------------------
def _daily(weekend_amount: int, weekday_amount: int) -> list[Transaction]:
    return [
        make_tx(weekend_amount if day.weekday() >= 5 else weekday_amount, day, "eglence")
        for day in iter_days(date(2026, 5, 1), date(2026, 5, 31))
    ]


def test_weekend_spending() -> None:
    insights = run(WeekendSpendingRule, ctx(_daily(10000, 2000)))
    assert "5,0 kat" in insights[0].message
    assert run(WeekendSpendingRule, ctx(_daily(2000, 2000))) == []


# 8 ----------------------------------------------------------------------
def test_small_frequent_expenses_with_income() -> None:
    small = [make_tx(5000, date(2026, 5, 1) + timedelta(days=i), "yemek_kafe") for i in range(12)]
    big = make_tx(50000, date(2026, 5, 20), "yemek_kafe")
    salary = income(1000000, date(2026, 5, 1))
    insights = run(SmallFrequentExpensesRule, ctx([*small, big, salary]))
    assert "12 küçük harcama toplam 600,00 ₺ tuttu" in insights[0].message
    assert run(SmallFrequentExpensesRule, ctx([*small[:9], big, salary])) == []


def test_small_frequent_expenses_without_income_uses_median() -> None:
    items = [make_tx(1000, date(2026, 5, 1) + timedelta(days=i), "yemek_kafe") for i in range(10)]
    items += [make_tx(2000, date(2026, 5, 1) + timedelta(days=i), "yemek_kafe") for i in range(11)]
    assert len(run(SmallFrequentExpensesRule, ctx(items))) == 1
    uneven = [make_tx(1000, date(2026, 5, 1) + timedelta(days=i), "yemek_kafe") for i in range(11)]
    uneven += [make_tx(5000, date(2026, 5, 1) + timedelta(days=i), "yemek_kafe") for i in range(11)]
    assert run(SmallFrequentExpensesRule, ctx(uneven)) == []
