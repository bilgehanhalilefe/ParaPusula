"""Anahtar kelimeyle otomatik kategorilendirme ve kuralların yönetimi.

Eşleştirme, Türkçe normalizasyondan sonra yapılır: "MİGROS", "MIGROS" ve
"Migros" aynı kurala uyar. Birden çok kural eşleşirse önceliği yüksek olan
kazanır; öncelikler eşitse daha uzun (daha belirgin) anahtar kelime kazanır.
Hiçbir kural eşleşmezse işlem "Diğer" (ya da "Diğer gelir") olarak işaretlenir.
"""

from dataclasses import dataclass

from parapusula.defaults import other_category_id
from parapusula.enums import TransactionKind
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import CategorizationRule, Category
from parapusula.storage.base import Repository
from parapusula.utils.text import normalize_for_match


@dataclass(frozen=True)
class CategoryMatch:
    """Kategorilendirme sonucu."""

    category_id: str
    rule_id: str | None

    @property
    def matched(self) -> bool:
        """Bir kural eşleşti mi."""
        return self.rule_id is not None


class Categorizer:
    """Kuralları bir kez hazırlayıp açıklamaları hızlıca kategorilendirir.

    Args:
        rules: Kategorilendirme kuralları.
        categories: Kategori kimliği → kategori.
    """

    def __init__(self, rules: list[CategorizationRule], categories: dict[str, Category]) -> None:
        prepared = [
            (normalize_for_match(rule.keyword), rule, categories[rule.category_id].kind)
            for rule in rules
            if rule.category_id in categories
        ]
        # Öncelik yüksek olan önce, eşitse uzun anahtar kelime önce denenir.
        self._rules = sorted(
            prepared, key=lambda item: (item[1].priority, len(item[0])), reverse=True
        )

    def categorize(self, description: str, kind: TransactionKind) -> CategoryMatch:
        """Açıklamaya ve işlem türüne uyan ilk kuralın kategorisini verir."""
        text = normalize_for_match(description)
        for keyword, rule, category_kind in self._rules:
            if category_kind is kind and keyword and keyword in text:
                return CategoryMatch(rule.category_id, rule.id)
        return CategoryMatch(other_category_id(kind), None)

    def keywords(self, kind: TransactionKind) -> list[tuple[str, str]]:
        """Türün kurallarını öncelik sırasıyla (normalize kelime, kategori) olarak verir."""
        return [
            (keyword, rule.category_id)
            for keyword, rule, category_kind in self._rules
            if category_kind is kind and keyword
        ]


class CategorizationRuleService:
    """Kategorilendirme kurallarını yöneten servis.

    Args:
        repo: Veri deposu.
    """

    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def list_rules(self) -> list[CategorizationRule]:
        """Kuralları önceliğe (büyükten küçüğe) ve anahtar kelimeye göre sıralı verir."""
        rules = self._repo.get_data().categorization_rules
        return sorted(rules, key=lambda rule: (-rule.priority, normalize_for_match(rule.keyword)))

    def categorizer(self) -> Categorizer:
        """Güncel kurallarla hazırlanmış bir ``Categorizer`` verir."""
        data = self._repo.get_data()
        return Categorizer(data.categorization_rules, data.category_map())

    def get(self, rule_id: str) -> CategorizationRule:
        """Kimliği verilen kuralı döndürür.

        Raises:
            NotFoundError: Kural yoksa.
        """
        for rule in self._repo.get_data().categorization_rules:
            if rule.id == rule_id:
                return rule
        raise NotFoundError("Kategorilendirme kuralı bulunamadı.")

    def _check(self, keyword: str, category_id: str, ignore_id: str | None = None) -> None:
        if category_id not in self._repo.get_data().category_map():
            raise ValidationError("Kuralın kategorisi bulunamadı.")
        wanted = normalize_for_match(keyword)
        for rule in self._repo.get_data().categorization_rules:
            same = normalize_for_match(rule.keyword) == wanted and rule.category_id == category_id
            if same and rule.id != ignore_id:
                raise ValidationError(f"'{rule.keyword}' için bu kategoride zaten bir kural var.")

    def add(self, keyword: str, category_id: str, priority: int = 10) -> CategorizationRule:
        """Yeni kural ekler."""
        rule = CategorizationRule(keyword=keyword, category_id=category_id, priority=priority)
        self._check(rule.keyword, category_id)
        self._repo.get_data().categorization_rules.append(rule)
        self._repo.save()
        return rule

    def update(
        self, rule_id: str, keyword: str, category_id: str, priority: int
    ) -> CategorizationRule:
        """Kuralı günceller."""
        current = self.get(rule_id)
        updated = CategorizationRule(
            id=current.id, keyword=keyword, category_id=category_id, priority=priority
        )
        self._check(updated.keyword, category_id, ignore_id=rule_id)
        rules = self._repo.get_data().categorization_rules
        rules[rules.index(current)] = updated
        self._repo.save()
        return updated

    def delete(self, rule_id: str) -> None:
        """Kuralı siler."""
        rule = self.get(rule_id)
        self._repo.get_data().categorization_rules.remove(rule)
        self._repo.save()
