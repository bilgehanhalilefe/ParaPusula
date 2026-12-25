"""Yedek alma, geri yükleme ve dışa aktarma."""

import json
from typing import Any

from fastapi import APIRouter, Request, Response

from parapusula.exceptions import StorageError, ValidationError
from parapusula.services.container import ServiceContainer
from parapusula.storage.serialization import parse_app_data, serialize_app_data
from server.context import LedgerDep

router = APIRouter()


def _attachment(content: bytes, name: str, media_type: str) -> Response:
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/backup")
def download_backup(ledger: LedgerDep) -> Response:
    """Defterin tamamı. Masaüstü sürümünün yedek dosyasıyla aynı biçimdedir."""

    def action(services: ServiceContainer) -> tuple[str, str]:
        return services.today().isoformat(), serialize_app_data(services.repo.get_data())

    day, text = ledger.run(action)
    return _attachment(text.encode(), f"parapusula-yedek-{day}.json", "application/json")


@router.put("/backup")
async def restore_backup(request: Request, ledger: LedgerDep) -> dict[str, Any]:
    """Yedeği geri yükler; önceki defterin yerini alır (o günkü hâli ayrıca saklanır)."""
    raw = await request.body()
    try:
        text = raw.decode("utf-8-sig")
        json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValidationError("Bu dosya bir ParaPusula yedeği değil.") from exc

    def action(services: ServiceContainer) -> int:
        try:
            data = parse_app_data(text)
        except StorageError as exc:
            raise ValidationError(exc.user_message) from exc
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValidationError("Yedek dosyası eksik ya da bozuk.") from exc
        services.repo.replace_data(data)
        return len(data.transactions)

    return {"transactions": ledger.run(action)}


@router.get("/transactions.csv")
def download_csv(ledger: LedgerDep) -> Response:
    """Bütün işlemler (Excel'de açılır)."""

    def action(services: ServiceContainer) -> tuple[str, bytes]:
        items = services.transactions.list_transactions()
        return services.today().isoformat(), services.transactions.export_csv(items)

    day, content = ledger.run(action)
    return _attachment(content, f"parapusula-islemler-{day}.csv", "text/csv")
