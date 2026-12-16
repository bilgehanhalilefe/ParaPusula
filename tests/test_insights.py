"""Öneri motoru kuralları: her kural için tetiklenen ve tetiklenmeyen birer durum."""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from parapusula.app_data import CpiData
from parapusula.defaults import default_app_data
from parapusula.enums import Frequency, TransactionKind
from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext, build_context
from parapusula.insights.rules.budget import (
    BudgetExceededRule,
    BudgetNearLimitRule,
    FixedCostLoadRule,
    MonthEndDeficitRule,
)
from parapusula.insights.rules.data_quality import NoIncomeRule
from parapusula.insights.rules.goals import GoalStatusRule
from parapusula.insights.rules.habits import (
    SavingsRateChangeRule,
    SmallFrequentExpensesRule,
    WeekendSpendingRule,
)
from parapusula.insights.rules.inflation import RealSpendingChangeRule
from parapusula.insights.rules.spending import (
    CategoryDecreaseRule,
    CategoryIncreaseRule,
    LargestExpenseRule,
    OtherCategoryShareRule,
    UnusualSpendingRule,
)
from parapusula.models import Goal, GoalContribution, RecurringRule, Transaction
from parapusula.utils.dates import iter_days
from tests.conftest import income, make_tx

TODAY = date(2026, 6, 20)


def ctx(
    transactions: Iterable[Transaction] = (),
    *,
    month: str = "2026-05",
    budgets: dict[str, dict[str, int]] | None = None,
    rules: Iterable[RecurringRule] = (),
    goals: Iterable[Goal] = (),
    cpi: CpiData | None = None,
) -> InsightContext:
    data = default_app_data()
    data.transactions = list(transactions)
    data.budgets = budgets or {}
    data.recurring_rules = list(rules)
    data.goals = list(goals)
    return build_context(data, cpi or CpiData(), month, TODAY)


def run(rule: type[InsightRule], context: InsightContext) -> list[Insight]:
    return rule().evaluate(context)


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
        [income(100000, date(2026, 6, 1)), make_tx(200000, date(2026, 6, 10))], month="2026-06"
    )
    insights = run(MonthEndDeficitRule, deficit)
    assert insights[0].severity is Severity.CRITICAL
    assert "açıkla kapatacaksın" in insights[0].message
    assert "Kalan 10 günde" in insights[0].message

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
