"""Demo verisi testleri: determinizm, senaryolar ve öneri motoru çıktısı."""

import json
import os
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from parapusula.app_data import AppData
from parapusula.config import SAMPLE_CPI_FILE
from parapusula.demo import amounts as amt
from parapusula.demo import build_sample_cpi, generate_demo_data, install_demo_data
from parapusula.enums import Frequency, TransactionSource
from parapusula.exceptions import ValidationError
from parapusula.insights import InsightEngine, build_context
from parapusula.services.anomaly import detect_transaction_anomalies
from parapusula.services.frames import transactions_to_frame
from parapusula.services.goal_service import GoalStatus, compute_progress
from parapusula.services.recurring_service import RecurringService
from parapusula.storage.json_repository import JsonRepository
from parapusula.storage.memory_repository import MemoryRepository
from parapusula.utils.dates import add_months, month_key, month_start
from parapusula.validation import validate_app_data

TODAY = date(2026, 12, 17)
PLANTED = {
    amt.ELECTRONICS_ANOMALY[0],
    amt.DINNER_ANOMALY[0],
    amt.CONCERT_OVERSPEND[0],
}


@pytest.fixture(scope="module")
def demo() -> AppData:
    return generate_demo_data(TODAY, months=6, seed=42)


def test_same_seed_gives_same_output(demo: AppData) -> None:
    again = generate_demo_data(TODAY, months=6, seed=42)
    assert again.to_dict() == demo.to_dict()
    other = generate_demo_data(TODAY, months=6, seed=7)
    assert other.to_dict() != demo.to_dict()


def test_demo_is_valid_and_within_period(demo: AppData) -> None:
    validate_app_data(demo)
    start = month_start(add_months(month_key(TODAY), -6))
    assert all(start <= tx.date <= TODAY for tx in demo.transactions)
    assert len(demo.transactions) > 250
    assert len(demo.recurring_rules) == 7
    assert any(rule.frequency is Frequency.WEEKLY for rule in demo.recurring_rules)
    assert len(demo.categorization_rules) > 20
    assert demo.budgets


def test_recurring_generation_after_demo_is_idempotent(demo: AppData) -> None:
    repo = MemoryRepository(generate_demo_data(TODAY, months=6, seed=42))
    assert RecurringService(repo, clock=lambda: TODAY).generate_due() == []
    recurring = [tx for tx in demo.transactions if tx.source is TransactionSource.RECURRING]
    assert recurring


def test_planted_anomalies_are_detected(demo: AppData) -> None:
    frame = transactions_to_frame(demo.transactions)
    start = month_start(add_months(month_key(TODAY), -6))
    found = {item.description for item in detect_transaction_anomalies(frame, start, TODAY)}
    assert found >= PLANTED


def test_goals_cover_both_scenarios(demo: AppData) -> None:
    statuses = {goal.name: compute_progress(goal, TODAY).status for goal in demo.goals}
    assert statuses["Yeni laptop"] is GoalStatus.BEHIND
    assert statuses["Kablosuz kulaklık"] is GoalStatus.ON_TRACK
    headphones = next(goal for goal in demo.goals if goal.name == "Kablosuz kulaklık")
    assert compute_progress(headphones, TODAY).ratio >= Decimal("0.8")


@pytest.mark.parametrize("today", [TODAY, date(2026, 12, 1), date(2026, 11, 28), date(2026, 7, 9)])
def test_engine_produces_at_least_six_distinct_insights(today: date) -> None:
    data = generate_demo_data(today, months=6, seed=42)
    insights = InsightEngine().run(build_context(data, build_sample_cpi(), month_key(today), today))
    distinct_rules = {insight.id.split(":")[0] for insight in insights}
    assert len(distinct_rules) >= 6


def test_month_count_is_validated() -> None:
    with pytest.raises(ValidationError):
        generate_demo_data(TODAY, months=2)
    with pytest.raises(ValidationError):
        generate_demo_data(TODAY, months=25)


def test_sample_cpi_is_artificial_and_matches_file() -> None:
    cpi = build_sample_cpi()
    assert cpi.is_sample
    assert cpi.values["2020-01"] == Decimal(100)
    assert cpi.values["2020-02"] == Decimal(102)
    assert "yapay" in cpi.source
    on_disk = json.loads(SAMPLE_CPI_FILE.read_text(encoding="utf-8"))
    assert on_disk["is_sample"] is True
    assert on_disk == json.loads(json.dumps(cpi.to_dict()))


def test_install_backs_up_existing_data_and_writes_sample_cpi(tmp_path: Path) -> None:
    repo = JsonRepository(data_file=tmp_path / "parapusula.json")
    repo.get_data()  # varsayılan dosya oluşur
    install_demo_data(repo, today=TODAY)
    assert len(repo.list_backups()) == 1
    assert repo.load_cpi().is_sample
    assert len(JsonRepository(data_file=tmp_path / "parapusula.json").get_data().transactions) > 250

    memory = MemoryRepository()
    install_demo_data(memory, today=TODAY, months=3, seed=1)
    assert memory.load_cpi().is_sample


def test_script_runs_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import scripts.generate_demo_data as script

    monkeypatch.setattr(script, "setup_logging", lambda: tmp_path)
    target = tmp_path / "veri.json"
    assert script.main(["--months", "3", "--seed", "5", "--data-file", str(target)]) == 0
    assert target.exists()
    assert script.main(["--months", "3", "--data-file", str(target)]) == 0  # yedek alınır
    assert script.main(["--months", "1", "--data-file", str(target)]) == 1


def test_script_survives_single_byte_console(tmp_path: Path) -> None:
    """Windows'ta çıktı yönlendirilince kodlama cp1254 olur; betik çökmemeli."""
    root = Path(__file__).resolve().parent.parent
    env = {**os.environ, "PYTHONIOENCODING": "cp1254", "PARAPUSULA_LOG_DIR": str(tmp_path)}
    target = tmp_path / "veri.json"
    for _ in range(2):  # ikinci çalıştırma yedek mesajını da basar
        result = subprocess.run(
            [
                sys.executable,
                str(root / "scripts" / "generate_demo_data.py"),
                "--months",
                "3",
                "--data-file",
                str(target),
            ],
            capture_output=True,
            env=env,
            cwd=root,
            check=False,
        )
        assert result.returncode == 0, result.stderr.decode("cp1254", errors="replace")
        assert "Demo verisi hazır" in result.stdout.decode("cp1254")
    assert "yedeklendi" in result.stdout.decode("cp1254")
