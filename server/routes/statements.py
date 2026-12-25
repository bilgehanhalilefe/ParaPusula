"""Banka ekstresi yükleme: önizleme ve onay."""

from dataclasses import replace
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Request

from parapusula.exceptions import ValidationError
from parapusula.services.container import ServiceContainer
from parapusula.services.importer import PreviewRow
from parapusula.services.statement_reader import (
    read_statement,
    suggest_date_format,
    suggest_mapping,
)
from server.context import LedgerDep
from server.schemas import StatementBody
from server.views import preview_view

router = APIRouter()


@router.post("/statements/preview")
async def preview(request: Request, ledger: LedgerDep) -> dict[str, Any]:
    """CSV ya da Excel ekstreyi okur; hiçbir şey kaydetmez."""
    raw = await request.body()
    if not raw:
        raise ValidationError("Dosya boş.")
    name = unquote(request.headers.get("x-file-name", "ekstre.csv"))[:200]

    def action(services: ServiceContainer) -> dict[str, Any]:
        statement = read_statement(raw, name)
        mapping = suggest_mapping(statement.columns)
        if mapping is None:
            raise ValidationError(
                "Ekstrede tarih, açıklama ve tutar sütunları bulunamadı. Bankanın CSV ya da "
                "Excel dosyasını olduğu gibi seç."
            )
        date_format = suggest_date_format(statement, mapping.date_column)
        mapping = replace(mapping, date_format=date_format)
        rows = services.importer.preview(statement, mapping)
        return {"rows": [preview_view(row) for row in rows]}

    return ledger.run(action)


@router.post("/statements", status_code=201)
def commit(body: StatementBody, ledger: LedgerDep) -> dict[str, int]:
    """Önizlemede seçilen satırları ekler."""
    rows = [
        PreviewRow(
            row_number=row.row_number,
            date=row.date,
            description=row.description,
            amount=row.amount,
            kind=row.kind,
            category_id=row.category_id,
            rule_id=None,
            import_hash=row.import_hash,
            is_duplicate=False,
            matched_id=row.matched_id,
            selected=row.selected,
        )
        for row in body.rows
    ]
    result = ledger.run(lambda services: services.importer.commit(rows))
    return {"added": result.added, "duplicates": result.duplicates, "matched": result.matched}
