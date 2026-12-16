"""RecurringService ve takvim hesabı testleri."""

from datetime import date
from decimal import Decimal

import pytest

from parapusula.enums import Frequency, TransactionKind, TransactionSource
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import RecurringRule
from parapusula.services.recurring_service import RecurringService
from parapusula.services.schedule import monthly_equivalent, occurrences
from parapusula.storage.memory_repository import MemoryRepository


def _rule(frequency: Frequency, day: int, start: date, **kwargs: object) -> RecurringRule:
    return RecurringRule(
        name=kwargs.pop("name", "Kural"),  # type: ignore[arg-type]
        kind=kwargs.pop("kind", TransactionKind.EXPENSE),  # type: ignore[arg-type]
        amount=kwargs.pop("amount", 9900),  # type: ignore[arg-type]
        category_id=kwargs.pop("category_id", "abonelikler"),  # type: ignore[arg-type]
        frequency=frequency,
        day=day,
        start_date=start,
        **kwargs,  # type: ignore[arg-type]
    )


def test_monthly_31st_moves_to_month_end() -> None:
    rule = _rule(Frequency.MONTHLY, 31, date(2026, 1, 1))
    days = occurrences(rule, date(2026, 1, 1), date(2026, 5, 31))
    assert days == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
        date(2026, 5, 31),
    ]


def test_monthly_respects_start_and_end() -> None:
    rule = _rule(Frequency.MONTHLY, 15, date(2026, 1, 20), end_date=date(2026, 4, 10))
    assert occurrences(rule, date(2025, 1, 1), date(2026, 12, 31)) == [
        date(2026, 2, 15),
        date(2026, 3, 15),
    ]
    assert occurrences(rule, date(2026, 5, 1), date(2026, 12, 31)) == []


def test_weekly_rule() -> None:
    rule = _rule(Frequency.WEEKLY, 5, date(2026, 6, 1))  # her cuma
    days = occurrences(rule, date(2026, 6, 1), date(2026, 6, 30))
    assert days == [date(2026, 6, 5), date(2026, 6, 12), date(2026, 6, 19), date(2026, 6, 26)]
    assert all(day.isoweekday() == 5 for day in days)


def test_yearly_rule_including_leap_day() -> None:
    rule = _rule(Frequency.YEARLY, 29, date(2024, 2, 29))
    assert occurrences(rule, date(2024, 1, 1), date(2026, 12, 31)) == [
        date(2024, 2, 29),
        date(2025, 2, 28),
        date(2026, 2, 28),
    ]


def test_monthly_equivalent() -> None:
    assert monthly_equivalent(_rule(Frequency.MONTHLY, 1, date(2026, 1, 1), amount=1200)) == 1200
    assert monthly_equivalent(_rule(Frequency.WEEKLY, 1, date(2026, 1, 1), amount=1200)) == Decimal(
        5200
    )
    assert monthly_equivalent(_rule(Frequency.YEARLY, 1, date(2026, 1, 1), amount=1200)) == 100


def test_generate_due_is_idempotent(empty_repo: MemoryRepository, today: date) -> None:
    service = RecurringService(empty_repo, clock=lambda: today)
    rule = service.add(
        name="Müzik aboneliği",
        kind=TransactionKind.EXPENSE,
        amount=9900,
        category_id="abonelikler",
        frequency=Frequency.MONTHLY,
        day=15,
        start_date=date(2026, 1, 15),
    )
    created = service.generate_due()
    assert [tx.date for tx in created] == [date(2026, month, 15) for month in range(1, 7)]
    assert all(tx.source is TransactionSource.RECURRING for tx in created)
    assert all(tx.recurring_rule_id == rule.id for tx in created)
    assert rule.last_generated == date(2026, 6, 15)

    saves = empty_repo.save_count
    assert service.generate_due() == []
    assert service.generate_due(today) == []
    assert empty_repo.save_count == saves
    assert len(empty_repo.get_data().transactions) == 6


def test_generate_skips_existing_even_if_last_generated_lost(
    empty_repo: MemoryRepository, today: date
) -> None:
    service = RecurringService(empty_repo, clock=lambda: today)
    rule = service.add(
        name="Burs",
        kind=TransactionKind.INCOME,
        amount=300000,
        category_id="burs_kyk",
        frequency=Frequency.MONTHLY,
        day=5,
        start_date=date(2026, 5, 1),
    )
    service.generate_due()
    rule.last_generated = None  # örneğin elle düzenlenmiş bir dosya
    assert service.generate_due() == []
    assert len(empty_repo.get_data().transactions) == 2


def test_inactive_rule_is_not_generated(empty_repo: MemoryRepository, today: date) -> None:
    service = RecurringService(empty_repo, clock=lambda: today)
    service.add(
        name="Pasif",
        kind=TransactionKind.EXPENSE,
        amount=100,
        category_id="abonelikler",
        frequency=Frequency.WEEKLY,
        day=1,
        start_date=date(2026, 6, 1),
        active=False,
    )
    assert service.generate_due() == []


def test_crud_and_validation(empty_repo: MemoryRepository, today: date) -> None:
    service = RecurringService(empty_repo, clock=lambda: today)
    with pytest.raises(ValidationError):
        service.add(
            name="Yanlış",
            kind=TransactionKind.INCOME,
            amount=100,
            category_id="market",
            frequency=Frequency.MONTHLY,
            day=1,
            start_date=date(2026, 1, 1),
        )
    rule = service.add(
        name="Telefon",
        kind=TransactionKind.EXPENSE,
        amount=45000,
        category_id="faturalar",
        frequency=Frequency.MONTHLY,
        day=20,
        start_date=date(2026, 6, 1),
    )
    service.generate_due()
    updated = service.update(rule.id, amount=50000, active=False)
    assert updated.amount == 50000
    assert not updated.active
    assert updated.last_generated == date(2026, 6, 20)
    with pytest.raises(ValidationError, match="Bilinmeyen"):
        service.update(rule.id, renk="mavi")
    with pytest.raises(ValidationError):
        service.update(rule.id, category_id="burs_kyk")
    assert [r.name for r in service.list_rules()] == ["Telefon"]

    service.delete(rule.id)
    with pytest.raises(NotFoundError):
        service.get(rule.id)
    # Üretilmiş işlem geçmişte kalır, yalnızca kural bağlantısı kopar.
    remaining = empty_repo.get_data().transactions
    assert len(remaining) == 1
    assert remaining[0].recurring_rule_id is None


def test_upcoming_and_fixed_cost_load(memory_repo: MemoryRepository, today: date) -> None:
    service = RecurringService(memory_repo, clock=lambda: today)
    service.add(
        name="Telefon",
        kind=TransactionKind.EXPENSE,
        amount=45000,
        category_id="faturalar",
        frequency=Frequency.MONTHLY,
        day=25,
        start_date=date(2026, 1, 1),
    )
    service.add(
        name="Kahve kulübü",
        kind=TransactionKind.EXPENSE,
        amount=12000,
        category_id="yemek_kafe",
        frequency=Frequency.WEEKLY,
        day=1,
        start_date=date(2026, 1, 1),
    )
    service.add(
        name="Biten",
        kind=TransactionKind.EXPENSE,
        amount=99999,
        category_id="faturalar",
        frequency=Frequency.MONTHLY,
        day=1,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 3, 1),
    )
    upcoming = service.upcoming(7)  # 21-27 Haziran
    assert [(item.day, item.rule.name) for item in upcoming] == [
        (date(2026, 6, 22), "Kahve kulübü"),
        (date(2026, 6, 25), "Telefon"),
    ]
    load = service.fixed_cost_load()
    assert load.monthly_total == 45000 + 52000  # 12.000 × 52 / 12 = 52.000
    assert load.average_income == 650000
    assert load.ratio == Decimal(97000) / Decimal(650000)
