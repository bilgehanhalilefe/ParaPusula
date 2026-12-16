"""utils/dates.py testleri: ay aritmetiği, ay sonuna kaydırma ve Türkçe adlar."""

from datetime import date

import pytest

from parapusula.exceptions import ValidationError
from parapusula.utils.dates import (
    add_months,
    clamp_day,
    count_weekdays,
    days_in_month,
    format_date,
    format_date_long,
    format_month,
    is_valid_month_key,
    iter_days,
    last_n_months,
    month_diff,
    month_end,
    month_key,
    month_range,
    month_start,
    parse_iso_date,
    parse_iso_datetime,
    parse_month_key,
    previous_month,
    shift_date_by_months,
    week_start,
    weekday_name,
)


def test_month_key_and_parse() -> None:
    assert month_key(date(2026, 12, 14)) == "2026-12"
    assert parse_month_key("2026-03") == (2026, 3)
    assert is_valid_month_key("2026-12")
    assert not is_valid_month_key("2026-13")
    assert not is_valid_month_key("26-1")
    with pytest.raises(ValidationError):
        parse_month_key("2026-00")


@pytest.mark.parametrize(
    ("key", "count", "expected"),
    [
        ("2026-12", 1, "2027-01"),
        ("2026-01", -1, "2025-12"),
        ("2026-06", 18, "2027-12"),
        ("2026-06", -18, "2024-12"),
        ("2026-06", 0, "2026-06"),
    ],
)
def test_add_months(key: str, count: int, expected: str) -> None:
    assert add_months(key, count) == expected


def test_month_ranges() -> None:
    assert previous_month("2026-01") == "2025-12"
    assert month_diff("2026-12", "2027-06") == 6
    assert month_range("2026-11", "2027-02") == ["2026-11", "2026-12", "2027-01", "2027-02"]
    assert month_range("2026-05", "2026-04") == []
    assert last_n_months("2026-02", 3) == ["2025-12", "2026-01", "2026-02"]


def test_month_boundaries_and_leap_years() -> None:
    assert days_in_month(2024, 2) == 29
    assert days_in_month(2026, 2) == 28
    assert month_start("2026-02") == date(2026, 2, 1)
    assert month_end("2026-02") == date(2026, 2, 28)
    assert month_end("2028-02") == date(2028, 2, 29)


def test_clamp_day_moves_to_month_end() -> None:
    assert clamp_day(2026, 2, 31) == date(2026, 2, 28)
    assert clamp_day(2026, 4, 31) == date(2026, 4, 30)
    assert clamp_day(2026, 1, 31) == date(2026, 1, 31)
    assert shift_date_by_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert shift_date_by_months(date(2026, 3, 31), -1) == date(2026, 2, 28)


def test_parse_iso() -> None:
    assert parse_iso_date("2026-12-16") == date(2026, 12, 16)
    with pytest.raises(ValidationError):
        parse_iso_date("16.12.2026")
    assert parse_iso_datetime("2026-12-14T18:30:00").hour == 18
    with pytest.raises(ValidationError):
        parse_iso_datetime("dün")


def test_turkish_names_and_formats() -> None:
    day = date(2026, 12, 16)
    assert format_date(day) == "16.12.2026"
    assert format_month("2026-12") == "Aralık 2026"
    assert format_month("2026-02", short=True) == "Şub 2026"
    assert weekday_name(day) == "Çarşamba"
    assert weekday_name(date(2026, 12, 20), short=True) == "Paz"
    assert format_date_long(day) == "16 Aralık 2026 Çarşamba"


def test_count_weekdays_and_iter_days() -> None:
    # Aralık 2026: 1 Aralık Salı; 31 gün → Salı, Çarşamba, Perşembe 5'er kez.
    counts = count_weekdays(date(2026, 12, 1), date(2026, 12, 31))
    assert sum(counts.values()) == 31
    assert counts[1] == 5
    assert counts[0] == 4
    assert iter_days(date(2026, 1, 2), date(2026, 1, 1)) == []
    assert len(iter_days(date(2026, 1, 1), date(2026, 1, 7))) == 7


def test_week_start() -> None:
    assert week_start(date(2026, 12, 16)) == date(2026, 12, 14)
    assert week_start(date(2026, 12, 14)) == date(2026, 12, 14)
