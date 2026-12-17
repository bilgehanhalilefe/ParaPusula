"""Öneri kuralı testleri için ortak yardımcılar: küçük bir bağlam kurucu."""

from collections.abc import Iterable
from datetime import date

from parapusula.app_data import CpiData
from parapusula.defaults import default_app_data
from parapusula.insights.base import Insight, InsightRule
from parapusula.insights.context import InsightContext, build_context
from parapusula.models import Goal, RecurringRule, Transaction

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
