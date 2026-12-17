"""Kategori servisi: ekleme, düzenleme, arşivleme, silme ve işlem taşıma.

Kural: İşlemi olan bir kategori silinemez. Kullanıcı ya kategoriyi arşivler
(yeni girişlerde görünmez, geçmişte kalır) ya da işlemlerini başka bir
kategoriye taşır, sonra siler.
"""

import logging

from parapusula.defaults import OTHER_EXPENSE_CATEGORY_ID, OTHER_INCOME_CATEGORY_ID
from parapusula.enums import TransactionKind
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import Category
from parapusula.storage.base import Repository
from parapusula.utils.text import normalize_for_match, slugify

logger = logging.getLogger(__name__)

PROTECTED_CATEGORY_IDS = frozenset({OTHER_EXPENSE_CATEGORY_ID, OTHER_INCOME_CATEGORY_ID})


class CategoryService:
    """Kategorilerle ilgili iş kuralları.

    Args:
        repo: Veri deposu.
    """

    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    # ------------------------------------------------------------------
    # Okuma
    # ------------------------------------------------------------------
    def list_categories(
        self, kind: TransactionKind | None = None, *, include_archived: bool = True
    ) -> list[Category]:
        """Kategorileri listeler; türe ve arşiv durumuna göre süzülebilir."""
        return [
            category
            for category in self._repo.get_data().categories
            if (kind is None or category.kind is kind)
            and (include_archived or not category.archived)
        ]

    def category_map(self) -> dict[str, Category]:
        """Kategori kimliği → kategori sözlüğü."""
        return self._repo.get_data().category_map()

    def get(self, category_id: str) -> Category:
        """Kimliği verilen kategoriyi döndürür.

        Raises:
            NotFoundError: Kategori yoksa.
        """
        category = self.category_map().get(category_id)
        if category is None:
            raise NotFoundError("Kategori bulunamadı.")
        return category

    def usage_count(self, category_id: str) -> int:
        """Kategoriye bağlı işlem sayısını verir."""
        return sum(1 for tx in self._repo.get_data().transactions if tx.category_id == category_id)

    # ------------------------------------------------------------------
    # Yazma
    # ------------------------------------------------------------------
    def add(self, name: str, kind: TransactionKind, color: str, icon: str) -> Category:
        """Yeni kategori ekler; kimlik addan otomatik üretilir ("Spor Salonu" → "spor_salonu").

        Raises:
            ValidationError: Aynı türde aynı adlı bir kategori zaten varsa.
        """
        self._ensure_unique_name(name, kind)
        category = Category(id=self._unique_id(name), name=name, kind=kind, color=color, icon=icon)
        self._repo.get_data().categories.append(category)
        self._repo.save()
        logger.info("Kategori eklendi: %s", category.id)
        return category

    def update(
        self,
        category_id: str,
        *,
        name: str,
        color: str,
        icon: str,
        kind: TransactionKind | None = None,
    ) -> Category:
        """Kategorinin adını, rengini, simgesini ve (kullanılmıyorsa) türünü günceller.

        Raises:
            ValidationError: Tür değiştirilmek isteniyor ama kategori kullanımdaysa
                ya da "Diğer" kategorilerinden biriyse.
        """
        current = self.get(category_id)
        new_kind = kind or current.kind
        if new_kind is not current.kind and category_id in PROTECTED_CATEGORY_IDS:
            raise ValidationError(
                "'Diğer' kategorilerinin türü değiştirilemez; içe aktarmada gereklidir."
            )
        if new_kind is not current.kind and self._is_referenced(category_id):
            raise ValidationError(
                "İşlemi ya da düzenli işlemi olan bir kategorinin türü değiştirilemez."
            )
        if normalize_for_match(name) != normalize_for_match(current.name):
            self._ensure_unique_name(name, new_kind)
        updated = Category(
            id=current.id,
            name=name,
            kind=new_kind,
            color=color,
            icon=icon,
            is_default=current.is_default,
            archived=current.archived,
        )
        self._replace(updated)
        return updated

    def set_archived(self, category_id: str, archived: bool) -> Category:
        """Kategoriyi arşivler ya da arşivden çıkarır.

        Raises:
            ValidationError: "Diğer" kategorileri arşivlenmek istenirse.
        """
        category = self.get(category_id)
        if archived and category_id in PROTECTED_CATEGORY_IDS:
            raise ValidationError("'Diğer' kategorileri arşivlenemez; içe aktarmada gereklidir.")
        category.archived = archived
        self._repo.save()
        return category

    def delete(self, category_id: str) -> None:
        """İşlemi olmayan bir kategoriyi siler.

        Bütçelerdeki limitleri ve ona bağlı kategorilendirme kuralları da silinir.

        Raises:
            ValidationError: Kategori korumalıysa, işlemi ya da düzenli işlemi varsa.
        """
        category = self.get(category_id)
        if category_id in PROTECTED_CATEGORY_IDS:
            raise ValidationError("'Diğer' kategorileri silinemez.")
        count = self.usage_count(category_id)
        if count:
            raise ValidationError(
                f"Bu kategoride {count} işlem var. Silmek yerine arşivleyin ya da "
                "işlemleri başka bir kategoriye taşıyın."
            )
        data = self._repo.get_data()
        if any(rule.category_id == category_id for rule in data.recurring_rules):
            raise ValidationError(
                "Bu kategoriyi kullanan düzenli işlemler var; önce onları değiştirin."
            )
        data.categories.remove(category)
        for limits in data.budgets.values():
            limits.pop(category_id, None)
        data.categorization_rules = [
            rule for rule in data.categorization_rules if rule.category_id != category_id
        ]
        self._repo.save()
        logger.info("Kategori silindi: %s", category_id)

    def move_transactions(self, source_id: str, target_id: str) -> int:
        """Bir kategorinin bütün işlemlerini ve düzenli işlemlerini başka kategoriye taşır.

        Returns:
            Taşınan işlem sayısı.

        Raises:
            ValidationError: Kategoriler aynıysa ya da türleri farklıysa.
        """
        source = self.get(source_id)
        target = self.get(target_id)
        if source.id == target.id:
            raise ValidationError("Kaynak ve hedef kategori aynı olamaz.")
        if source.kind is not target.kind:
            raise ValidationError("İşlemler yalnızca aynı türdeki bir kategoriye taşınabilir.")
        data = self._repo.get_data()
        moved = 0
        for tx in data.transactions:
            if tx.category_id == source_id:
                tx.category_id = target_id
                moved += 1
        for rule in data.recurring_rules:
            if rule.category_id == source_id:
                rule.category_id = target_id
        self._repo.save()
        logger.info("%d işlem %s → %s taşındı.", moved, source_id, target_id)
        return moved

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------
    def _replace(self, updated: Category) -> None:
        categories = self._repo.get_data().categories
        for index, category in enumerate(categories):
            if category.id == updated.id:
                categories[index] = updated
                break
        self._repo.save()

    def _is_referenced(self, category_id: str) -> bool:
        data = self._repo.get_data()
        return self.usage_count(category_id) > 0 or any(
            rule.category_id == category_id for rule in data.recurring_rules
        )

    def _ensure_unique_name(self, name: str, kind: TransactionKind) -> None:
        wanted = normalize_for_match(name)
        for category in self.list_categories(kind):
            if normalize_for_match(category.name) == wanted:
                raise ValidationError(f"'{category.name}' adında bir kategori zaten var.")

    def _unique_id(self, name: str) -> str:
        base = slugify(name) or "kategori"
        existing = set(self.category_map())
        candidate = base
        counter = 2
        while candidate in existing:
            candidate = f"{base}_{counter}"
            counter += 1
        return candidate
