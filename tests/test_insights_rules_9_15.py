"""Öneri motoru kuralları 9-15: her kural için tetiklenen ve tetiklenmeyen birer durum."""

from datetime import date, timedelta
from decimal import Decimal

from parapusula.app_data import CpiData
from parapusula.enums import Frequency, TransactionKind
from parapusula.insights.base import Severity
from parapusula.insights.rules.budget import (
    FixedCostLoadRule,
)
from parapusula.insights.rules.data_quality import NoIncomeRule
from parapusula.insights.rules.goals import GoalStatusRule
from parapusula.insights.rules.inflation import RealSpendingChangeRule
from parapusula.insights.rules.spending import (
    LargestExpenseRule,
    OtherCategoryShareRule,
    UnusualSpendingRule,
)
from parapusula.models import Goal, GoalContribution, RecurringRule
from tests.conftest import income, make_tx
from tests.insight_support import ctx, run


# 9 ----------------------------------------------------------------------
def _monthly_rule(amount: int) -> RecurringRule:
    return RecurringRule(
        "Yurt", TransactionKind.EXPENSE, amount, "kira_yurt", Frequency.MONTHLY, 1, date(2026, 1, 1)
    )


def test_fixed_cost_load() -> None:
    incomes = [income(500000, date(2026, m, 1)) for m in (3, 4, 5)]
    insights = run(FixedCostLoadRule, ctx(incomes, rules=[_monthly_rule(300000)]))
    assert "ortalama gelirinin %60 kadarı" in insights[0].message
    assert run(FixedCostLoadRule, ctx(incomes, rules=[_monthly_rule(10000)])) == []
    assert run(FixedCostLoadRule, ctx(rules=[_monthly_rule(10000)])) == []


# 10 ---------------------------------------------------------------------
def test_largest_expense() -> None:
    context = ctx(
        [
            make_tx(5000, date(2026, 5, 3)),
            make_tx(80000, date(2026, 5, 9), "teknoloji", description="Kulaklık"),
            make_tx(3000, date(2026, 5, 12)),
        ]
    )
    insights = run(LargestExpenseRule, context)
    assert "09.05.2026 tarihli “Kulaklık” (Teknoloji): 800,00 ₺" in insights[0].message
    assert run(LargestExpenseRule, ctx([income(100, date(2026, 5, 1))])) == []


# 11 ---------------------------------------------------------------------
SMOOTH = [12000, 9500, 15000, 11000, 13500, 10000, 14000, 12500, 9000, 16000, 11500, 13000]


def test_unusual_spending() -> None:
    history = [
        make_tx(amount, date(2026, 1, 5) + timedelta(days=7 * i), "yemek_kafe")
        for i, amount in enumerate(SMOOTH)
    ]
    big = make_tx(250000, date(2026, 5, 20), "yemek_kafe", description="Doğum günü")
    monthly = [make_tx(100000, date(2026, m, 15), "market") for m in (1, 2, 3, 4)]
    monthly.append(make_tx(300000, date(2026, 5, 15), "market"))
    insights = run(UnusualSpendingRule, ctx([*history, big, *monthly]))
    ids = {insight.id for insight in insights}
    assert f"unusual_spending:tx:{big.id}" in ids
    assert "unusual_spending:month:market" in ids
    assert run(UnusualSpendingRule, ctx(history)) == []


# 12 ---------------------------------------------------------------------
def test_real_spending_change() -> None:
    cpi = CpiData(values={"2026-04": Decimal(100), "2026-05": Decimal(110)})
    spending = [make_tx(100000, date(2026, 4, 3)), make_tx(100000, date(2026, 5, 3))]
    insights = run(RealSpendingChangeRule, ctx(spending, cpi=cpi))
    assert insights[0].severity is Severity.POSITIVE
    assert "nominalde değişmedi, reelde %9,1 azaldı" in insights[0].message

    sample = CpiData(is_sample=True, values=cpi.values)
    assert "Örnek TÜFE" in run(RealSpendingChangeRule, ctx(spending, cpi=sample))[0].message
    assert run(RealSpendingChangeRule, ctx(spending)) == []
    assert run(RealSpendingChangeRule, ctx(spending[1:], cpi=cpi)) == []


def test_real_spending_change_in_current_month_uses_last_full_month() -> None:
    cpi = CpiData(values={"2026-04": Decimal(100), "2026-05": Decimal(100)})
    spending = [make_tx(100000, date(2026, 4, 3)), make_tx(150000, date(2026, 5, 3))]
    insights = run(RealSpendingChangeRule, ctx(spending, cpi=cpi, month="2026-06"))
    assert insights[0].severity is Severity.WARNING
    assert "Nisan 2026 – Mayıs 2026" in insights[0].message


# 13 ---------------------------------------------------------------------
def test_goal_status() -> None:
    behind = Goal("Laptop", 3000000, date(2026, 9, 30), [GoalContribution(date(2026, 6, 1), 30000)])
    on_track = Goal(
        "Kulaklık",
        400000,
        date(2026, 12, 31),
        [GoalContribution(date(2026, m, 1), 100000) for m in (4, 5, 6)],
    )
    done = Goal("Kitap", 50000, date(2026, 12, 31), [GoalContribution(date(2026, 5, 1), 50000)])
    insights = {i.title: i for i in run(GoalStatusRule, ctx(goals=[behind, on_track, done]))}
    assert insights["Hedef: Laptop"].severity is Severity.WARNING
    assert "“Laptop” hedefinde gerideysin" in insights["Hedef: Laptop"].message
    assert insights["Hedef: Kulaklık"].severity is Severity.POSITIVE
    assert "tamamladın" in insights["Hedef: Kitap"].message
    assert run(GoalStatusRule, ctx()) == []


# 14 ---------------------------------------------------------------------
def test_no_income() -> None:
    insights = run(NoIncomeRule, ctx([make_tx(100, date(2026, 5, 3))]))
    assert insights[0].message.startswith("Mayıs 2026 için hiç gelir girilmemiş.")
    assert run(NoIncomeRule, ctx([income(100, date(2026, 5, 3))])) == []
    assert run(NoIncomeRule, ctx()) == []
    assert run(NoIncomeRule, ctx(month="2026-06"))[0].message.startswith("Bu ay için")


# 15 ---------------------------------------------------------------------
def test_other_category_share() -> None:
    high = ctx([make_tx(20000, date(2026, 5, 3), "diger"), make_tx(80000, date(2026, 5, 3))])
    insights = run(OtherCategoryShareRule, high)
    assert "giderlerin %20 kadarı “Diğer” kategorisinde" in insights[0].message
    low = ctx([make_tx(10000, date(2026, 5, 3), "diger"), make_tx(90000, date(2026, 5, 3))])
    assert run(OtherCategoryShareRule, low) == []
    assert run(OtherCategoryShareRule, ctx()) == []


def test_context_helpers() -> None:
    context = ctx()
    assert context.category_name("market") == "Market"
    assert context.category_name("yok") == "yok"
    assert context.category_name(None) == "—"
    assert context.remaining_days == 0
    assert context.comparison_label == "geçen aya göre"
