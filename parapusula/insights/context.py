"""İçgörü bağlamı: kuralların ihtiyaç duyduğu bütün özetlerin önceden hesaplanmış hâli.

Kurallar aynı hesabı tekrar tekrar yapmasın diye ay özetleri, bütçe
durumları, tahmin, olağandışı harcamalar vb. burada bir kez hesaplanır.

İçinde bulunulan ay henüz bitmediği için bu ay, geçen ayın *aynı dönemiyle*
(ayın ilk N günü) karşılaştırılır. Aksi hâlde ayın ortasında her kategori
"azalmış" görünürdü.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pandas as pd

from parapusula.app_data import AppData, CpiData
from parapusula.models import Category
from parapusula.services.analysis import (
    MonthlySummary,
    WeekdayStat,
    average_monthly_income,
    category_totals,
    monthly_summary,
    weekday_averages,
)
from parapusula.services.anomaly import (
    MonthlyAnomaly,
    TransactionAnomaly,
    detect_monthly_anomalies,
    detect_transaction_anomalies,
)
from parapusula.services.budget_service import BudgetStatus, compute_statuses, resolve_budget
from parapusula.services.forecast import MonthEndForecast, month_end_forecast
from parapusula.services.frames import in_month, transactions_to_frame
from parapusula.services.goal_service import GoalProgress, compute_progress
from parapusula.services.recurring_service import FixedCostLoad, compute_fixed_cost_load
from parapusula.utils.dates import (
    last_n_months,
    month_end,
    month_key,
    month_start,
    previous_month,
)


@dataclass(frozen=True)
class InsightContext:
    """Kuralların okuduğu, önceden hesaplanmış veriler (tutarlar kuruş)."""

    month: str
    today: date
    is_current_month: bool
    frame: pd.DataFrame
    month_frame: pd.DataFrame
    categories: dict[str, Category]
    summary: MonthlySummary
    previous_summary: MonthlySummary
    previous_full_summary: MonthlySummary
    recent_expense_totals: dict[str, int]
    expense_by_category: dict[str, int]
    previous_expense_by_category: dict[str, int]
    budget_statuses: list[BudgetStatus]
    forecast: MonthEndForecast | None
    weekday_stats: list[WeekdayStat]
    transaction_anomalies: list[TransactionAnomaly]
    monthly_anomalies: list[MonthlyAnomaly]
    fixed_cost: FixedCostLoad
    average_income: int
    goals: list[GoalProgress]
    cpi: CpiData

    def category_name(self, category_id: str | None) -> str:
        """Kategori adını verir; bilinmiyorsa kimliği döndürür."""
        if category_id is None:
            return "—"
        category = self.categories.get(category_id)
        return category.name if category else category_id

    @property
    def comparison_label(self) -> str:
        """Karşılaştırmanın neye göre yapıldığını anlatan ifade."""
        return "geçen ayın aynı dönemine göre" if self.is_current_month else "geçen aya göre"

    @property
    def remaining_days(self) -> int:
        """İçinde bulunulan ayın bitmesine kalan gün (geçmiş aylar için 0)."""
        if not self.is_current_month:
            return 0
        return (month_end(self.month) - self.today).days


def build_context(data: AppData, cpi: CpiData, month: str, today: date) -> InsightContext:
    """Uygulama verisinden seçilen ay için içgörü bağlamı üretir.

    Args:
        data: Bütün uygulama verisi.
        cpi: TÜFE verisi.
        month: Değerlendirilecek ay ("YYYY-MM").
        today: Bugün.
    """
    frame = transactions_to_frame(data.transactions)
    is_current = month == month_key(today)
    comparison_day = today.day if is_current else None
    previous = previous_month(month)
    period_end = min(month_end(month), today)

    previous_frame = in_month(frame, previous)
    if comparison_day is not None:
        previous_frame = previous_frame[previous_frame["date"].dt.day <= comparison_day]
    previous_summary = monthly_summary(previous_frame, previous)

    spent = category_totals(frame, month)
    limits = resolve_budget(data.budgets, month).limits
    warning_ratio: Decimal = data.settings.budget_warning_ratio

    return InsightContext(
        month=month,
        today=today,
        is_current_month=is_current,
        frame=frame,
        month_frame=in_month(frame, month),
        categories=data.category_map(),
        summary=monthly_summary(frame, month),
        previous_summary=previous_summary,
        previous_full_summary=monthly_summary(frame, previous),
        recent_expense_totals={
            key: monthly_summary(frame, key).expense for key in last_n_months(month, 3)
        },
        expense_by_category=spent,
        previous_expense_by_category=category_totals(frame, previous, until_day=comparison_day),
        budget_statuses=compute_statuses(limits, spent, warning_ratio),
        forecast=month_end_forecast(frame, data.recurring_rules, today) if is_current else None,
        weekday_stats=weekday_averages(frame, month_start(month), period_end),
        transaction_anomalies=detect_transaction_anomalies(
            frame, month_start(month), month_end(month)
        ),
        monthly_anomalies=detect_monthly_anomalies(frame, [month]),
        fixed_cost=compute_fixed_cost_load(data.recurring_rules, frame, today),
        average_income=average_monthly_income(frame, month),
        goals=[compute_progress(goal, today) for goal in data.goals],
        cpi=cpi,
    )
