"""Veri eksikliği kuralları.

14. Bu ay hiç gelir girilmemiş
"""

from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import register_rule
from parapusula.utils.dates import format_month


@register_rule
class NoIncomeRule(InsightRule):
    """Ayda hiç gelir yoksa veri eksikliği uyarısı verir.

    Geçmiş aylarda yalnızca o ay gider varsa tetiklenir (hiç verisi olmayan
    aylar için uyarı gereksizdir).
    """

    rule_id = "no_income"
    description = "Bu ay hiç gelir girilmemiş"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Seçilen ayda gelir kaydı olup olmadığına bakar."""
        if context.summary.income > 0:
            return []
        if not context.is_current_month and context.summary.expense == 0:
            return []
        when = "Bu ay" if context.is_current_month else format_month(context.month)
        return [
            Insight(
                id=self.rule_id,
                title="Gelir girilmemiş",
                message=(
                    f"{when} için hiç gelir girilmemiş. Gelirlerini girmezsen tasarruf oranı "
                    "ve ay sonu tahmini doğru hesaplanamaz."
                ),
                severity=Severity.WARNING,
                priority=85,
            )
        ]
