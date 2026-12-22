"""İşlemleri Türkçe Excel'in doğru açacağı CSV biçiminde dışa aktarma.

Türkçe Excel ondalık ayırıcı olarak virgül kullandığı için alan ayırıcı ";"
seçilir. Dosya "utf-8-sig" (BOM'lu UTF-8) ile kodlanır; BOM sayesinde Excel
Türkçe karakterleri doğru gösterir.
"""

import csv
import io

from parapusula.models import Category, Transaction
from parapusula.utils.dates import format_date
from parapusula.utils.money import format_amount

EXPORT_HEADERS: tuple[str, ...] = (
    "Tarih",
    "Tür",
    "Kategori",
    "Açıklama",
    "Tutar (TL)",
    "Ödeme yöntemi",
    "Kaynak",
)


def _plain_text(text: str) -> str:
    """Excel'in formül sanacağı metinlerin başına kesme işareti koyar ("=1+1" → "'=1+1")."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def transactions_to_csv(transactions: list[Transaction], categories: dict[str, Category]) -> bytes:
    """İşlemleri ";" ayırıcılı, utf-8-sig kodlu CSV baytlarına çevirir."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(EXPORT_HEADERS)
    for tx in transactions:
        category = categories.get(tx.category_id)
        writer.writerow(
            [
                format_date(tx.date),
                tx.kind.label,
                _plain_text(category.name if category else tx.category_id),
                _plain_text(tx.description),
                format_amount(tx.amount, symbol=False).replace(".", ""),
                tx.payment_method.label,
                tx.source.label,
            ]
        )
    return buffer.getvalue().encode("utf-8-sig")
