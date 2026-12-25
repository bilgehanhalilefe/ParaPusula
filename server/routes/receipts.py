"""Fiş okuma. Fotoğraf buraya gelmez; telefonda okunan metin gelir."""

from typing import Any

from fastapi import APIRouter, Query

from parapusula.receipts import ReceiptService, TextBox
from parapusula.services.container import ServiceContainer
from parapusula.utils.dates import parse_iso_date
from server.context import LedgerDep
from server.schemas import ReceiptText
from server.views import receipt_view, transaction_view

router = APIRouter()


@router.post("/receipts/read")
def read_receipt(body: ReceiptText, ledger: LedgerDep) -> dict[str, Any]:
    """Metin parçalarından tutar, tarih, mağaza ve kategori çıkarır. Hiçbir şey kaydetmez."""
    boxes = [TextBox(index=index, **dict(line)) for index, line in enumerate(body.lines)]

    def action(services: ServiceContainer) -> dict[str, Any]:
        receipts = ReceiptService(services.repo, services.clock)
        reading = receipts.read(boxes, body.codes)
        day = reading.day or services.today()
        similar = receipts.find_similar(reading.total, day) if reading.total else None
        return receipt_view(reading, similar)

    return ledger.run(action)


@router.get("/receipts/similar")
def similar_expense(amount: int, date: str, ledger: LedgerDep) -> dict[str, Any]:
    """Kullanıcı tutarı ya da tarihi düzeltince benzer kayda yeniden bakar."""
    day = parse_iso_date(date)
    found = ledger.run(lambda s: ReceiptService(s.repo, s.clock).find_similar(amount, day))
    return {"similar": transaction_view(found) if found else None}


@router.get("/categories/guess")
def guess_category(
    ledger: LedgerDep, q: str = Query(min_length=2, max_length=80)
) -> dict[str, Any]:
    """Elle yazılan açıklamadan kategori önerir; emin değilse boş döner."""
    found = ledger.run(lambda s: ReceiptService(s.repo, s.clock).guess_category(q))
    return {"category_id": found}
