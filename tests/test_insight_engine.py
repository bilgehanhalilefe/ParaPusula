"""InsightEngine ve kayıt defteri testleri."""

from datetime import date

import pytest

from parapusula.app_data import CpiData
from parapusula.defaults import default_app_data
from parapusula.insights import InsightEngine, build_context, register_rule, registered_rules
from parapusula.insights.base import Insight, InsightRule, Severity
from parapusula.insights.context import InsightContext
from parapusula.insights.registry import _REGISTRY


class _FixedRule(InsightRule):
    rule_id = "test_fixed"
    description = "Test"

    def __init__(self, insights: list[Insight]) -> None:
        self._insights = insights

    def evaluate(self, context: InsightContext) -> list[Insight]:
        return self._insights


class _BrokenRule(InsightRule):
    rule_id = "test_broken"
    description = "Hata veren kural"

    def evaluate(self, context: InsightContext) -> list[Insight]:
        raise RuntimeError("beklenmedik")


def _insight(insight_id: str, priority: int, severity: Severity = Severity.INFO) -> Insight:
    return Insight(insight_id, f"Başlık {insight_id}", "Mesaj", severity, priority)


@pytest.fixture
def context() -> InsightContext:
    return build_context(default_app_data(), CpiData(), "2026-05", date(2026, 6, 20))


def test_registry_contains_at_least_fifteen_rules() -> None:
    rules = registered_rules()
    assert len(rules) >= 15
    assert len({rule.rule_id for rule in rules}) == len(rules)
    assert all(rule.description for rule in rules)


def test_register_rule_rejects_duplicate_ids() -> None:
    class Duplicate(InsightRule):
        rule_id = "budget_exceeded"
        description = "Kopya"

        def evaluate(self, context: InsightContext) -> list[Insight]:
            return []

    registered_rules()
    with pytest.raises(ValueError, match="budget_exceeded"):
        register_rule(Duplicate)


def test_new_rule_is_added_just_by_decorating_a_class() -> None:
    @register_rule
    class HelloRule(InsightRule):
        rule_id = "test_hello"
        description = "Merhaba"

        def evaluate(self, context: InsightContext) -> list[Insight]:
            return [_insight("hello", 1)]

    try:
        assert "test_hello" in {rule.rule_id for rule in registered_rules()}
    finally:
        _REGISTRY.pop("test_hello")


def test_engine_sorts_by_priority_and_removes_duplicates(context: InsightContext) -> None:
    rule = _FixedRule(
        [
            _insight("a", 10),
            _insight("b", 90, Severity.CRITICAL),
            _insight("a", 50),
            _insight("c", 50, Severity.WARNING),
        ]
    )
    result = InsightEngine([rule]).run(context)
    assert [item.id for item in result] == ["b", "c", "a"]
    assert result[2].priority == 50


def test_engine_survives_a_broken_rule(context: InsightContext) -> None:
    engine = InsightEngine([_BrokenRule(), _FixedRule([_insight("ok", 1)])])
    assert [item.id for item in engine.run(context)] == ["ok"]
    assert len(engine.rules) == 2


def test_engine_with_default_rules_on_empty_data(context: InsightContext) -> None:
    assert InsightEngine().run(context) == []


def test_severity_labels() -> None:
    assert Severity.CRITICAL.label == "Kritik"
    assert Severity.POSITIVE.icon == "✅"
    assert Severity.CRITICAL.rank > Severity.WARNING.rank > Severity.INFO.rank
