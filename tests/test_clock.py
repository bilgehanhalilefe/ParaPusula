"""Sunucu saati: Türkiye'de gece yarısından sonra "bugün" doğru mu."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfoNotFoundError

import pytest

from parapusula.utils import clock


@pytest.fixture(autouse=True)
def restore_clock():
    yield
    clock.use_system_time()


def frozen(monkeypatch, moment):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)

    monkeypatch.setattr(clock, "datetime", Frozen)


def test_today_follows_turkey_not_the_server(monkeypatch):
    frozen(monkeypatch, datetime(2026, 12, 24, 22, 30, tzinfo=UTC))
    clock.use_turkey_time()
    assert clock.today().isoformat() == "2026-12-25"
    assert clock.now().hour == 1
    assert clock.now().tzinfo is None


def test_fixed_offset_when_time_zone_data_is_missing(monkeypatch):
    def missing(_name):
        raise ZoneInfoNotFoundError

    monkeypatch.setattr(clock, "ZoneInfo", missing)
    frozen(monkeypatch, datetime(2026, 7, 1, 21, 30, tzinfo=UTC))
    clock.use_turkey_time()
    assert clock.now().hour == 0
    assert clock.today().isoformat() == "2026-07-02"
