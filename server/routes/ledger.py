"""Özet ve işlemler."""

from typing import Any

from fastapi import APIRouter, Query

from parapusula.enums import TransactionKind, TransactionSource
from parapusula.exceptions import NotFoundError, ValidationError
from parapusula.models import Transaction
from parapusula.services.container import ServiceContainer
from parapusula.services.notices import Notice, NoticeKind, budget_notices
from parapusula.utils.dates import month_key
from parapusula.utils.text import contains_normalized
from server.context import LedgerDep, ServicesDep, UserDep
from server.schemas import NewTransaction, TransactionBody
from server.views import categories_view, month_transactions, overview, transaction_view

router = APIRouter()
SEARCH_LIMIT = 200


def notice_view(notice: Notice) -> dict[str, str]:
    """Kayıttan hemen sonra ekranda gösterilecek uyarı."""
    return {"title": notice.title, "body": notice.body, "target": notice.target}


@router.get("/overview")
def get_overview(ledger: LedgerDep, user: UserDep, services: ServicesDep) -> dict[str, Any]:
    """Özet ekranı."""
    return {**ledger.run(overview), "unread": services.push.unread_count(user.id)}


@router.get("/categories")
def get_categories(ledger: LedgerDep) -> dict[str, Any]:
    """Kategoriler."""
    return {"items": ledger.run(categories_view)}


@router.get("/transactions")
def get_transactions(
    ledger: LedgerDep, month: str | None = Query(default=None, max_length=7)
) -> dict[str, Any]:
    """Bir ayın işlemleri (ay verilmezse bu ay)."""
    return ledger.run(lambda s: month_transactions(s, month or month_key(s.today())))


@router.get("/transactions/search")
def search_transactions(
    ledger: LedgerDep, q: str = Query(min_length=2, max_length=80)
) -> dict[str, Any]:
    """Bütün aylarda açıklama ve kategori adında arama."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        names = {key: item.name for key, item in services.categories.category_map().items()}
        found = [
            tx
            for tx in services.transactions.list_transactions()
            if contains_normalized(f"{tx.description} {names[tx.category_id]}", q)
        ]
        return {
            "count": len(found),
            "expense": sum(tx.amount for tx in found if tx.kind is TransactionKind.EXPENSE),
            "items": [transaction_view(tx) for tx in found[:SEARCH_LIMIT]],
        }

    return ledger.run(action)


@router.post("/transactions", status_code=201)
def add_transaction(
    body: NewTransaction, ledger: LedgerDep, user: UserDep, services: ServicesDep
) -> dict[str, Any]:
    """İşlem ekler; limit aşıldıysa haber verir.

    Aynı kimlikle ikinci kez gelen istek yeni kayıt açmaz, var olanı döndürür.
    """
    if body.source not in {TransactionSource.MANUAL, TransactionSource.RECEIPT}:
        raise ValidationError("İşlemin kaynağı geçersiz.")

    def action(container: ServiceContainer) -> tuple[Transaction, list[Notice]]:
        try:
            return container.transactions.get(body.id), []
        except NotFoundError:
            pass
        category = container.categories.get(body.category_id)
        if category.archived:
            raise ValidationError(f"'{category.name}' kategorisi arşivlenmiş.")
        tx = Transaction(
            id=body.id,
            kind=body.kind,
            amount=body.amount,
            date=body.date,
            category_id=body.category_id,
            description=body.description,
            payment_method=body.payment_method,
            source=body.source,
        )
        container.transactions.add_many([tx])
        if body.remember_shop:
            _remember(container, body.remember_shop, body.category_id)
        return tx, _limit_notices(container, tx)

    tx, found = ledger.run(action)
    fresh = services.push.deliver(user.id, found) if NoticeKind.BUDGET in user.kinds else []
    return {"item": transaction_view(tx), "notices": [notice_view(notice) for notice in fresh]}


def _limit_notices(container: ServiceContainer, tx: Transaction) -> list[Notice]:
    """Bu harcamanın kategorisiyle ilgili limit uyarısı (varsa).

    Diğer kategorilerin durumu bu kayıtla değişmedi; onları sabahki denetim bildirir.
    """
    this_month = month_key(tx.date) == month_key(container.today())
    if tx.kind is not TransactionKind.EXPENSE or not this_month:
        return []
    return [notice for notice in budget_notices(container) if notice.category_id == tx.category_id]


def _remember(container: ServiceContainer, shop: str, category_id: str) -> None:
    """Mağazanın kategorisini öğrenir; sonraki fişlerde kendiliğinden seçilir."""
    try:
        container.rules.add(shop, category_id, priority=30)
    except ValidationError:
        return  # Aynı kural zaten var.


@router.put("/transactions/{transaction_id}")
def update_transaction(
    transaction_id: str, body: TransactionBody, ledger: LedgerDep
) -> dict[str, Any]:
    """İşlemi değiştirir."""
    tx = ledger.run(
        lambda s: s.transactions.update(
            transaction_id,
            kind=body.kind,
            amount=body.amount,
            day=body.date,
            category_id=body.category_id,
            description=body.description,
            payment_method=body.payment_method,
        )
    )
    return {"item": transaction_view(tx), "notices": []}


@router.delete("/transactions/{transaction_id}")
def delete_transaction(transaction_id: str, ledger: LedgerDep) -> dict[str, Any]:
    """İşlemi siler; "geri al" için silinen kaydın tamamını döndürür."""

    def action(container: ServiceContainer) -> dict[str, Any]:
        tx = container.transactions.get(transaction_id)
        container.transactions.delete(transaction_id)
        return tx.to_dict()

    return {"deleted": ledger.run(action)}


@router.post("/transactions/restore")
def restore_transaction(body: dict[str, Any], ledger: LedgerDep) -> dict[str, Any]:
    """Az önce silinen işlemi kaynağı ve ekstre bağlantısıyla birlikte geri koyar."""

    def action(container: ServiceContainer) -> Transaction:
        try:
            tx = Transaction.from_dict(body)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValidationError("Geri alınacak kayıt eksik.") from exc
        try:
            return container.transactions.get(tx.id)
        except NotFoundError:
            container.transactions.add_many([tx])
            return tx

    return {"item": transaction_view(ledger.run(action))}
