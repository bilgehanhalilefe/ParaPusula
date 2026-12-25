"""e-Arşiv fatura karekodunu okuma.

Gelir İdaresi'nin karekod kılavuzuna göre kodun içinde JSON vardır; ödenecek
tutar ``odenecek``, belge tarihi ``tarih`` alanındadır. Karekoddan gelen değer
harf tanımaya dayanmadığı için kesindir.
"""

import json
import re
from dataclasses import dataclass
from datetime import date

from parapusula.exceptions import ValidationError
from parapusula.receipts.tokens import dates_in
from parapusula.utils.money import parse_amount


@dataclass(frozen=True)
class InvoiceCode:
    """Karekoddan okunan fatura bilgisi."""

    total: int
    day: date | None


def _amount(value: object) -> int | None:
    """Karekoddaki tutarı kuruşa çevirir: "1000.00", 1000.5 ya da "1.000,00"."""
    text = f"{value:.2f}" if isinstance(value, float) else str(value).strip()
    # Kılavuzdaki biçimde nokta her zaman ondalıktır; "1.000" binlik sanılmasın.
    if re.fullmatch(r"\d+\.\d+", text):
        whole, fraction = text.split(".")
        text = f"{whole},{(fraction + '00')[:2]}"
    try:
        amount = parse_amount(text)
    except ValidationError:
        return None
    return amount if amount > 0 else None


def parse_invoice_code(text: str) -> InvoiceCode | None:
    """Karekod metnini çözer; e-Arşiv ya da e-Fatura kodu değilse ``None`` verir."""
    try:
        raw = json.loads(text.strip())
    except (json.JSONDecodeError, RecursionError):
        return None
    if not isinstance(raw, dict):
        return None
    fields = {re.sub(r"\s", "", str(key)).lower(): value for key, value in raw.items()}
    currency = str(fields.get("parabirimi") or "TRY").strip().upper()
    if currency not in {"TRY", "TL"}:
        return None
    for key in ("odenecek", "vergidahil"):
        total = _amount(fields.get(key))
        if total is not None:
            days = dates_in(str(fields.get("tarih") or ""))
            return InvoiceCode(total=total, day=days[0] if days else None)
    return None
