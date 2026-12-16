"""BudgetService testleri: devralma, eşikler ve uyarılar."""

from datetime import date
from decimal import Decimal

import pytest

from parapusula.exceptions import ValidationError
from parapusula.services.budget_service import BudgetLevel, BudgetService
from parapusula.storage.memory_repository import MemoryRepository
from tests.conftest import make_tx


def test_inherits_from_latest_previous_month(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    may = service.effective_budget("2026-05")
    assert may.source_month == "2026-04"
    assert may.is_inherited
    assert may.limits == {"market": 110000, "yemek_kafe": 25000}

    service.set_limits("2026-06", {"market": 50000})
    assert service.effective_budget("2026-09").limits == {"market": 50000}
    assert not service.effective_budget("2026-06").is_inherited

    none = service.effective_budget("2026-03")
    assert none.source_month is None
    assert none.limits == {}
    assert not none.is_inherited


def test_set_limits_validation(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    service.set_limits("2026-07", {"market": 100, "ulasim": None, "giyim": 0})
    assert memory_repo.get_data().budgets["2026-07"] == {"market": 100}
    with pytest.raises(ValidationError):
        service.set_limits("2026-07", {"burs_kyk": 100})
    with pytest.raises(ValidationError):
        service.set_limits("2026-07", {"yok": 100})
    with pytest.raises(ValidationError):
        service.set_limits("2026-07", {"market": -5})
    with pytest.raises(ValidationError):
        service.set_limits("2026-7", {"market": 5})


def test_copy_previous_month(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    copied = service.copy_previous_month("2026-06")
    assert copied == {"market": 110000, "yemek_kafe": 25000}
    assert memory_repo.get_data().budgets["2026-06"] == copied
    with pytest.raises(ValidationError):
        service.copy_previous_month("2026-01")


def test_thresholds(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    assert service.level_for(Decimal("0.79")) is BudgetLevel.OK
    assert service.level_for(Decimal("0.8")) is BudgetLevel.WARNING
    assert service.level_for(Decimal("1")) is BudgetLevel.WARNING
    assert service.level_for(Decimal("1.01")) is BudgetLevel.OVER
    service.set_warning_ratio(Decimal("0.9"))
    assert service.level_for(Decimal("0.85")) is BudgetLevel.OK
    with pytest.raises(ValidationError):
        service.set_warning_ratio(Decimal("1.2"))


def test_statuses(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    statuses = {s.category_id: s for s in service.statuses("2026-05")}
    market = statuses["market"]  # 1.200 / 1.100 → aşıldı
    assert market.spent == 120000
    assert market.remaining == -10000
    assert market.level is BudgetLevel.OVER
    cafe = statuses["yemek_kafe"]  # 300 / 250 → aşıldı
    assert cafe.level is BudgetLevel.OVER
    april = {s.category_id: s for s in service.statuses("2026-04")}
    assert april["market"].level is BudgetLevel.WARNING  # 1.000 / 1.100 = %91
    assert april["yemek_kafe"].level is BudgetLevel.WARNING  # 200 / 250 = %80
    assert service.total_budget("2026-04") == 135000


def test_expense_alert_only_when_level_worsens(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    data = memory_repo.get_data()
    service.set_limits("2026-06", {"market": 100000})

    # 600 → 850: OK'ten WARNING'e geçiş
    data.transactions.append(make_tx(25000, date(2026, 6, 5)))
    alert = service.expense_alert("market", "2026-06", 25000)
    assert alert is not None
    assert alert.status.level is BudgetLevel.WARNING
    assert "Market kategorisinde" in alert.message

    # 850 → 900: zaten WARNING, uyarı yok
    data.transactions.append(make_tx(5000, date(2026, 6, 6)))
    assert service.expense_alert("market", "2026-06", 5000) is None

    # 900 → 1.200: aşıldı
    data.transactions.append(make_tx(30000, date(2026, 6, 7)))
    alert = service.expense_alert("market", "2026-06", 30000)
    assert alert is not None
    assert alert.status.level is BudgetLevel.OVER
    assert "aşıldı" in alert.message

    assert service.expense_alert("ulasim", "2026-06", 100) is None


def test_budget_to_income_ratio(memory_repo: MemoryRepository) -> None:
    service = BudgetService(memory_repo)
    # Haziran için ortalama gelir: Nisan (8.000) ve Mayıs (5.000) → 6.500
    ratio = service.budget_to_income_ratio("2026-06")
    assert ratio == Decimal(135000) / Decimal(650000)
    empty = BudgetService(MemoryRepository())
    assert empty.budget_to_income_ratio("2026-06") is None
