"""Bildirim kuralları: ne zaman, hangi metinle, hangi anahtarla."""

from datetime import date, timedelta

import pytest

from parapusula.defaults import default_app_data
from parapusula.enums import Frequency, TransactionKind, TransactionSource
from parapusula.services.container import build_services
from parapusula.services.notices import (
    NoticeKind,
    budget_notices,
    current_notices,
    daily_notices,
    default_kinds,
    deficit_notices,
    inactive_notices,
    payment_notices,
    weekly_notices,
)
from parapusula.storage.memory_repository import MemoryRepository
from tests.conftest import income, make_tx

TODAY = date(2026, 6, 22)  # Pazartesi


@pytest.fixture
def repo():
    return MemoryRepository(default_app_data())


@pytest.fixture
def services(repo):
    return build_services(repo, lambda: TODAY)


def test_budget_notice_changes_key_when_limit_is_exceeded(repo, services):
    services.budgets.set_limits("2026-06", {"market": 100000, "ulasim": 50000})
    repo.get_data().transactions.append(make_tx(85000, TODAY))
    near = budget_notices(services)
    assert [notice.key for notice in near] == ["budget:2026-06:market:warning"]
    assert near[0].title == "Market limitinin %85 kadarı bitti"
    assert near[0].body == "1.000 ₺ limitten 150,00 ₺ kaldı. Ay sonuna 8 gün var."
    repo.get_data().transactions.append(make_tx(20000, TODAY))
    over = budget_notices(services)
    assert over[0].key.endswith(":over")
    assert over[0].title == "Market limiti aşıldı"
    assert "50,00 ₺ üstündesin" in over[0].body


def test_payment_notice_only_the_day_before(services):
    def add(name, day, kind=TransactionKind.EXPENSE, category="kira_yurt"):
        services.recurring.add(
            name=name,
            kind=kind,
            amount=350000,
            category_id=category,
            frequency=Frequency.MONTHLY,
            day=day,
            start_date=date(2026, 1, 1),
        )

    add("Yurt", 23)
    add("Spotify", 24, category="abonelikler")
    add("Burs", 23, TransactionKind.INCOME, "burs_kyk")
    notices = payment_notices(services)
    assert [notice.title for notice in notices] == ["Yarın ödeme var: Yurt"]
    assert notices[0].key.endswith("2026-06-23")


def test_deficit_notice_gives_a_daily_target(repo, services):
    repo.get_data().transactions = [
        income(500000, date(2026, 6, 1)),
        *(make_tx(20000, date(2026, 6, day)) for day in range(1, 23)),
    ]
    notice = deficit_notices(services)[0]
    assert notice.title == "Ay sonunda 1.000 ₺ açık görünüyor"
    assert notice.body.startswith("Günde ")
    assert notice.key == "deficit:2026-06-22"


def test_no_deficit_notice_without_income_or_early_in_the_month(repo, services):
    repo.get_data().transactions = [make_tx(20000, date(2026, 6, 1))]
    assert deficit_notices(services) == []
    early = build_services(repo, lambda: date(2026, 6, 3))
    repo.get_data().transactions.append(income(1000, date(2026, 6, 1)))
    assert deficit_notices(early) == []


def test_weekly_summary_on_mondays_only(repo, services):
    repo.get_data().transactions = [
        make_tx(30000, TODAY - timedelta(days=2)),
        make_tx(10000, TODAY - timedelta(days=3), "ulasim"),
        make_tx(50000, TODAY - timedelta(days=9)),
        make_tx(99900, TODAY),
    ]
    notice = weekly_notices(services)[0]
    assert notice.title == "Geçen hafta 400 ₺ harcadın"
    assert notice.body == "Önceki haftadan 100 ₺ az. En çok Market: 300 ₺."
    assert weekly_notices(build_services(repo, lambda: TODAY + timedelta(days=1))) == []


def test_daily_share_and_exhausted_month(repo, services):
    assert daily_notices(services) == []
    repo.get_data().transactions = [income(90000, date(2026, 6, 1))]
    assert daily_notices(services)[0].title == "Bugün 100 ₺ harcayabilirsin"
    repo.get_data().transactions.append(make_tx(95000, date(2026, 6, 5)))
    assert daily_notices(services)[0].title == "Bugün için harcama payı kalmadı"


def test_inactive_reminder_ignores_automatic_records(repo, services):
    assert inactive_notices(services) == []
    repo.get_data().transactions = [
        make_tx(1000, TODAY - timedelta(days=4)),
        make_tx(1000, TODAY, source=TransactionSource.RECURRING, recurring_rule_id=None),
    ]
    notice = inactive_notices(services)[0]
    assert notice.title == "4 gündür harcama girmedin"
    repo.get_data().transactions.append(make_tx(1, TODAY, source=TransactionSource.RECEIPT))
    assert inactive_notices(services) == []


def test_only_enabled_kinds_are_listed(repo, services):
    services.budgets.set_limits("2026-06", {"market": 1000})
    repo.get_data().transactions = [make_tx(5000, TODAY - timedelta(days=5))]
    kinds = {notice.kind for notice in current_notices(services, set(NoticeKind))}
    assert kinds == {NoticeKind.BUDGET, NoticeKind.WEEKLY, NoticeKind.INACTIVE}
    assert current_notices(services, set()) == []


def test_daily_kinds_are_off_until_the_user_wants_them():
    assert default_kinds() == {
        NoticeKind.BUDGET,
        NoticeKind.PAYMENT,
        NoticeKind.DEFICIT,
        NoticeKind.WEEKLY,
    }
    assert all(kind.label and kind.explanation for kind in NoticeKind)
