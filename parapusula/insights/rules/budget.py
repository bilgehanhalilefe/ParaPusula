"""Bütçe ve ay sonu kuralları.

3. Bütçe limitine yaklaşıldı   4. Bütçe aşıldı
5. Ay sonunda açık verme tahmini   9. Sabit gider yükü
"""

from decimal import Decimal

from parapusula.config import INSIGHT_FIXED_COST_RATIO
from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import register_rule
from parapusula.services.budget_service import BudgetLevel
from parapusula.utils.money import format_amount, format_percent, round_to_kurus


@register_rule
class BudgetNearLimitRule(InsightRule):
    """Kullanım oranı uyarı eşiği ile %100 arasındaysa uyarır."""

    rule_id = "budget_near_limit"
    description = "Bütçe limitine yaklaşıldı"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Uyarı düzeyindeki her bütçe için kalan tutarı ve günü bildirir."""
        insights: list[Insight] = []
        for status in context.budget_statuses:
            if status.level is not BudgetLevel.WARNING:
                continue
            name = context.category_name(status.category_id)
            days = context.remaining_days
            tail = f" Ayın bitmesine {days} gün var." if days else ""
            insights.append(
                Insight(
                    id=f"{self.rule_id}:{status.category_id}",
                    title=f"{name}: bütçe sınırına yaklaşıldı",
                    message=(
                        f"{name} kategorisinde bütçenin {format_percent(status.ratio)} kadarı "
                        f"kullanıldı; kalan tutar {format_amount(status.remaining)}.{tail}"
                    ),
                    severity=Severity.WARNING,
                    priority=75,
                    category_id=status.category_id,
                    value=status.ratio,
                )
            )
        return insights


@register_rule
class BudgetExceededRule(InsightRule):
    """Kullanım oranı %100'ü geçtiyse kritik uyarı verir."""

    rule_id = "budget_exceeded"
    description = "Bütçe aşıldı"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Aşılan her bütçe için aşım tutarını bildirir."""
        insights: list[Insight] = []
        for status in context.budget_statuses:
            if status.level is not BudgetLevel.OVER:
                continue
            name = context.category_name(status.category_id)
            insights.append(
                Insight(
                    id=f"{self.rule_id}:{status.category_id}",
                    title=f"{name}: bütçe aşıldı",
                    message=(
                        f"{name} kategorisinde bütçe {format_amount(-status.remaining)} aşıldı "
                        f"(limit: {format_amount(status.limit)}, harcanan: "
                        f"{format_amount(status.spent)})."
                    ),
                    severity=Severity.CRITICAL,
                    priority=95,
                    category_id=status.category_id,
                    value=status.ratio,
                )
            )
        return insights


@register_rule
class MonthEndDeficitRule(InsightRule):
    """İçinde bulunulan ay için tahmini net eksiyse açık uyarısı verir."""

    rule_id = "month_end_deficit"
    description = "Ay sonunda açık verme tahmini"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Tahmini net eksiyse açığı ve kalan günler için günlük harcama sınırını bildirir."""
        forecast = context.forecast
        if forecast is None or forecast.projected_net >= 0:
            return []
        daily_rate = format_amount(round_to_kurus(forecast.daily_rate))
        message = (
            f"Bu hızla ay sonunu {format_amount(-forecast.projected_net)} açıkla kapatacaksın. "
            f"Günlük değişken harcaman ortalama {daily_rate}."
        )
        if forecast.remaining_days > 0:
            budget_left = (
                forecast.projected_income - forecast.recurring_expense - forecast.variable_expense
            )
            if budget_left > 0:
                daily_target = round_to_kurus(Decimal(budget_left) / forecast.remaining_days)
                message += (
                    f" Kalan {forecast.remaining_days} günde günlük harcamanı "
                    f"{format_amount(daily_target)} altında tutarsan açık kapanır."
                )
            else:
                message += (
                    f" Bu ayın beklenen geliri şimdiden {format_amount(-budget_left)} aşıldı; "
                    "bundan sonra hiç harcamasan da açık kapanmaz, yalnızca büyümesini önlersin."
                    if budget_left < 0
                    else " Bu ayın gelirinin tamamı harcandı."
                )
        return [
            Insight(
                id=self.rule_id,
                title="Ay sonunda açık bekleniyor",
                message=message,
                severity=Severity.CRITICAL,
                priority=100,
                value=forecast.projected_net,
            )
        ]


@register_rule
class FixedCostLoadRule(InsightRule):
    """Düzenli giderlerin aylık toplamı ortalama gelirin ≥ %30'u ise uyarır."""

    rule_id = "fixed_cost_load"
    description = "Sabit gider yükü yüksek"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Sabit gider yükünü ortalama gelirle karşılaştırır."""
        ratio = context.fixed_cost.ratio
        if ratio is None or ratio < INSIGHT_FIXED_COST_RATIO:
            return []
        return [
            Insight(
                id=self.rule_id,
                title="Sabit gider yükü yüksek",
                message=(
                    f"Düzenli giderlerinin aylık toplamı "
                    f"{format_amount(context.fixed_cost.monthly_total)}; bu, ortalama gelirinin "
                    f"{format_percent(ratio)} kadarı. Abonelikleri gözden geçirmek iyi bir "
                    "başlangıç olabilir."
                ),
                severity=Severity.WARNING,
                priority=60,
                value=ratio,
            )
        ]
