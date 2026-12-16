"""inflation modülü testleri: reel değer, eksik TÜFE ayları ve TÜFE içe aktarma."""

from decimal import Decimal

import pytest

from parapusula.app_data import CpiData
from parapusula.exceptions import DataImportError, ValidationError
from parapusula.services.inflation import (
    InflationService,
    build_real_series,
    default_base_month,
    describe_real_change,
    parse_cpi_month,
    parse_cpi_value,
    real_amount,
    real_change,
)
from parapusula.storage.memory_repository import MemoryRepository

CPI = CpiData(
    source="Test",
    values={"2026-04": Decimal("100"), "2026-05": Decimal("110"), "2026-06": Decimal("121")},
)


def test_real_amount_formula() -> None:
    # Nisan'daki 1.000 ₺, Haziran fiyatlarıyla 1.210 ₺ eder.
    assert real_amount(100000, "2026-04", "2026-06", CPI.values) == 121000
    assert real_amount(121000, "2026-06", "2026-06", CPI.values) == 121000
    assert real_amount(100000, "2026-03", "2026-06", CPI.values) is None
    assert default_base_month(CPI) == "2026-06"
    assert default_base_month(CpiData()) is None


def test_series_skips_months_without_cpi() -> None:
    series = build_real_series({"2026-03": 50000, "2026-04": 100000, "2026-06": 121000}, CPI)
    assert series.base_month == "2026-06"
    assert series.missing_months == ["2026-03"]
    assert [p.real for p in series.points] == [None, 121000, 121000]

    change = real_change(series)
    assert change is not None
    assert change.first_month == "2026-04"
    assert change.nominal_change == Decimal("0.21")
    assert change.real_change == 0
    text = describe_real_change(change)
    assert "nominalde %21,0 arttı" in text
    assert "reelde değişmedi" in text


def test_real_change_with_custom_base_and_decrease() -> None:
    series = build_real_series({"2026-04": 100000, "2026-06": 110000}, CPI, base_month="2026-04")
    change = real_change(series)
    assert change is not None
    assert change.real_change is not None
    assert change.real_change < 0
    assert "reelde %9,1 azaldı" in describe_real_change(change)
    assert real_change(build_real_series({"2026-04": 1}, CPI)) is None
    no_cpi = build_real_series({"2026-04": 1, "2026-05": 2}, CpiData())
    assert no_cpi.base_month is None
    assert no_cpi.missing_months == ["2026-04", "2026-05"]


def test_describe_handles_missing_ratio() -> None:
    series = build_real_series({"2026-04": 0, "2026-05": 100}, CPI)
    change = real_change(series)
    assert change is not None
    assert "hesaplanamadı" in describe_real_change(change)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("2026-01", "2026-01"), ("2026/1", "2026-01"), ("01.2026", "2026-01"), ("12/2026", "2026-12")],
)
def test_parse_cpi_month(text: str, expected: str) -> None:
    assert parse_cpi_month(text) == expected


def test_parse_cpi_month_and_value_errors() -> None:
    with pytest.raises(ValidationError):
        parse_cpi_month("Ocak")
    assert parse_cpi_value("3.012,45") == Decimal("3012.45")
    assert parse_cpi_value("105.5") == Decimal("105.5")
    with pytest.raises(ValidationError):
        parse_cpi_value("abc")
    with pytest.raises(ValidationError):
        parse_cpi_value("0")


def test_service_set_values_and_import_csv() -> None:
    repo = MemoryRepository(
        cpi=CpiData(source="Örnek", is_sample=True, values={"2020-01": Decimal(1)})
    )
    service = InflationService(repo)
    assert service.get_cpi().is_sample

    raw = "Ay;Endeks\n2026-01;3.000,50\n02.2026;3.100,00\n".encode("cp1254")
    assert service.import_csv(raw) == 2
    cpi = repo.load_cpi()
    assert not cpi.is_sample
    assert set(cpi.values) == {"2026-01", "2026-02"}  # örnek değerler atıldı

    assert service.import_csv(b"ay,endeks\n2026-03,3200\n") == 1
    assert len(service.get_cpi().values) == 3  # gerçek değerler korunur

    with pytest.raises(ValidationError):
        service.set_values({"2026-13": Decimal(1)})


@pytest.mark.parametrize(
    "raw",
    [
        b"tarih;deger\n2026-01;100\n",
        b"ay;endeks\n2026-01;abc\n",
        b"ay;endeks\n",
        b"ay;endeks\n2026-01\n",
    ],
)
def test_import_csv_errors(raw: bytes) -> None:
    with pytest.raises(DataImportError):
        InflationService(MemoryRepository()).import_csv(raw)
