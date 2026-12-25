"""Analiz, öneriler ve aylık rapor."""

from typing import Any

from fastapi import APIRouter, Query, Response

from parapusula.utils.dates import month_key, parse_month_key
from server.context import LedgerDep
from server.views import analysis, insight_view

router = APIRouter()
Month = Query(default=None, max_length=7)


@router.get("/analysis")
def get_analysis(ledger: LedgerDep, month: str | None = Month) -> dict[str, Any]:
    """Analiz ekranı."""
    return ledger.run(lambda s: analysis(s, month or month_key(s.today())))


@router.get("/insights")
def get_insights(ledger: LedgerDep, month: str | None = Month) -> dict[str, Any]:
    """Ayın bütün önerileri ve uyarıları."""

    def action(services: Any) -> dict[str, Any]:
        chosen = month or month_key(services.today())
        parse_month_key(chosen)
        found = services.insights(chosen) if services.has_transactions() else []
        return {"month": chosen, "items": [insight_view(insight) for insight in found]}

    return ledger.run(action)


@router.get("/report")
def get_report(ledger: LedgerDep, month: str | None = Month) -> Response:
    """Ayın PDF raporu."""

    def action(services: Any) -> tuple[str, bytes]:
        chosen = month or month_key(services.today())
        parse_month_key(chosen)
        return chosen, services.monthly_report(chosen)

    chosen, content = ledger.run(action)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="parapusula-{chosen}.pdf"'},
    )
