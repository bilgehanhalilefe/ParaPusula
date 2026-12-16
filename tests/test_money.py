"""utils/money.py testleri: ayrıştırma, biçimlendirme ve yuvarlama."""

from decimal import Decimal

import pytest

from parapusula.exceptions import ValidationError
from parapusula.utils.money import (
    amount_input_text,
    decimal_lira_to_kurus,
    format_amount,
    format_amount_short,
    format_percent,
    kurus_to_decimal,
    parse_amount,
    round_to_kurus,
    safe_ratio,
    to_display_float,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1234", 123400),
        ("1234,5", 123450),
        ("1.234,56", 123456),
        ("1234.56", 123456),
        ("1 234,56", 123456),
        ("1.234", 123400),
        ("12.345.678", 1234567800),
        ("12.50", 1250),
        ("1,234.56", 123456),
        ("0,99", 99),
        ("  450,50 ₺ ", 45050),
        ("450,50 TL", 45050),
        ("1 234,00", 123400),
        ("7", 700),
        ("+15,5", 1550),
    ],
)
def test_parse_amount_accepts_turkish_and_english_formats(text: str, expected: int) -> None:
    assert parse_amount(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "abc",
        "12,345,6",
        "1.234.5",
        "12,345",
        "1,2,3",
        "12.3456",
        "1.23.456,00",
        "12,",
        ",50",
        "1-2",
        "₺",
    ],
)
def test_parse_amount_rejects_invalid_input(text: str) -> None:
    with pytest.raises(ValidationError):
        parse_amount(text)


def test_parse_amount_rejects_none() -> None:
    with pytest.raises(ValidationError):
        parse_amount(None)  # type: ignore[arg-type]


def test_parse_amount_negative_requires_permission() -> None:
    with pytest.raises(ValidationError):
        parse_amount("-12,50")
    assert parse_amount("-12,50", allow_negative=True) == -1250
    assert parse_amount("1.250,00-", allow_negative=True) == -125000


def test_parse_amount_has_helpful_error_message() -> None:
    with pytest.raises(ValidationError) as info:
        parse_amount("12,345")
    assert "ondalık" in info.value.user_message


@pytest.mark.parametrize(
    ("kurus", "expected"),
    [
        (0, "0,00 ₺"),
        (5, "0,05 ₺"),
        (45050, "450,50 ₺"),
        (123456, "1.234,56 ₺"),
        (123456789, "1.234.567,89 ₺"),
        (-123456, "-1.234,56 ₺"),
    ],
)
def test_format_amount(kurus: int, expected: str) -> None:
    assert format_amount(kurus) == expected


def test_format_amount_options() -> None:
    assert format_amount(123456, symbol=False) == "1.234,56"
    assert format_amount(100, signed=True) == "+1,00 ₺"
    assert format_amount(0, signed=True) == "0,00 ₺"


def test_format_amount_short_rounds_half_up() -> None:
    assert format_amount_short(123450) == "1.235 ₺"
    assert format_amount_short(123449) == "1.234 ₺"
    assert format_amount_short(-250050) == "-2.501 ₺"


def test_round_trip_parse_format() -> None:
    for kurus in (1, 99, 100, 45050, 123456, 999999999):
        assert parse_amount(format_amount(kurus)) == kurus


def test_decimal_conversions_and_rounding() -> None:
    assert kurus_to_decimal(45050) == Decimal("450.50")
    assert round_to_kurus(Decimal("10.5")) == 11
    assert round_to_kurus(Decimal("10.49")) == 10
    assert round_to_kurus(Decimal("-10.5")) == -11
    assert decimal_lira_to_kurus(Decimal("1.005")) == 101
    assert decimal_lira_to_kurus(Decimal("0.1") + Decimal("0.2")) == 30
    with pytest.raises(ValidationError):
        decimal_lira_to_kurus("abc")  # type: ignore[arg-type]


def test_to_display_float_only_for_charts() -> None:
    assert to_display_float(45050) == pytest.approx(450.5)


@pytest.mark.parametrize(
    ("ratio", "kwargs", "expected"),
    [
        (Decimal("0.35"), {}, "%35"),
        (Decimal("0.355"), {"decimals": 1}, "%35,5"),
        (Decimal("-0.12"), {}, "-%12"),
        (Decimal("0.2"), {"signed": True}, "+%20"),
        (Decimal("0"), {"signed": True}, "%0"),
        (None, {}, "—"),
    ],
)
def test_format_percent(ratio: Decimal | None, kwargs: dict[str, object], expected: str) -> None:
    assert format_percent(ratio, **kwargs) == expected  # type: ignore[arg-type]


def test_safe_ratio_and_input_text() -> None:
    assert safe_ratio(1, 4) == Decimal("0.25")
    assert safe_ratio(5, 0) is None
    assert amount_input_text(123456) == "1234,56"
    assert amount_input_text(5) == "0,05"
