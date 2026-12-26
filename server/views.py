"""Servis sonuçlarını telefonun okuyacağı sözlüklere çevirme.

Tutarlar her yerde kuruş cinsinden tam sayıdır; biçimlendirmeyi telefon yapar.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from parapusula.config import SUGGESTION_MONTHS
from parapusula.enums import TransactionKind
from parapusula.insights.base import Insight
from parapusula.models import Category, Transaction
from parapusula.plans import RecurringRule
from parapusula.receipts import ReceiptReading
from parapusula.services.analysis import (
    category_totals,
    compute_change,
    monthly_summaries,
    monthly_summary,
    months_with_data,
    weekday_averages,
)
from parapusula.services.budget_service import BudgetStatus
from parapusula.services.container import ServiceContainer
from parapusula.services.forecast import next_month_forecast
from parapusula.services.goal_service import GoalProgress
from parapusula.services.importer import PreviewRow
from parapusula.services.pace import spending_pace
from parapusula.services.planning import suggest_limits
from parapusula.services.schedule import monthly_equivalent, occurrences
from parapusula.utils.dates import (
    days_in_month,
    last_n_months,
    month_end,
    month_key,
    month_start,
    parse_month_key,
    previous_month,
)

RECENT_COUNT = 5
UPCOMING_DAYS = 14
SERIES_MONTHS = 6
TOP_COUNT = 5


def _number(value: Decimal | None, digits: int = 4) -> float | None:
    return None if value is None else round(float(value), digits)


def transaction_view(tx: Transaction) -> dict[str, Any]:
    """İşlem satırı."""
    return {
        "id": tx.id,
        "kind": tx.kind.value,
        "amount": tx.amount,
        "date": tx.date.isoformat(),
        "category_id": tx.category_id,
        "description": tx.description,
        "payment_method": tx.payment_method.value,
        "source": tx.source.value,
    }


def category_view(category: Category, usage: int) -> dict[str, Any]:
    """Kategori."""
    return {
        "id": category.id,
        "name": category.name,
        "kind": category.kind.value,
        "color": category.color,
        "icon": category.icon,
        "archived": category.archived,
        "is_default": category.is_default,
        "usage": usage,
    }


def categories_view(services: ServiceContainer) -> list[dict[str, Any]]:
    """Arşivdekiler dahil bütün kategoriler, kaç işlemde kullanıldıklarıyla."""
    usage: dict[str, int] = {}
    for tx in services.transactions.all_transactions():
        usage[tx.category_id] = usage.get(tx.category_id, 0) + 1
    return [
        category_view(category, usage.get(category.id, 0))
        for category in services.categories.list_categories(None, include_archived=True)
    ]


def insight_view(insight: Insight) -> dict[str, Any]:
    """Öneri ya da uyarı."""
    return {
        "id": insight.id,
        "title": insight.title,
        "message": insight.message,
        "severity": insight.severity.value,
        "category_id": insight.category_id,
    }


def _budget(status: BudgetStatus) -> dict[str, Any]:
    return {
        "category_id": status.category_id,
        "limit": status.limit,
        "spent": status.spent,
        "ratio": _number(status.ratio),
        "level": status.level.value,
    }


def _upcoming(services: ServiceContainer) -> list[dict[str, Any]]:
    return [
        {
            "date": payment.day.isoformat(),
            "name": payment.rule.name,
            "amount": payment.rule.amount,
            "kind": payment.rule.kind.value,
            "category_id": payment.rule.category_id,
            "rule_id": payment.rule.id,
        }
        for payment in services.recurring.upcoming(UPCOMING_DAYS)
    ]


def overview(services: ServiceContainer) -> dict[str, Any]:
    """Özet ekranı."""
    today = services.today()
    month = month_key(today)
    frame = services.frame()
    forecast = services.month_end_forecast()
    allowance = services.daily_allowance()
    pace = spending_pace(forecast)
    summary = monthly_summary(frame, month)
    insights = services.insights(month) if services.has_transactions() else []
    return {
        "today": today.isoformat(),
        "month": month,
        "has_transactions": services.has_transactions(),
        "allowance": {
            "per_day": allowance.per_day,
            "left_today": allowance.left_today,
            "spent_today": allowance.spent_today,
            "days_left": allowance.days_left,
            "available": allowance.available,
            "is_exhausted": allowance.is_exhausted,
            "with_goals": allowance.per_day_with_goals,
            "goal_reserve": allowance.goal_reserve,
        },
        "forecast": {
            "net": forecast.projected_net,
            "income": forecast.projected_income,
            "expense": forecast.projected_expense,
            "elapsed_days": forecast.elapsed_days,
            "remaining_days": forecast.remaining_days,
        },
        "pace": {
            "deviation": _number(pace.deviation),
            "verdict": pace.verdict,
            "expected": pace.expected,
            "spent": pace.spent,
        },
        "summary": {"income": summary.income, "expense": summary.expense, "net": summary.net},
        "budgets": [_budget(status) for status in services.budgets.statuses(month)],
        "upcoming": _upcoming(services),
        "insights": [insight_view(insight) for insight in insights[:3]],
        "insight_count": len(insights),
        "recent": [transaction_view(tx) for tx in services.transactions.recent(RECENT_COUNT)],
    }


def month_transactions(services: ServiceContainer, month: str) -> dict[str, Any]:
    """Bir ayın işlemleri (yeniden eskiye) ve toplamları."""
    parse_month_key(month)
    items = [tx for tx in services.transactions.list_transactions() if month_key(tx.date) == month]
    totals = services.transactions.totals(items)
    current = month_key(services.today())
    months = sorted({*months_with_data(services.frame()), current, month}, reverse=True)
    return {
        "month": month,
        "months": months,
        "items": [transaction_view(tx) for tx in items],
        "totals": {"income": totals.income, "expense": totals.expense, "net": totals.net},
    }


def _next_date(rule: RecurringRule, today: date) -> str | None:
    if not rule.active:
        return None
    start = max(today + timedelta(days=1), rule.start_date)
    days = occurrences(rule, start, start + timedelta(days=370))
    return days[0].isoformat() if days else None


def rule_view(rule: RecurringRule, today: date) -> dict[str, Any]:
    """Düzenli ödeme ya da gelir kuralı."""
    return {
        "id": rule.id,
        "name": rule.name,
        "kind": rule.kind.value,
        "amount": rule.amount,
        "category_id": rule.category_id,
        "frequency": rule.frequency.value,
        "day": rule.day,
        "start_date": rule.start_date.isoformat(),
        "end_date": rule.end_date.isoformat() if rule.end_date else None,
        "payment_method": rule.payment_method.value,
        "active": rule.active,
        "next_date": _next_date(rule, today),
        "monthly": round(monthly_equivalent(rule)),
    }


def goal_view(progress: GoalProgress) -> dict[str, Any]:
    """Tasarruf hedefi ve ilerlemesi."""
    done = progress.estimated_completion
    return {
        "id": progress.goal.id,
        "name": progress.goal.name,
        "target_amount": progress.goal.target_amount,
        "target_date": progress.goal.target_date.isoformat(),
        "saved": progress.saved,
        "remaining": progress.remaining,
        "ratio": _number(progress.ratio),
        "months_left": progress.months_left,
        "required_monthly": progress.required_monthly,
        "recent_monthly": progress.recent_monthly_rate,
        "estimated_completion": done.isoformat() if done else None,
        "status": progress.status.value,
        "status_label": progress.status.label,
        "is_overdue": progress.is_overdue,
        "contributions": [
            {"position": position, "date": item.date.isoformat(), "amount": item.amount}
            for position, item in enumerate(progress.goal.contributions)
        ],
    }


def plan(services: ServiceContainer) -> dict[str, Any]:
    """Plan ekranı: limitler, düzenli ödemeler ve hedefler."""
    today = services.today()
    month = month_key(today)
    budget = services.budgets.effective_budget(month)
    load = services.recurring.fixed_cost_load()
    frame = services.frame()
    return {
        "month": month,
        # Yeterli geçmiş yokken öneri düğmesi gösterilmez.
        "can_suggest": bool(suggest_limits(frame, month, Decimal(0))),
        "limits": budget.limits,
        "inherited_from": budget.source_month if budget.is_inherited else None,
        "budgets": [_budget(status) for status in services.budgets.statuses(month)],
        "spent": category_totals(frame, month),
        "warning_ratio": _number(services.budgets.warning_ratio),
        "recurring": [rule_view(rule, today) for rule in services.recurring.list_rules()],
        "fixed_cost": {
            "monthly_total": load.monthly_total,
            "average_income": load.average_income,
            "ratio": _number(load.ratio),
        },
        "goals": [goal_view(progress) for progress in services.goals.all_progress()],
    }


def limit_suggestion(services: ServiceContainer, cut: Decimal) -> dict[str, Any]:
    """Geçmiş aylardan önerilen limitler."""
    month = month_key(services.today())
    limits = suggest_limits(services.frame(), month, cut)
    return {"month": month, "limits": limits, "months_used": SUGGESTION_MONTHS}


def analysis(services: ServiceContainer, month: str) -> dict[str, Any]:
    """Analiz ekranı."""
    parse_month_key(month)
    today = services.today()
    current = month_key(today)
    frame = services.frame()
    # Süren ay, geçen ayın aynı gününe kadarki kısmıyla karşılaştırılır.
    until_day = today.day if month == current else None
    before = previous_month(month)
    summary = monthly_summary(frame, month)
    previous = monthly_summary(frame, before, until_day)
    totals = category_totals(frame, month)
    previous_totals = category_totals(frame, before, until_day=until_day)
    categories = []
    for category_id, amount in sorted(totals.items(), key=lambda item: -item[1]):
        change = compute_change(amount, previous_totals.get(category_id, 0))
        categories.append(
            {
                "category_id": category_id,
                "amount": amount,
                "share": _number(Decimal(amount) / summary.expense) if summary.expense else 0.0,
                "previous": change.previous,
                "change": _number(change.ratio),
                "is_new": change.is_new,
            }
        )
    end = min(month_end(month), today)
    context = services.insight_context(month)
    top = sorted(
        (
            tx
            for tx in services.transactions.all_transactions()
            if tx.kind is TransactionKind.EXPENSE and month_key(tx.date) == month
        ),
        key=lambda tx: (-tx.amount, tx.date),
    )
    upcoming_month = next_month_forecast(frame, services.recurring.list_rules(), current)
    year, number = parse_month_key(month)
    return {
        "month": month,
        "months": sorted({*months_with_data(frame), current, month}, reverse=True),
        "is_current": month == current,
        "until_day": until_day or days_in_month(year, number),
        "summary": {"income": summary.income, "expense": summary.expense, "net": summary.net},
        "savings_rate": _number(summary.savings_rate),
        "previous": {
            "month": before,
            "income": previous.income,
            "expense": previous.expense,
            "net": previous.net,
        },
        "categories": categories,
        "series": [
            {"month": item.month, "income": item.income, "expense": item.expense}
            for item in monthly_summaries(frame, last_n_months(month, SERIES_MONTHS))
        ],
        "weekdays": [
            {"weekday": stat.weekday, "average": round(stat.average or 0)}
            for stat in weekday_averages(frame, month_start(last_n_months(month, 3)[0]), end)
        ],
        "top": [transaction_view(tx) for tx in top[:TOP_COUNT]],
        "unusual": [
            {"transaction_id": item.transaction_id, "median": round(item.check.median)}
            for item in context.transaction_anomalies
        ],
        "next_month": {
            "month": upcoming_month.month,
            "total": upcoming_month.total,
            "has_enough_data": upcoming_month.has_enough_data,
        },
    }


def receipt_view(reading: ReceiptReading, similar: Transaction | None) -> dict[str, Any]:
    """Okunan fiş; onay ekranını doldurur."""
    return {
        "total": reading.total,
        "is_total_certain": reading.is_total_certain,
        "other_totals": reading.other_totals,
        "total_boxes": reading.total_boxes,
        "date": reading.day.isoformat() if reading.day else None,
        "time": reading.time,
        "merchant": reading.merchant,
        "category_id": reading.category_id,
        "is_category_matched": reading.is_category_matched,
        "payment_method": reading.payment_method.value if reading.payment_method else None,
        "items": [{"name": item.name, "amount": item.amount} for item in reading.items],
        "from_code": reading.from_code,
        "similar": transaction_view(similar) if similar else None,
    }


def preview_view(row: PreviewRow) -> dict[str, Any]:
    """Ekstre önizlemesinin bir satırı."""
    return {
        "row_number": row.row_number,
        "date": row.date.isoformat() if row.date else None,
        "description": row.description,
        "amount": row.amount,
        "kind": row.kind.value if row.kind else None,
        "category_id": row.category_id,
        "import_hash": row.import_hash,
        "is_duplicate": row.is_duplicate,
        "error": row.error,
        "matched_id": row.matched_id,
        "matched_name": row.matched_name,
        "selected": row.selected,
    }
