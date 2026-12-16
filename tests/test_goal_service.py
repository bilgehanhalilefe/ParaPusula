"""GoalService testleri: gereken aylık tutar, hız, tahmini bitiş ve durum."""

from datetime import date
from decimal import Decimal

import pytest

from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import Goal, GoalContribution
from parapusula.services.goal_service import GoalService, GoalStatus, compute_progress
from parapusula.storage.memory_repository import MemoryRepository

TODAY = date(2026, 6, 20)


def _goal(target: int, target_date: date, contributions: list[tuple[date, int]]) -> Goal:
    return Goal(
        name="Laptop",
        target_amount=target,
        target_date=target_date,
        contributions=[GoalContribution(day, amount) for day, amount in contributions],
    )


def test_required_monthly_amount_rounds_up() -> None:
    goal = _goal(3_000_000, date(2026, 12, 31), [(date(2026, 1, 10), 1_000_001)])
    progress = compute_progress(goal, TODAY)
    assert progress.months_left == 6
    assert progress.remaining == 1_999_999
    assert progress.required_monthly == 333_334  # 1.999.999 / 6 yukarı yuvarlanır
    assert progress.ratio == Decimal(1_000_001) / Decimal(3_000_000)


def test_on_track_when_recent_rate_is_enough() -> None:
    goal = _goal(
        600_000,
        date(2026, 12, 31),
        [(date(2026, 4, 1), 100_000), (date(2026, 5, 1), 100_000), (date(2026, 6, 1), 100_000)],
    )
    progress = compute_progress(goal, TODAY)
    assert progress.recent_monthly_rate == 100_000
    assert progress.required_monthly == 50_000
    assert progress.status is GoalStatus.ON_TRACK
    assert progress.estimated_completion == date(2026, 9, 30)  # 3 ay sonra


def test_behind_when_rate_is_too_low() -> None:
    goal = _goal(
        3_000_000,
        date(2026, 9, 30),
        [(date(2025, 1, 1), 500_000), (date(2026, 6, 1), 30_000)],
    )
    progress = compute_progress(goal, TODAY)
    assert progress.recent_monthly_rate == 10_000
    assert progress.status is GoalStatus.BEHIND
    assert progress.status.label == "Geride"


def test_no_recent_contribution_has_no_estimate() -> None:
    progress = compute_progress(_goal(100_000, date(2027, 1, 1), []), TODAY)
    assert progress.estimated_completion is None
    assert progress.status is GoalStatus.BEHIND


def test_past_target_date_is_behind_and_needs_everything_now() -> None:
    goal = _goal(100_000, date(2026, 1, 31), [(date(2026, 6, 1), 300_000 // 10)])
    progress = compute_progress(goal, TODAY)
    assert progress.months_left == 1
    assert progress.required_monthly == 70_000
    assert progress.status is GoalStatus.BEHIND


def test_completed_goal() -> None:
    goal = _goal(
        100_000, date(2026, 12, 31), [(date(2026, 3, 3), 60_000), (date(2026, 5, 5), 50_000)]
    )
    progress = compute_progress(goal, TODAY)
    assert progress.status is GoalStatus.COMPLETED
    assert progress.remaining == 0
    assert progress.ratio == 1
    assert progress.estimated_completion == date(2026, 5, 5)
    assert progress.status.label == "Tamamlandı"


def test_service_crud(empty_repo: MemoryRepository) -> None:
    service = GoalService(empty_repo, clock=lambda: TODAY)
    laptop = service.add("Laptop", 3_000_000, date(2027, 6, 30))
    trip = service.add("Tatil", 500_000, date(2026, 8, 31))
    assert [goal.name for goal in service.list_goals()] == ["Tatil", "Laptop"]

    service.add_contribution(laptop.id, 250_000, date(2026, 6, 1))
    service.add_contribution(laptop.id, 100_000, date(2026, 5, 1))
    assert [c.date.month for c in service.get(laptop.id).contributions] == [5, 6]
    with pytest.raises(ValidationError):
        service.add_contribution(laptop.id, 0, date(2026, 6, 1))

    updated = service.update(laptop.id, "Yeni laptop", 3_500_000, date(2027, 6, 30))
    assert updated.saved_amount == 350_000
    assert service.progress(updated).saved == 350_000
    assert len(service.all_progress()) == 2

    service.delete(trip.id)
    with pytest.raises(NotFoundError):
        service.get(trip.id)
