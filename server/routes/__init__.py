"""Telefonun kullandığı adresler (``/api/...``)."""

from fastapi import APIRouter

from server.routes import accounts, analysis, data, ledger, notices, plan, receipts, statements

router = APIRouter(prefix="/api")
for module in (accounts, ledger, plan, receipts, analysis, notices, data, statements):
    router.include_router(module.router)
