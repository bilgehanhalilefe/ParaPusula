"""İşlem listesini pandas DataFrame'e çeviren yardımcılar.

Tutarlar DataFrame içinde de ``int64`` kuruş olarak tutulur; TL'ye çevirme
yalnızca gösterim anında yapılır.
"""

from collections.abc import Iterable
from datetime import date

import pandas as pd

from parapusula.config import ONE_OFF_DAYS, ONE_OFF_MIN_OTHERS
from parapusula.enums import TransactionKind
from parapusula.models import Transaction
from parapusula.utils.dates import month_key

FRAME_COLUMNS: tuple[str, ...] = (
    "id",
    "kind",
    "amount",
    "date",
    "month",
    "category_id",
    "description",
    "payment_method",
    "source",
    "recurring_rule_id",
    "is_recurring",
)


def transactions_to_frame(transactions: Iterable[Transaction]) -> pd.DataFrame:
    """İşlemleri analiz için DataFrame'e çevirir.

    Sütunlar: id, kind, amount (int64 kuruş), date (datetime64), month
    ("YYYY-MM"), category_id, description, payment_method, source,
    recurring_rule_id, is_recurring (düzenli kuraldan mı geldi).
    """
    rows = [
        {
            "id": tx.id,
            "kind": tx.kind.value,
            "amount": tx.amount,
            "date": pd.Timestamp(tx.date),
            "month": month_key(tx.date),
            "category_id": tx.category_id,
            "description": tx.description,
            "payment_method": tx.payment_method.value,
            "source": tx.source.value,
            "recurring_rule_id": tx.recurring_rule_id,
            "is_recurring": tx.recurring_rule_id is not None,
        }
        for tx in transactions
    ]
    frame = pd.DataFrame(rows, columns=list(FRAME_COLUMNS))
    frame["amount"] = frame["amount"].astype("int64")
    frame["date"] = pd.to_datetime(frame["date"])
    frame["is_recurring"] = frame["is_recurring"].astype(bool)
    return frame


def expenses(frame: pd.DataFrame) -> pd.DataFrame:
    """Yalnızca gider satırlarını verir."""
    return frame[frame["kind"] == TransactionKind.EXPENSE.value]


def incomes(frame: pd.DataFrame) -> pd.DataFrame:
    """Yalnızca gelir satırlarını verir."""
    return frame[frame["kind"] == TransactionKind.INCOME.value]


def in_month(frame: pd.DataFrame, month: str) -> pd.DataFrame:
    """Verilen aya ait satırları verir."""
    return frame[frame["month"] == month]


def in_range(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """İki tarih (dahil) arasındaki satırları verir."""
    mask = (frame["date"] >= pd.Timestamp(start)) & (frame["date"] <= pd.Timestamp(end))
    return frame[mask]


def total(frame: pd.DataFrame) -> int:
    """Tutar sütununun toplamını Python ``int`` olarak verir."""
    return int(frame["amount"].sum()) if not frame.empty else 0


def one_off_mask(frame: pd.DataFrame, days: int) -> pd.Series:
    """Tek seferlik büyük harcamaları işaretler (``frame`` yalnızca değişken giderler).

    Bir işlem, kendisi dışındaki harcamaların ``ONE_OFF_DAYS`` günlük
    toplamından büyükse tek seferliktir. En büyükten başlanır ve bulunan her
    işlem ortalamadan çıkarılır; böylece iki büyük harcama birbirini gizlemez.
    Karşılaştıracak yeterli işlem yoksa hiçbir şey işaretlenmez.
    """
    mask = pd.Series(False, index=frame.index)
    ordered = frame["amount"].sort_values(ascending=False)
    rest, others = int(ordered.sum()), len(ordered)
    for index, amount in ordered.items():
        rest -= int(amount)
        others -= 1
        if others < ONE_OFF_MIN_OTHERS or int(amount) * days <= ONE_OFF_DAYS * rest:
            break
        mask.at[index] = True
    return mask
