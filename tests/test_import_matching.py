"""Ekstre ile düzenli/elle kayıtların çift sayılmaması ve farklı ekstre biçimleri."""

import io
from datetime import date

import pytest
from openpyxl import Workbook

from parapusula.enums import Frequency, TransactionKind
from parapusula.services.container import ServiceContainer, build_services
from parapusula.services.importer import PreviewRow
from parapusula.services.statement_reader import (
    DateFormat,
    parse_statement_date,
    read_statement,
    suggest_mapping,
)
from parapusula.storage.memory_repository import MemoryRepository
from tests.conftest import FIXED_TODAY


@pytest.fixture
def services(empty_repo: MemoryRepository) -> ServiceContainer:
    return build_services(empty_repo, clock=lambda: FIXED_TODAY)


def _preview(services: ServiceContainer, text: str) -> list[PreviewRow]:
    statement = read_statement(text.encode(), "ekstre.csv")
    mapping = suggest_mapping(statement.columns)
    assert mapping is not None
    return services.importer.preview(statement, mapping)


def _add_dorm_rule(services: ServiceContainer) -> str:
    rule = services.recurring.add(
        name="Yurt",
        kind=TransactionKind.EXPENSE,
        amount=300000,
        category_id="kira_yurt",
        frequency=Frequency.MONTHLY,
        day=1,
        start_date=date(2026, 6, 1),
    )
    return rule.id


DORM = "Tarih;Açıklama;Tutar\n02.06.2026;YURT ODEMESI;-3000,00\n"


def test_recurring_payment_is_not_imported_twice(services: ServiceContainer) -> None:
    _add_dorm_rule(services)
    services.recurring.generate_due()
    rows = _preview(services, DORM)
    assert rows[0].matched_name == "Yurt"
    assert not rows[0].will_import
    result = services.importer.commit(rows)
    assert (result.added, result.matched) == (0, 1)
    assert len(services.transactions.all_transactions()) == 1
    # Aynı ekstre yeniden yüklenince satır artık doğrudan mükerrerdir.
    assert _preview(services, DORM)[0].is_duplicate


def test_user_can_still_import_a_matched_row(services: ServiceContainer) -> None:
    _add_dorm_rule(services)
    services.recurring.generate_due()
    row = services.importer.with_selection(_preview(services, DORM)[0], True)
    assert services.importer.commit([row]).added == 1


def test_imported_payment_is_linked_instead_of_generated(services: ServiceContainer) -> None:
    services.importer.commit(_preview(services, DORM))
    rule_id = _add_dorm_rule(services)
    assert services.recurring.generate_due() == []
    (tx,) = services.transactions.all_transactions()
    assert tx.recurring_rule_id == rule_id
    assert services.recurring.generate_due() == []


def test_manual_match_is_one_to_one(services: ServiceContainer) -> None:
    services.transactions.add(
        kind=TransactionKind.EXPENSE, amount=2700, day=date(2026, 6, 5), category_id="ulasim"
    )
    text = "Tarih;Açıklama;Tutar\n05.06.2026;OTOBUS;-27,00\n05.06.2026;OTOBUS;-27,00\n"
    assert [row.will_import for row in _preview(services, text)] == [False, True]


def test_different_amount_or_far_date_does_not_match(services: ServiceContainer) -> None:
    _add_dorm_rule(services)
    services.recurring.generate_due()
    text = "Tarih;Açıklama;Tutar\n02.06.2026;A;-3000,01\n12.06.2026;B;-3000,00\n"
    assert all(row.will_import for row in _preview(services, text))


PREAMBLE = "Hesap Sahibi;AYŞE\nIBAN;TR00\nDönem;01.06.2026 - 20.06.2026\n"


@pytest.mark.parametrize(
    "text",
    [
        PREAMBLE + "Tarih;Açıklama;Tutar;Bakiye\n03.06.2026;MIGROS;-100,00;5,00\n",
        "Tarih\tAçıklama\tTutar\n03.06.2026\tMIGROS\t-100,00\n",
        "Tarih|Açıklama|Tutar\n03.06.2026|MIGROS|-100,00\n",
        "Tarih;Açıklama;Tutar\n03.06.2026 14:30;MIGROS;-100,00\n",
    ],
    ids=["ön bilgi", "sekme", "dikey çizgi", "saatli tarih"],
)
def test_statement_variants(services: ServiceContainer, text: str) -> None:
    (row,) = _preview(services, text)
    assert (row.date, row.amount, row.error) == (date(2026, 6, 3), 10000, None)


def test_row_numbers_count_skipped_lines() -> None:
    text = PREAMBLE + "Tarih;Açıklama;Tutar\n03.06.2026;MIGROS;-100,00\n"
    assert read_statement(text.encode(), "a.csv").first_row_number == 5


def test_xlsx_preamble_is_skipped() -> None:
    workbook = Workbook()
    for row in (
        ["Müşteri", "Ayşe"],
        ["Tarih", "Açıklama", "Borç", "Alacak"],
        ["03.06.2026", "X", 5],
    ):
        workbook.active.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    statement = read_statement(buffer.getvalue(), "a.xlsx")
    assert statement.columns == ["Tarih", "Açıklama", "Borç", "Alacak"]


@pytest.mark.parametrize("text", ["2026-06-01T14:30:05", "01.06.2026 14:30", "01.06.2026-09.15.00"])
def test_time_part_is_ignored(text: str) -> None:
    assert parse_statement_date(text, DateFormat.DMY_DOT) == date(2026, 6, 1)


def test_paused_rule_does_not_backfill(services: ServiceContainer) -> None:
    rule_id = _add_dorm_rule(services)
    services.recurring.update(rule_id, active=False)
    services.recurring.generate_due()
    services.recurring.update(rule_id, active=True)
    assert services.recurring.generate_due() == []
    created = services.recurring.generate_due(date(2026, 7, 2))
    assert [tx.date for tx in created] == [date(2026, 7, 1)]
