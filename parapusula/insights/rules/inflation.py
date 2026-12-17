"""Enflasyon kuralı.

12. Reel harcama değişimi (enflasyona göre)
"""

from parapusula.config import INSIGHT_REAL_CHANGE_MIN
from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import register_rule
from parapusula.services.inflation import build_real_series, describe_real_change, real_change
from parapusula.utils.dates import previous_month


@register_rule
class RealSpendingChangeRule(InsightRule):
    """Son tam ayın giderini bir önceki ayla nominal ve reel olarak karşılaştırır.

    İçinde bulunulan ay henüz bitmediği için karşılaştırma son tam ay ile
    ondan önceki ay arasında yapılır. Baz ay, karşılaştırılan son aydır.
    Reel değişim %5'ten büyükse artış uyarı, azalış olumlu sayılır.
    """

    rule_id = "real_spending_change"
    description = "Reel harcama değişimi"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        """Son iki tam ayın giderini TÜFE ile düzelterek karşılaştırır."""
        last = previous_month(context.month) if context.is_current_month else context.month
        first = previous_month(last)
        nominal = {
            first: context.recent_expense_totals.get(first, 0),
            last: context.recent_expense_totals.get(last, 0),
        }
        if not all(nominal.values()):
            return []
        change = real_change(build_real_series(nominal, context.cpi, base_month=last))
        if change is None or change.real_change is None:
            return []
        severity = Severity.INFO
        if change.real_change >= INSIGHT_REAL_CHANGE_MIN:
            severity = Severity.WARNING
        elif change.real_change <= -INSIGHT_REAL_CHANGE_MIN:
            severity = Severity.POSITIVE
        note = " (Örnek TÜFE verisiyle hesaplandı.)" if context.cpi.is_sample else ""
        return [
            Insight(
                id=self.rule_id,
                title="Enflasyona göre harcama",
                message=describe_real_change(change) + note,
                severity=severity,
                priority=42,
                value=change.real_change,
            )
        ]
