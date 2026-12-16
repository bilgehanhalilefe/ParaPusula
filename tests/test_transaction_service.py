"""TransactionService ve filtre testleri."""

import csv
import io
from datetime import date

import pytest

from parapusula.enums import PaymentMethod, TransactionKind, TransactionSource
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.services.transaction_filter import TransactionFilter
from parapusula.services.transaction_service import TransactionService
from parapusula.storage.memory_repository import MemoryRepository
from tests.conftest import make_tx


def _add(service: TransactionService, **overrides: object) -> object:
    values: dict[str, object] = {
        "kind": TransactionKind.EXPENSE,
        "amount": 45050,
        "day": date(2026, 6, 14),
        "category_id": "market",
        "description": "Haftalık alışveriş",
        "payment_method": PaymentMethod.CASH,
    }
    values.update(overrides)
    return service.add(**values)  # type: ignore[arg-type]


def test_add_saves_and_validates(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    tx = _add(service)
    assert memory_repo.save_count == 1
    assert service.get(tx.id) is tx  # type: ignore[attr-defined]
    assert tx.source is TransactionSource.MANUAL  # type: ignore[attr-defined]

    with pytest.raises(ValidationError, match="bulunamadı"):
        _add(service, category_id="yok")
    with pytest.raises(ValidationError, match="kullanılamaz"):
        _add(service, category_id="burs_kyk")
    with pytest.raises(ValidationError):
        _add(service, amount=0)
    assert memory_repo.save_count == 1  # başarısız denemeler kaydedilmez


def test_add_rejects_archived_category(memory_repo: MemoryRepository) -> None:
    memory_repo.get_data().category_map()["giyim"].archived = True
    with pytest.raises(ValidationError, match="arşiv"):
        _add(TransactionService(memory_repo), category_id="giyim")


def test_update_preserves_identity_and_source(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    original = memory_repo.get_data().transactions[2]
    updated = service.update(
        original.id,
        kind=TransactionKind.EXPENSE,
        amount=99999,
        day=date(2026, 4, 10),
        category_id="yemek_kafe",
        description="Düzeltildi",
        payment_method=PaymentMethod.CREDIT_CARD,
    )
    assert updated.id == original.id
    assert updated.created_at == original.created_at
    assert service.get(original.id).amount == 99999

    # İşlem arşivlenmiş kategorisinde kalabilir ama başka arşivli kategoriye geçemez.
    categories = memory_repo.get_data().category_map()
    categories["yemek_kafe"].archived = True
    categories["giyim"].archived = True
    service.update(
        original.id,
        kind=TransactionKind.EXPENSE,
        amount=1,
        day=date(2026, 4, 10),
        category_id="yemek_kafe",
        description="",
        payment_method=PaymentMethod.CASH,
    )
    with pytest.raises(ValidationError):
        service.update(
            original.id,
            kind=TransactionKind.EXPENSE,
            amount=1,
            day=date(2026, 4, 10),
            category_id="giyim",
            description="",
            payment_method=PaymentMethod.CASH,
        )


def test_delete_and_not_found(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    tx_id = memory_repo.get_data().transactions[0].id
    service.delete(tx_id)
    with pytest.raises(NotFoundError):
        service.get(tx_id)
    with pytest.raises(NotFoundError):
        service.delete(tx_id)


def test_list_is_sorted_and_filterable(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    items = service.list_transactions()
    assert items[0].date >= items[-1].date
    assert len(service.recent(3)) == 3
    assert len(service.all_transactions()) == 12

    june = service.list_transactions(
        TransactionFilter(start_date=date(2026, 6, 1), end_date=date(2026, 6, 30))
    )
    assert {tx.date.month for tx in june} == {6}

    expenses = service.list_transactions(
        TransactionFilter(kinds=frozenset({TransactionKind.EXPENSE}))
    )
    assert all(tx.kind is TransactionKind.EXPENSE for tx in expenses)

    multi = service.list_transactions(
        TransactionFilter(category_ids=frozenset({"market", "yemek_kafe"}))
    )
    assert len(multi) == 5

    ranged = service.list_transactions(TransactionFilter(min_amount=100000, max_amount=150000))
    assert all(100000 <= tx.amount <= 150000 for tx in ranged)

    by_method = service.list_transactions(
        TransactionFilter(payment_methods=frozenset({PaymentMethod.CASH}))
    )
    assert by_method == []


def test_search_is_turkish_insensitive(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    assert len(service.list_transactions(TransactionFilter(search="bim"))) == 1
    assert len(service.list_transactions(TransactionFilter(search="MİGROS"))) == 2
    assert len(service.list_transactions(TransactionFilter(search="harclik"))) == 1


def test_totals(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    totals = service.totals(
        service.list_transactions(TransactionFilter(end_date=date(2026, 4, 30)))
    )
    assert totals.income == 800000
    assert totals.expense == 270000
    assert totals.net == 530000
    assert totals.count == 5


def test_add_many_and_import_hashes(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    assert service.add_many([]) == 0
    assert memory_repo.save_count == 0
    tx = make_tx(100, date(2026, 6, 1))
    tx.import_hash = "abc"
    assert service.add_many([tx]) == 1
    assert service.existing_import_hashes() == {"abc"}
    with pytest.raises(ValidationError):
        service.add_many([make_tx(100, date(2026, 6, 1), category_id="burs_kyk")])


def test_export_csv_for_turkish_excel(memory_repo: MemoryRepository) -> None:
    service = TransactionService(memory_repo)
    content = service.export_csv(service.list_transactions())
    assert content.startswith(b"\xef\xbb\xbf")  # utf-8-sig BOM
    text = content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert rows[0][0] == "Tarih"
    assert rows[0][4] == "Tutar (TL)"
    assert len(rows) == 13
    burs = next(row for row in rows if row[3] == "KYK bursu")
    assert burs[1] == "Gelir"
    assert burs[2] == "Burs/KYK"
    assert burs[4] == "5000,00"
    assert burs[0].count(".") == 2
