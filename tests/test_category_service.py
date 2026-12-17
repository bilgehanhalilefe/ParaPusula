"""CategoryService testleri."""

from datetime import date

import pytest

from parapusula.enums import Frequency, TransactionKind
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import CategorizationRule, RecurringRule
from parapusula.services.category_service import CategoryService
from parapusula.storage.memory_repository import MemoryRepository


def test_list_and_get(memory_repo: MemoryRepository) -> None:
    service = CategoryService(memory_repo)
    assert len(service.list_categories()) == 18
    assert len(service.list_categories(TransactionKind.INCOME)) == 5
    assert service.get("market").name == "Market"
    with pytest.raises(NotFoundError):
        service.get("yok")
    assert service.usage_count("market") == 3


def test_add_generates_unique_readable_id(empty_repo: MemoryRepository) -> None:
    service = CategoryService(empty_repo)
    first = service.add("Spor Salonu", TransactionKind.EXPENSE, "#123456", "🏋️")
    assert first.id == "spor_salonu"
    second = service.add("Spor-Salonu!", TransactionKind.INCOME, "#123456", "🏋️")
    assert second.id == "spor_salonu_2"
    with pytest.raises(ValidationError, match="zaten var"):
        service.add("SPOR SALONU", TransactionKind.EXPENSE, "#123456", "x")
    assert empty_repo.save_count == 2


def test_update_and_kind_change_rules(memory_repo: MemoryRepository) -> None:
    service = CategoryService(memory_repo)
    updated = service.update("market", name="Süpermarket", color="#000000", icon="🧺")
    assert updated.name == "Süpermarket"
    assert service.get("market").color == "#000000"
    with pytest.raises(ValidationError, match="türü"):
        service.update(
            "market", name="Market", color="#000000", icon="x", kind=TransactionKind.INCOME
        )
    # Kullanılmayan kategorinin türü değişebilir.
    changed = service.update(
        "giyim", name="Giyim", color="#F15BB5", icon="👕", kind=TransactionKind.INCOME
    )
    assert changed.kind is TransactionKind.INCOME
    # "Diğer" kategorileri kullanılmasa bile tür değiştiremez (içe aktarma onlara düşer).
    with pytest.raises(ValidationError, match="'Diğer'"):
        service.update(
            "diger", name="Diğer", color="#8E8A82", icon="x", kind=TransactionKind.INCOME
        )
    with pytest.raises(ValidationError, match="zaten var"):
        service.update("saglik", name="ulaşım", color="#E63946", icon="💊")


def test_archive_and_protected(memory_repo: MemoryRepository) -> None:
    service = CategoryService(memory_repo)
    assert service.set_archived("market", True).archived
    assert "market" not in {
        c.id for c in service.list_categories(TransactionKind.EXPENSE, include_archived=False)
    }
    assert not service.set_archived("market", False).archived
    with pytest.raises(ValidationError):
        service.set_archived("diger", True)


def test_delete_rules(memory_repo: MemoryRepository) -> None:
    service = CategoryService(memory_repo)
    with pytest.raises(ValidationError, match="arşivleyin"):
        service.delete("market")
    with pytest.raises(ValidationError):
        service.delete("diger_gelir")

    data = memory_repo.get_data()
    data.budgets["2026-06"] = {"giyim": 5000}
    data.categorization_rules.append(CategorizationRule(keyword="lcw", category_id="giyim"))
    service.delete("giyim")
    assert "giyim" not in service.category_map()
    assert data.budgets["2026-06"] == {}
    assert data.categorization_rules == []

    data.recurring_rules.append(
        RecurringRule(
            "Spotify",
            TransactionKind.EXPENSE,
            100,
            "eglence",
            Frequency.MONTHLY,
            1,
            date(2026, 1, 1),
        )
    )
    with pytest.raises(ValidationError, match="düzenli"):
        service.delete("eglence")


def test_move_transactions_then_delete(memory_repo: MemoryRepository) -> None:
    service = CategoryService(memory_repo)
    memory_repo.get_data().recurring_rules.append(
        RecurringRule(
            "Kahve",
            TransactionKind.EXPENSE,
            100,
            "yemek_kafe",
            Frequency.WEEKLY,
            1,
            date(2026, 1, 1),
        )
    )
    moved = service.move_transactions("yemek_kafe", "market")
    assert moved == 2
    assert service.usage_count("yemek_kafe") == 0
    assert memory_repo.get_data().recurring_rules[0].category_id == "market"
    service.delete("yemek_kafe")

    with pytest.raises(ValidationError, match="aynı türdeki"):
        service.move_transactions("market", "burs_kyk")
    with pytest.raises(ValidationError, match="aynı olamaz"):
        service.move_transactions("market", "market")
