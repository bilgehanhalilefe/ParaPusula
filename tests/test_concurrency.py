"""Birden çok sekme ve başarısız kayıt: hiçbir işlem sessizce kaybolmamalı ya da yazılmamalı."""

from datetime import date
from pathlib import Path

import pytest

from parapusula.enums import TransactionKind
from parapusula.exceptions import StorageError
from parapusula.services.container import ServiceContainer, build_services
from parapusula.storage.json_repository import CONFLICT_MESSAGE, JsonRepository
from parapusula.storage.memory_repository import MemoryRepository
from tests.conftest import FIXED_TODAY


def _session(path: Path) -> ServiceContainer:
    services = build_services(JsonRepository(data_file=path), clock=lambda: FIXED_TODAY)
    services.repo.get_data()
    return services


def _add(services: ServiceContainer, description: str) -> None:
    services.transactions.add(
        kind=TransactionKind.EXPENSE,
        amount=1000,
        day=date(2026, 6, 10),
        category_id="market",
        description=description,
    )


def _descriptions(services: ServiceContainer) -> set[str]:
    return {tx.description for tx in services.transactions.all_transactions()}


def test_refresh_loads_other_sessions_changes(tmp_path: Path) -> None:
    path = tmp_path / "veri.json"
    first, second = _session(path), _session(path)
    _add(first, "birinci sekme")
    assert second.repo.refresh()
    assert not second.repo.refresh()  # değişiklik yoksa yeniden okunmaz
    _add(second, "ikinci sekme")
    assert _descriptions(_session(path)) == {"birinci sekme", "ikinci sekme"}


def test_stale_session_cannot_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "veri.json"
    first, second = _session(path), _session(path)
    _add(first, "birinci sekme")
    with pytest.raises(StorageError) as error:
        _add(second, "ikinci sekme")
    assert error.value.user_message == CONFLICT_MESSAGE
    assert _descriptions(second) == {"birinci sekme"}  # güncel veri yüklendi
    _add(second, "ikinci sekme")
    assert _descriptions(_session(path)) == {"birinci sekme", "ikinci sekme"}


def test_failed_save_is_rolled_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    services = _session(tmp_path / "veri.json")
    _add(services, "kayıtlı")

    def fail(*_args: object) -> None:
        raise StorageError("Disk dolu.")

    with monkeypatch.context() as patch:
        patch.setattr(services.repo, "_write_file", fail)
        with pytest.raises(StorageError):
            _add(services, "kaydedilemeyen")
    assert _descriptions(services) == {"kayıtlı"}
    _add(services, "sonraki")
    assert _descriptions(services) == {"kayıtlı", "sonraki"}


def test_memory_repository_rolls_back_too(
    memory_repo: MemoryRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    services = build_services(memory_repo, clock=lambda: FIXED_TODAY)
    before = len(services.transactions.all_transactions())

    def fail(_data: object) -> None:
        raise StorageError("Hata.")

    monkeypatch.setattr(memory_repo, "_write", fail)
    with pytest.raises(StorageError):
        _add(services, "x")
    assert len(services.transactions.all_transactions()) == before


def test_locked_file_is_not_treated_as_corrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "veri.json"
    _add(_session(path), "değerli kayıt")
    content = path.read_text(encoding="utf-8")

    def locked(*_args: object, **_kwargs: object) -> str:
        raise PermissionError("kilitli")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", locked)
        with pytest.raises(StorageError):
            JsonRepository(data_file=path).get_data()
    assert path.read_text(encoding="utf-8") == content
    assert not list(tmp_path.glob("*.bozuk-*"))
