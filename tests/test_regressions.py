"""Denetimde bulunan hataların geri gelmediğini gösteren testler."""

import csv
import io
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from parapusula.enums import Frequency, TransactionKind
from parapusula.exceptions import DataImportError, NewerSchemaError, NotFoundError, ValidationError
from parapusula.insights.rules.goals import GoalStatusRule
from parapusula.models import Goal, GoalContribution, Transaction
from parapusula.services.analysis import weekday_averages
from parapusula.services.container import build_services
from parapusula.services.forecast import next_month_forecast
from parapusula.services.frames import transactions_to_frame
from parapusula.services.goal_service import GoalStatus, compute_progress
from parapusula.services.statement_reader import DateFormat, read_statement, suggest_date_format
from parapusula.storage.json_repository import JsonRepository
from parapusula.storage.memory_repository import MemoryRepository
from parapusula.utils.money import parse_amount
from tests.conftest import FIXED_TODAY, make_tx
from tests.insight_support import ctx, run


# --- depolama --------------------------------------------------------------
def test_clock_moved_back_does_not_discard_data(tmp_path: Path) -> None:
    path = tmp_path / "veri.json"
    repo = JsonRepository(data_file=path)
    repo.get_data().transactions.append(make_tx(1000, date.today()))
    repo.save()
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["transactions"][0]["date"] = (date.today() + timedelta(days=1)).isoformat()
    path.write_text(json.dumps(raw), encoding="utf-8")

    reopened = JsonRepository(data_file=path)
    assert len(reopened.get_data().transactions) == 1
    assert not reopened.warnings


def test_future_dates_are_still_rejected_on_entry() -> None:
    tomorrow = date.today() + timedelta(days=1)
    with pytest.raises(ValidationError, match="ileri"):
        Transaction(TransactionKind.EXPENSE, 100, tomorrow, "market")
    with pytest.raises(ValidationError, match="ileri"):
        GoalContribution(tomorrow, 100)


def test_newer_schema_file_is_left_untouched(tmp_path: Path) -> None:
    path = tmp_path / "veri.json"
    JsonRepository(data_file=path).get_data()
    content = path.read_text(encoding="utf-8").replace('"schema_version": 1', '"schema_version": 9')
    path.write_text(content, encoding="utf-8")
    with pytest.raises(NewerSchemaError):
        JsonRepository(data_file=path).get_data()
    assert path.read_text(encoding="utf-8") == content


# --- hedefler --------------------------------------------------------------
def test_tiny_contribution_does_not_overflow_the_calendar() -> None:
    goal = Goal("Laptop", 4_500_000, date(2027, 6, 30), [GoalContribution(date(2026, 6, 1), 100)])
    progress = compute_progress(goal, FIXED_TODAY)
    assert progress.estimated_completion is None
    assert progress.recent_monthly_rate > 0


def test_overdue_goal_is_reported_as_such() -> None:
    goal = Goal("Tatil", 100000, date(2026, 5, 1))
    progress = compute_progress(goal, FIXED_TODAY)
    assert progress.is_overdue
    assert progress.status is GoalStatus.BEHIND
    (insight,) = run(GoalStatusRule, ctx(goals=[goal], month="2026-06"))
    assert "01.05.2026 geçti" in insight.message
    assert not compute_progress(Goal("x", 1, FIXED_TODAY), FIXED_TODAY).is_overdue


def test_remove_contribution(empty_repo: MemoryRepository) -> None:
    services = build_services(empty_repo, clock=lambda: FIXED_TODAY)
    goal = services.goals.add("Laptop", 100000, date(2026, 12, 31))
    services.goals.add_contribution(goal.id, 500, date(2026, 6, 1))
    services.goals.add_contribution(goal.id, 700, date(2026, 6, 2))
    services.goals.remove_contribution(goal.id, 0)
    assert [c.amount for c in services.goals.get(goal.id).contributions] == [700]
    with pytest.raises(NotFoundError):
        services.goals.remove_contribution(goal.id, 5)


# --- tek seferlik harcamalar ------------------------------------------------
def test_one_off_does_not_distort_next_month_or_weekdays() -> None:
    days = [date(2026, 4, 1) + timedelta(days=offset) for offset in range(61)]
    usual = [make_tx(10000, day) for day in days]
    repair = make_tx(1_250_000, date(2026, 5, 4), "teknoloji")  # Pazartesi
    with_repair = transactions_to_frame([*usual, repair])
    without = transactions_to_frame(usual)
    assert (
        next_month_forecast(with_repair, [], "2026-06").total
        == next_month_forecast(without, [], "2026-06").total
    )
    start, end = days[0], days[-1]
    assert weekday_averages(with_repair, start, end) == weekday_averages(without, start, end)


# --- ekstre ----------------------------------------------------------------
def test_duplicate_column_names_are_numbered() -> None:
    raw = "Tarih;Açıklama;Tutar;Tutar;\n01.06.2026;A;-1,00;5,00;x\n".encode()
    assert read_statement(raw, "a.csv").columns == [
        "Tarih",
        "Açıklama",
        "Tutar",
        "Tutar (2)",
        "Sütun 5",
    ]


def test_utf16_statement() -> None:
    raw = "Tarih\tAçıklama\tTutar\n01.06.2026\tŞOK\t-1,00\n".encode("utf-16")
    assert read_statement(raw, "a.csv").rows == [["01.06.2026", "ŞOK", "-1,00"]]


def test_unreadable_csv_gives_a_friendly_error() -> None:
    raw = ('Tarih;Aciklama;Tutar\n01.06.2026;"' + "x" * 200_000 + '";-1,00\n').encode()
    with pytest.raises(DataImportError):
        read_statement(raw, "a.csv")


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        ("01/06/2026", DateFormat.DMY_SLASH),
        ("2026-06-01", DateFormat.ISO),
        ("01.06.2026 10:15", DateFormat.DMY_DOT),
        ("bozuk", DateFormat.DMY_DOT),
    ],
)
def test_date_format_is_suggested_from_the_data(cell: str, expected: DateFormat) -> None:
    statement = read_statement(f"Tarih;Açıklama;Tutar\n{cell};A;-1,00\n".encode(), "a.csv")
    assert suggest_date_format(statement, "Tarih") is expected


@pytest.mark.parametrize("text", ["(100,00)", "−100,00", "–100,00", "100,00-"])
def test_alternative_negative_notations(text: str) -> None:
    assert parse_amount(text, allow_negative=True) == -10000


def test_non_ascii_digits_are_rejected() -> None:
    with pytest.raises(ValidationError):
        parse_amount("٣")


# --- dışa aktarma ------------------------------------------------------------
def test_csv_export_neutralizes_formulas(memory_repo: MemoryRepository) -> None:
    services = build_services(memory_repo, clock=lambda: FIXED_TODAY)
    tx = make_tx(100, date(2026, 6, 1), description='=HYPERLINK("x")')
    text = services.transactions.export_csv([tx]).decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert rows[1][3] == '\'=HYPERLINK("x")'


# --- yanlış yazılmış yıl -----------------------------------------------------
def test_mistyped_year_does_not_flood_the_ledger(memory_repo: MemoryRepository) -> None:
    services = build_services(memory_repo, clock=lambda: FIXED_TODAY)
    rule = {
        "name": "Harçlık",
        "kind": TransactionKind.EXPENSE,
        "amount": 100,
        "category_id": "market",
        "frequency": Frequency.WEEKLY,
        "day": 1,
    }
    with pytest.raises(ValidationError, match="5 yıl"):
        services.recurring.add(**rule, start_date=date(206, 1, 1))
    assert memory_repo.get_data().recurring_rules == []
    added = services.recurring.add(**rule, start_date=FIXED_TODAY)
    with pytest.raises(ValidationError, match="5 yıl"):
        services.recurring.update(added.id, start_date=date(1926, 1, 1))
    entry = {"kind": TransactionKind.EXPENSE, "amount": 100, "category_id": "market"}
    with pytest.raises(ValidationError, match="2000"):
        services.transactions.add(**entry, day=date(206, 6, 1))
