"""Kural kayıt defteri (Registry deseni).

``@register_rule`` ile işaretlenen her sınıf, modül import edildiği anda
buraya eklenir. Motor, hangi kuralların var olduğunu bilmek zorunda kalmaz.
"""

from typing import TypeVar

from parapusula.insights.base import InsightRule

RuleT = TypeVar("RuleT", bound=type[InsightRule])

_REGISTRY: dict[str, type[InsightRule]] = {}


def register_rule(rule_class: RuleT) -> RuleT:
    """Sınıf dekoratörü: kuralı kayıt defterine ekler.

    Raises:
        ValueError: Aynı ``rule_id`` ile ikinci bir kural kaydedilmek istenirse.
    """
    rule_id = rule_class.rule_id
    if rule_id in _REGISTRY and _REGISTRY[rule_id] is not rule_class:
        raise ValueError(f"'{rule_id}' kimliğiyle kayıtlı başka bir kural var.")
    _REGISTRY[rule_id] = rule_class
    return rule_class


def registered_rules() -> list[InsightRule]:
    """Kayıtlı bütün kuralların birer örneğini verir.

    ``rules`` paketi burada import edilir; böylece içindeki bütün modüller
    yüklenir ve dekoratörler çalışarak kuralları kaydeder.
    """
    import parapusula.insights.rules  # noqa: F401 - import yan etkisiyle kayıt

    return [rule_class() for rule_class in _REGISTRY.values()]
