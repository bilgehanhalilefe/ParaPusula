"""Limitler, düzenli ödemeler, hedefler ve kategoriler."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Query

from parapusula.services.container import ServiceContainer
from parapusula.utils.dates import month_key
from server.context import LedgerDep
from server.schemas import (
    CategoryBody,
    CategoryChange,
    ContributionBody,
    GoalBody,
    LimitsBody,
    RuleBody,
)
from server.views import categories_view, limit_suggestion, plan

router = APIRouter()


@router.get("/plan")
def get_plan(ledger: LedgerDep) -> dict[str, Any]:
    """Plan ekranı."""
    return ledger.run(plan)


@router.get("/plan/suggestion")
def get_suggestion(ledger: LedgerDep, cut: int = Query(default=0, ge=0, le=50)) -> dict[str, Any]:
    """Son üç aydan önerilen limitler; ``cut`` kısılacak yüzdedir."""
    return ledger.run(lambda s: limit_suggestion(s, Decimal(cut) / 100))


@router.put("/plan/limits")
def set_limits(body: LimitsBody, ledger: LedgerDep) -> dict[str, Any]:
    """Bu ayın limitlerini değiştirir."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.budgets.set_limits(month_key(services.today()), dict(body.limits))
        return plan(services)

    return ledger.run(action)


# ----------------------------------------------------------------------
# Düzenli ödemeler
# ----------------------------------------------------------------------
@router.post("/recurring", status_code=201)
def add_rule(body: RuleBody, ledger: LedgerDep) -> dict[str, Any]:
    """Düzenli ödeme ya da gelir ekler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.recurring.add(**dict(body))
        services.recurring.generate_due()
        return plan(services)

    return ledger.run(action)


@router.put("/recurring/{rule_id}")
def update_rule(rule_id: str, body: RuleBody, ledger: LedgerDep) -> dict[str, Any]:
    """Kuralı değiştirir; durdurulan kural yeni kayıt üretmez."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.recurring.update(rule_id, **dict(body))
        services.recurring.generate_due()
        return plan(services)

    return ledger.run(action)


@router.delete("/recurring/{rule_id}")
def delete_rule(rule_id: str, ledger: LedgerDep) -> dict[str, Any]:
    """Kuralı siler; geçmişte oluşturduğu işlemler kalır."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.recurring.delete(rule_id)
        return plan(services)

    return ledger.run(action)


# ----------------------------------------------------------------------
# Hedefler
# ----------------------------------------------------------------------
@router.post("/goals", status_code=201)
def add_goal(body: GoalBody, ledger: LedgerDep) -> dict[str, Any]:
    """Tasarruf hedefi ekler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.goals.add(body.name, body.target_amount, body.target_date)
        return plan(services)

    return ledger.run(action)


@router.put("/goals/{goal_id}")
def update_goal(goal_id: str, body: GoalBody, ledger: LedgerDep) -> dict[str, Any]:
    """Hedefi değiştirir."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.goals.update(goal_id, body.name, body.target_amount, body.target_date)
        return plan(services)

    return ledger.run(action)


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: str, ledger: LedgerDep) -> dict[str, Any]:
    """Hedefi siler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.goals.delete(goal_id)
        return plan(services)

    return ledger.run(action)


@router.post("/goals/{goal_id}/contributions", status_code=201)
def add_contribution(goal_id: str, body: ContributionBody, ledger: LedgerDep) -> dict[str, Any]:
    """Hedefe para ekler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.goals.add_contribution(goal_id, body.amount, body.date)
        return plan(services)

    return ledger.run(action)


@router.delete("/goals/{goal_id}/contributions/{position}")
def remove_contribution(goal_id: str, position: int, ledger: LedgerDep) -> dict[str, Any]:
    """Yanlış girilen katkıyı siler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.goals.remove_contribution(goal_id, position)
        return plan(services)

    return ledger.run(action)


# ----------------------------------------------------------------------
# Kategoriler
# ----------------------------------------------------------------------
@router.post("/categories", status_code=201)
def add_category(body: CategoryBody, ledger: LedgerDep) -> dict[str, Any]:
    """Kategori ekler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        category = services.categories.add(body.name, body.kind, body.color, body.icon)
        return {"id": category.id, "items": categories_view(services)}

    return ledger.run(action)


@router.put("/categories/{category_id}")
def update_category(category_id: str, body: CategoryChange, ledger: LedgerDep) -> dict[str, Any]:
    """Kategoriyi yeniden adlandırır, rengini değiştirir ya da arşivler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.categories.update(
            category_id, name=body.name, color=body.color, icon=body.icon, kind=body.kind
        )
        services.categories.set_archived(category_id, body.archived)
        return {"id": category_id, "items": categories_view(services)}

    return ledger.run(action)


@router.delete("/categories/{category_id}")
def delete_category(category_id: str, ledger: LedgerDep) -> dict[str, Any]:
    """Hiç kullanılmamış kategoriyi siler."""

    def action(services: ServiceContainer) -> dict[str, Any]:
        services.categories.delete(category_id)
        return {"id": category_id, "items": categories_view(services)}

    return ledger.run(action)
