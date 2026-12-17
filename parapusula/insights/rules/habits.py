"""Harcama alışkanlıklarıyla ilgili kurallar.

6. Tasarruf oranında iyileşme ya da kötüleşme
7. Hafta sonu harcaması
8. Küçük ama sık harcamalar
"""

import statistics
from decimal import Decimal

from parapusula.config import (
    INSIGHT_SAVINGS_RATE_CHANGE,
    INSIGHT_SMALL_EXPENSE_INCOME_RATIO,
    INSIGHT_SMALL_EXPENSE_MIN_COUNT,
    INSIGHT_SMALL_EXPENSE_MIN_SHARE,
    INSIGHT_WEEKEND_RATIO,
)
from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import register_rule
from parapusula.services.analysis import weekend_ratio
from parapusula.utils.dates import WEEKEND_DAYS
from parapusula.utils.money import format_amount, format_percent, round_to_kurus, safe_ratio


def _format_times(ratio: Decimal) -> str:
    """Oranı "2,1" biçiminde yazar (kat ifadesi için)."""
    return f"{ratio.quantize(Decimal('0.1'))}".replace(".", ",")


@register_rule
class SavingsRateChangeRule(InsightRule):
    """Tasarruf oranı geçen aya göre en az 5 yüzde puan değiştiyse bildirir.

    İçinde bulunulan ay için gerçekleşen değil, ay sonu tahminine göre
    hesaplanan oran kullanılır.
    """

    rule_id = "savings_rate_change"
    description = "Tasarruf oranında değişim"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Bu ayın (gerekirse tahmini) tasarruf oranını geçen ayla karşılaştırır."""
        if context.forecast is not None:
            current = safe_ratio(context.forecast.projected_net, context.forecast.projected_income)
            label = "Bu ayki tahmini tasarruf oranın"
            previous = context.previous_full_summary.savings_rate
        else:
            current = context.summary.savings_rate
            label = "Bu ayki tasarruf oranın"
            previous = context.previous_summary.savings_rate
        if current is None or previous is None:
            return []
        difference = current - previous
        if abs(difference) < INSIGHT_SAVINGS_RATE_CHANGE:
            return []
        improved = difference > 0
        verdict = (
            "Bu tempoyu korursan ay sonu rahat geçer."
            if improved
            else "Son haftalardaki harcamalara bir bakmakta fayda var."
        )
        return [
            Insight(
                id=self.rule_id,
                title="Tasarruf oranı yükseldi" if improved else "Tasarruf oranı düştü",
                message=(
                    f"{label} {format_percent(current)}; geçen ay {format_percent(previous)} "
                    f"idi. {verdict}"
                ),
                severity=Severity.POSITIVE if improved else Severity.WARNING,
                priority=45 if improved else 65,
                value=difference,
            )
        ]


@register_rule
class WeekendSpendingRule(InsightRule):
    """Hafta sonu günlük ortalaması hafta içinin en az 1,5 katıysa bildirir."""

    rule_id = "weekend_spending"
    description = "Hafta sonu harcaması yüksek"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Hafta sonu ve hafta içi günlük ortalamalarını karşılaştırır."""
        ratio = weekend_ratio(context.weekday_stats)
        if ratio is None or ratio < INSIGHT_WEEKEND_RATIO:
            return []
        weekend = [s for s in context.weekday_stats if s.weekday in WEEKEND_DAYS]
        weekdays = [s for s in context.weekday_stats if s.weekday not in WEEKEND_DAYS]
        weekend_avg = round_to_kurus(
            Decimal(sum(s.total for s in weekend)) / sum(s.day_count for s in weekend)
        )
        weekday_avg = round_to_kurus(
            Decimal(sum(s.total for s in weekdays)) / sum(s.day_count for s in weekdays)
        )
        return [
            Insight(
                id=self.rule_id,
                title="Hafta sonları daha çok harcıyorsun",
                message=(
                    f"Hafta sonu günlük ortalama harcaman {format_amount(weekend_avg)}, "
                    f"hafta içi ise {format_amount(weekday_avg)}: yaklaşık "
                    f"{_format_times(ratio)} kat. Hafta sonu planların için önceden bir harcama "
                    "sınırı belirleyebilirsin."
                ),
                severity=Severity.INFO,
                priority=50,
                value=ratio,
            )
        ]


@register_rule
class SmallFrequentExpensesRule(InsightRule):
    """Küçük ama sık harcamalar bir kategoride birikiyorsa bildirir.

    "Küçük" eşiği aylık gelirin %1'idir; o ay gelir yoksa kategorinin o ayki
    medyanı kullanılır. Kategoride ayda en az 10 küçük harcama varsa ve
    bunlar kategori toplamının en az %30'unu oluşturuyorsa kural tetiklenir.
    """

    rule_id = "small_frequent_expenses"
    description = "Küçük ama sık harcamalar"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Her kategoride küçük harcamaların sayısını ve payını hesaplar."""
        frame = context.month_frame
        expenses = frame[(frame["kind"] == "expense") & (~frame["is_recurring"])]
        income = context.summary.income
        insights: list[Insight] = []
        for category_id, group in expenses.groupby("category_id"):
            amounts = [int(value) for value in group["amount"]]
            if income > 0:
                threshold = Decimal(income) * INSIGHT_SMALL_EXPENSE_INCOME_RATIO
            else:
                threshold = Decimal(statistics.median(amounts))
            small = [amount for amount in amounts if amount < threshold]
            category_total = sum(amounts)
            if len(small) < INSIGHT_SMALL_EXPENSE_MIN_COUNT:
                continue
            share = Decimal(sum(small)) / Decimal(category_total)
            if share < INSIGHT_SMALL_EXPENSE_MIN_SHARE:
                continue
            name = context.category_name(str(category_id))
            insights.append(
                Insight(
                    id=f"{self.rule_id}:{category_id}",
                    title=f"{name}: küçük harcamalar birikiyor",
                    message=(
                        f"{name} kategorisinde bu ay {format_amount(round_to_kurus(threshold))} "
                        f"altında kalan {len(small)} küçük harcama toplam "
                        f"{format_amount(sum(small))} tuttu; bu, kategori toplamının "
                        f"{format_percent(share)} kadarı. Küçük harcamalar fark edilmeden birikir."
                    ),
                    severity=Severity.INFO,
                    priority=48,
                    category_id=str(category_id),
                    value=sum(small),
                )
            )
        return insights
