"""Hedef kuralları.

13. Hedef durumu (yolunda / geride / tamamlandı)
"""

from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import register_rule
from parapusula.services.goal_service import GoalStatus
from parapusula.utils.dates import format_date
from parapusula.utils.money import format_amount


@register_rule
class GoalStatusRule(InsightRule):
    """Her hedef için durumunu bildirir."""

    rule_id = "goal_status"
    description = "Hedef durumu"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Her hedef için tamamlandı, yolunda veya geride notu üretir."""
        insights: list[Insight] = []
        for progress in context.goals:
            goal = progress.goal
            if progress.status is GoalStatus.COMPLETED:
                message = (
                    f"“{goal.name}” hedefini tamamladın: {format_amount(progress.saved)} kenarda."
                )
                severity, priority = Severity.POSITIVE, 25
            elif progress.status is GoalStatus.ON_TRACK:
                message = (
                    f"“{goal.name}” hedefi yolunda: son 3 ayda ayda ortalama "
                    f"{format_amount(progress.recent_monthly_rate)} ayırdın, gereken "
                    f"{format_amount(progress.required_monthly)}."
                )
                severity, priority = Severity.POSITIVE, 32
            elif progress.is_overdue:
                message = (
                    f"“{goal.name}” hedefinin tarihi {format_date(goal.target_date)} geçti; "
                    f"{format_amount(progress.remaining)} eksik. Hedefler sayfasından yeni bir "
                    "tarih belirleyebilirsin."
                )
                severity, priority = Severity.WARNING, 68
            else:
                message = (
                    f"“{goal.name}” hedefinde gerideysin: {format_date(goal.target_date)} "
                    f"tarihine yetişmek için ayda {format_amount(progress.required_monthly)} "
                    f"ayırman gerekiyor; son 3 ayın ortalaması "
                    f"{format_amount(progress.recent_monthly_rate)}."
                )
                severity, priority = Severity.WARNING, 68
            insights.append(
                Insight(
                    id=f"{self.rule_id}:{goal.id}",
                    title=f"Hedef: {goal.name}",
                    message=message,
                    severity=severity,
                    priority=priority,
                    value=progress.ratio,
                )
            )
        return insights
