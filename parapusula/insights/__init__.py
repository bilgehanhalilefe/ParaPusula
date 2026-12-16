"""Öneri motoru (Strategy + Registry desenleri).

* Her içgörü kuralı ``InsightRule`` soyut sınıfından türeyen ayrı bir sınıftır
  (Strategy): hepsi aynı ``evaluate(context)`` arayüzünü sunar.
* ``@register_rule`` dekoratörü kuralı kayıt defterine ekler (Registry).
  Yeni bir kural eklemek, ``rules/`` altına yeni bir sınıf yazmaktan ibarettir.
* ``InsightEngine`` bütün kuralları çalıştırır, sonuçları önceliğe göre
  sıralar ve tekrarları eler.
"""

from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext, build_context
from parapusula.insights.engine import InsightEngine
from parapusula.insights.registry import register_rule, registered_rules

__all__ = [
    "Insight",
    "InsightContext",
    "InsightEngine",
    "InsightRule",
    "Severity",
    "build_context",
    "register_rule",
    "registered_rules",
]
