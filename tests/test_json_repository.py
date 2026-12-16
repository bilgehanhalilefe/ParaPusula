"""JsonRepository testleri: kaydet-yükle, Türkçe karakterler, atomik yazma,
yedek döndürme, bozuk dosyada kurtarma ve göç zinciri."""

import json
import os
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from parapusula.app_data import AppData, CpiData
from parapusula.config import SCHEMA_VERSION
from parapusula.defaults import default_app_data
from parapusula.exceptions import StorageError, ValidationError
from parapusula.storage.json_repository import JsonRepository, atomic_write_text
from parapusula.storage.memory_repository import MemoryRepository
from parapusula.storage.migrations import migrate
from parapusula.storage.serialization import parse_app_data, serialize_app_data
from tests.conftest import make_tx


def _repo(tmp_path: Path, keep: int = 10) -> JsonRepository:
    return JsonRepository(
        data_file=tmp_path / "parapusula.json",
        keep_backups=keep,
        sample_cpi_file=tmp_path / "yok.json",
    )


def test_creates_file_with_defaults_when_missing(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    data = repo.get_data()
    assert repo.data_file.exists()
    assert len(data.categories) == 18
    raw = json.loads(repo.data_file.read_text(encoding="utf-8"))
    assert raw["schema_version"] == SCHEMA_VERSION


def test_save_load_roundtrip_preserves_turkish_characters(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    data = repo.get_data()
    data.transactions.append(make_tx(45050, date(2026, 5, 14), description="Şık çağlayan ÖĞÜ İı"))
    repo.save()

    text = repo.data_file.read_text(encoding="utf-8")
    assert "Şık çağlayan ÖĞÜ İı" in text  # ensure_ascii=False: \u kaçışı yok
    assert "\\u" not in text

    fresh = _repo(tmp_path)
    loaded = fresh.get_data()
    assert loaded.to_dict() == data.to_dict()
    assert loaded.transactions[0].description == "Şık çağlayan ÖĞÜ İı"


def test_failed_write_keeps_old_file_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    repo.get_data()
    original = repo.data_file.read_text(encoding="utf-8")

    def broken_replace(src: object, dst: object) -> None:
        raise OSError("disk dolu")

    monkeypatch.setattr(os, "replace", broken_replace)
    repo.get_data().transactions.append(make_tx(100, date(2026, 5, 1)))
    with pytest.raises(StorageError):
        repo.save()

    assert repo.data_file.read_text(encoding="utf-8") == original
    leftovers = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []


def test_atomic_write_cleans_temp_on_unexpected_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "x.json"
    target.write_text("eski", encoding="utf-8")

    def interrupted(fd: int) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "fsync", interrupted)
    with pytest.raises(KeyboardInterrupt):
        atomic_write_text(target, "yeni")
    assert target.read_text(encoding="utf-8") == "eski"
    assert [p.name for p in tmp_path.iterdir()] == ["x.json"]


def test_backups_are_created_and_rotated(tmp_path: Path) -> None:
    repo = _repo(tmp_path, keep=3)
    repo.get_data()
    for index in range(5):
        repo.get_data().transactions.append(make_tx(100 + index, date(2026, 5, 1)))
        repo.save()
    backups = repo.list_backups()
    assert len(backups) == 3
    assert backups[0].created_at >= backups[-1].created_at
    # En yeni yedek, son kayıttan hemen önceki hâli (4 işlem) içerir.
    newest = parse_app_data((repo.backup_dir / backups[0].name).read_text(encoding="utf-8"))
    assert len(newest.transactions) == 4


def test_corrupt_file_recovers_from_latest_valid_backup(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.get_data().transactions.append(make_tx(111, date(2026, 5, 1)))
    repo.save()
    repo.get_data().transactions.append(make_tx(222, date(2026, 5, 2)))
    repo.save()  # yedekte 1 işlemli hâl var

    repo.data_file.write_text("{ bozuk json", encoding="utf-8")
    # En yeni yedeği de bozarak "en son GEÇERLİ yedek" kuralını sına.
    backups = repo.list_backups()
    (repo.backup_dir / backups[0].name).write_text("[]", encoding="utf-8")

    fresh = _repo(tmp_path)
    data = fresh.get_data()
    assert fresh.recovered_from_backup
    assert fresh.warnings and "yedek" in fresh.warnings[0]
    assert [tx.amount for tx in data.transactions] == []  # ikinci yedek: boş hâl
    corrupt_copies = list(tmp_path.glob("parapusula.bozuk-*.json"))
    assert len(corrupt_copies) == 1
    assert corrupt_copies[0].read_text(encoding="utf-8") == "{ bozuk json"


def test_invalid_data_without_backup_starts_fresh_but_keeps_file(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    payload = default_app_data().to_dict()
    payload["transactions"] = [{"id": "1", "kind": "expense", "amount": -5}]
    repo.data_file.write_text(json.dumps(payload), encoding="utf-8")

    data = repo.get_data()
    assert data.transactions == []
    assert not repo.recovered_from_backup
    assert "geçerli bir yedek bulunamadı" in repo.warnings[0]
    assert len(list(tmp_path.glob("parapusula.bozuk-*.json"))) == 1


def test_restore_backup(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.get_data()
    repo.get_data().transactions.append(make_tx(100, date(2026, 5, 1)))
    repo.save()
    first_backup = repo.list_backups()[0].name  # boş hâl

    restored = repo.restore_backup(first_backup)
    assert restored.transactions == []
    assert _repo(tmp_path).get_data().transactions == []
    with pytest.raises(StorageError):
        repo.restore_backup("../parapusula.json")
    with pytest.raises(StorageError):
        repo.restore_backup("parapusula-20000101-000000-000000.json")


def test_replace_data_validates_before_writing(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.get_data()
    before = repo.data_file.read_text(encoding="utf-8")
    bad = default_app_data()
    bad.transactions.append(make_tx(100, date(2026, 1, 1), category_id="yok"))
    with pytest.raises(ValidationError):
        repo.replace_data(bad)
    assert repo.data_file.read_text(encoding="utf-8") == before


def test_cpi_load_save_and_sample_fallback(tmp_path: Path) -> None:
    sample = tmp_path / "tufe_ornek.json"
    sample.write_text(
        json.dumps({"source": "Örnek", "is_sample": True, "values": {"2026-01": 100}}),
        encoding="utf-8",
    )
    repo = JsonRepository(data_file=tmp_path / "parapusula.json", sample_cpi_file=sample)
    cpi = repo.load_cpi()
    assert cpi.is_sample
    assert cpi.values == {"2026-01": Decimal("100")}

    repo.save_cpi(CpiData(source="TÜİK", is_sample=False, values={"2026-02": Decimal("101.5")}))
    loaded = repo.load_cpi()
    assert not loaded.is_sample
    assert loaded.values["2026-02"] == Decimal("101.5")

    repo.cpi_file.write_text("bozuk", encoding="utf-8")
    assert repo.load_cpi().is_sample
    assert any("TÜFE" in warning for warning in repo.warnings)


def test_sample_cpi_missing_or_broken(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    assert repo.load_cpi().values == {}
    broken = tmp_path / "bozuk.json"
    broken.write_text("{", encoding="utf-8")
    repo.sample_cpi_file = broken
    assert repo.load_sample_cpi().is_sample


def test_migration_from_v0(tmp_path: Path) -> None:
    legacy = {"transactions": [], "settings": {"currency": "TRY"}}
    upgraded = migrate(legacy)
    assert upgraded["schema_version"] == SCHEMA_VERSION
    assert len(upgraded["categories"]) == 18
    assert upgraded["categorization_rules"] == []
    assert "schema_version" not in legacy  # girdi değiştirilmez

    repo = _repo(tmp_path)
    repo.data_file.write_text(json.dumps(legacy), encoding="utf-8")
    assert len(repo.get_data().categories) == 18


def test_migration_chain_runs_steps_in_order() -> None:
    calls: list[int] = []

    def step(version: int) -> Callable[[dict], dict]:
        def upgrade(raw: dict) -> dict:
            calls.append(version)
            return {**raw, "schema_version": version + 1}

        return upgrade

    result = migrate({"schema_version": 1}, target_version=3, migrations={1: step(1), 2: step(2)})
    assert calls == [1, 2]
    assert result["schema_version"] == 3


def test_migration_errors() -> None:
    with pytest.raises(StorageError, match="daha yeni"):
        migrate({"schema_version": SCHEMA_VERSION + 1})
    with pytest.raises(StorageError):
        migrate({"schema_version": "bir"})
    with pytest.raises(StorageError):
        migrate([])  # type: ignore[arg-type]
    with pytest.raises(StorageError, match="adımı bulunamadı"):
        migrate({"schema_version": 1}, target_version=2, migrations={})
    with pytest.raises(StorageError, match="doğru güncellemedi"):
        migrate({"schema_version": 1}, target_version=2, migrations={1: lambda raw: raw})


def test_parse_app_data_reports_json_position() -> None:
    with pytest.raises(StorageError, match="satır"):
        parse_app_data("{\n  bozuk")


def test_serialization_roundtrip(small_data: AppData) -> None:
    assert parse_app_data(serialize_app_data(small_data)).to_dict() == small_data.to_dict()


def test_memory_repository_records_saves(small_data: AppData) -> None:
    repo = MemoryRepository(small_data)
    assert repo.list_backups() == []
    assert repo.create_backup() is None
    with pytest.raises(StorageError):
        repo.restore_backup("x")
    repo.save()
    assert repo.save_count == 1
    assert repo.saved_snapshot is not None
    assert len(repo.saved_snapshot["transactions"]) == len(small_data.transactions)
    assert repo.reload() is small_data
