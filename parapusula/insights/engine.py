"""Öneri motoru: kuralları çalıştırır, sıralar ve tekrarları eler."""

import logging

from parapusula.insights.base import Insight, InsightRule
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import registered_rules

logger = logging.getLogger(__name__)


class InsightEngine:
    """Bütün kayıtlı kuralları çalıştıran motor.

    Args:
        rules: Çalıştırılacak kurallar; verilmezse kayıt defterindeki bütün kurallar.
    """

    def __init__(self, rules: list[InsightRule] | None = None) -> None:
        self._rules = rules if rules is not None else registered_rules()

    @property
    def rules(self) -> list[InsightRule]:
        """Motorun çalıştırdığı kurallar."""
        return list(self._rules)

    def run(self, context: InsightContext) -> list[Insight]:
        """Kuralları çalıştırır; içgörüleri önceliğe göre sıralı ve tekrarsız döndürür.

        Bir kural beklenmedik bir hata verirse günlüğe yazılır ve diğer
        kurallar çalışmaya devam eder; tek bir kuraldaki hata bütün
        önerileri yok etmez.
        """
        collected: list[Insight] = []
        for rule in self._rules:
            try:
                collected.extend(rule.evaluate(context))
            except Exception:
                logger.exception("İçgörü kuralı çalıştırılamadı: %s", rule.rule_id)
        return self._deduplicate_and_sort(collected)

    @staticmethod
    def _deduplicate_and_sort(insights: list[Insight]) -> list[Insight]:
        best: dict[str, Insight] = {}
        for insight in insights:
            current = best.get(insight.id)
            if current is None or insight.priority > current.priority:
                best[insight.id] = insight
        return sorted(
            best.values(),
            key=lambda item: (item.priority, item.severity.rank, item.title),
            reverse=True,
        )
