"""Olağandışı harcama tespiti (düzenli işlemler hariç).

İşlem düzeyi — robust z-skoru:
    z = 0,6745 × (x − medyan) / MAD,   MAD = medyan(|xᵢ − medyan|)
    z > 3,5 ise olağandışı. Geçmiş, işlemden önceki son 6 ayın aynı
    kategorideki harcamalarıdır; en az 8 geçmiş işlem yoksa değerlendirme
    yapılmaz. MAD = 0 ise (geçmişin yarısından fazlası aynı tutar) IQR
    yöntemine geçilir: x > Q3 + 1,5 × IQR ise olağandışı.
    Ayrıca pratik anlamlılık şartı aranır: x ≥ 1,5 × medyan. Küçük
    örneklemde (8-10 işlem) MAD tesadüfen küçük çıkabilir ve robust z-skoru
    289 ₺ yerine 384 ₺ gibi önemsiz bir farkı da "anlamlı" bulabilir.

Kategori-ay düzeyi:
    Bir kategorinin aylık toplamı, en az 4 aylık geçmişin ortalamasından
    2 standart sapma yukarıdaysa işaretlenir.

Neden normal z-skoru değil? Harcama verisi sağa çarpıktır (çok sayıda küçük,
az sayıda büyük harcama). Ortalama ve standart sapma tam da yakalamak
istediğimiz aykırı değerlerden etkilenir; medyan ve MAD etkilenmez.
"""

import bisect
import statistics
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pandas as pd

from parapusula.config import (
    ANOMALY_LOOKBACK_MONTHS,
    ANOMALY_MIN_RATIO_TO_MEDIAN,
    ANOMALY_MIN_SAMPLES,
    IQR_MULTIPLIER,
    MONTHLY_ANOMALY_LOOKBACK_MONTHS,
    MONTHLY_ANOMALY_MIN_MONTHS,
    MONTHLY_ANOMALY_STD_MULTIPLIER,
    ROBUST_Z_CONSTANT,
    ROBUST_Z_THRESHOLD,
)
from parapusula.services.frames import expenses
from parapusula.utils.dates import add_months, shift_date_by_months

METHOD_ROBUST_Z = "robust_z"
METHOD_IQR = "iqr"


@dataclass(frozen=True)
class OutlierCheck:
    """Tek bir değerin geçmişe göre değerlendirmesi."""

    is_outlier: bool
    method: str
    score: Decimal | None
    threshold: Decimal
    median: Decimal


@dataclass(frozen=True)
class TransactionAnomaly:
    """Olağandışı bulunan bir işlem."""

    transaction_id: str
    category_id: str
    date: date
    amount: int
    description: str
    check: OutlierCheck


@dataclass(frozen=True)
class MonthlyAnomaly:
    """Aylık toplamı olağandışı yüksek bulunan bir kategori."""

    category_id: str
    month: str
    total: int
    mean: Decimal
    std: Decimal

    @property
    def threshold(self) -> Decimal:
        """Ortalama + 2 × standart sapma."""
        return self.mean + MONTHLY_ANOMALY_STD_MULTIPLIER * self.std


def check_outlier(value: int, history: list[int]) -> OutlierCheck | None:
    """Değeri geçmişe göre değerlendirir; geçmiş yetersizse ``None`` döner.

    Olağandışı sayılması için hem istatistiksel şart (robust z > 3,5 ya da
    IQR üst sınırı) hem de pratik anlamlılık şartı (değer ≥ 1,5 × medyan)
    sağlanmalıdır.
    """
    if len(history) < ANOMALY_MIN_SAMPLES:
        return None
    values = [Decimal(item) for item in history]
    median = statistics.median(values)
    mad = statistics.median([abs(item - median) for item in values])
    x = Decimal(value)
    meaningful = x >= ANOMALY_MIN_RATIO_TO_MEDIAN * median
    if mad > 0:
        score = ROBUST_Z_CONSTANT * (x - median) / mad
        return OutlierCheck(
            score > ROBUST_Z_THRESHOLD and meaningful,
            METHOD_ROBUST_Z,
            score,
            ROBUST_Z_THRESHOLD,
            median,
        )
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
    threshold = q3 + IQR_MULTIPLIER * (q3 - q1)
    return OutlierCheck(x > threshold and meaningful, METHOD_IQR, None, threshold, median)


def _variable_expenses(frame: pd.DataFrame) -> pd.DataFrame:
    selected = expenses(frame)
    return selected[~selected["is_recurring"]].sort_values("date")


def detect_transaction_anomalies(
    frame: pd.DataFrame, start: date, end: date
) -> list[TransactionAnomaly]:
    """``start``-``end`` arasındaki olağandışı işlemleri bulur (büyükten küçüğe)."""
    found: list[TransactionAnomaly] = []
    for category_id, group in _variable_expenses(frame).groupby("category_id"):
        days = [stamp.date() for stamp in group["date"]]
        ordinals = [day.toordinal() for day in days]
        amounts = [int(value) for value in group["amount"]]
        ids = group["id"].tolist()
        descriptions = group["description"].tolist()
        for index, day in enumerate(days):
            if not start <= day <= end:
                continue
            window_start = shift_date_by_months(day, -ANOMALY_LOOKBACK_MONTHS).toordinal()
            lower = bisect.bisect_left(ordinals, window_start)
            upper = bisect.bisect_left(ordinals, day.toordinal())  # yalnızca önceki günler
            check = check_outlier(amounts[index], amounts[lower:upper])
            if check is not None and check.is_outlier:
                found.append(
                    TransactionAnomaly(
                        transaction_id=str(ids[index]),
                        category_id=str(category_id),
                        date=day,
                        amount=amounts[index],
                        description=str(descriptions[index] or ""),
                        check=check,
                    )
                )
    return sorted(found, key=lambda item: item.amount, reverse=True)


def detect_monthly_anomalies(frame: pd.DataFrame, months: list[str]) -> list[MonthlyAnomaly]:
    """Verilen aylarda toplamı olağandışı yüksek olan kategorileri bulur.

    Geçmiş, ilgili aydan önceki en fazla 6 aydır; yalnızca kullanıcının
    veri girmeye başladığı aydan sonraki aylar sayılır, harcama olmayan
    aylar 0 kabul edilir. Standart sapma 0 ise (geçmiş ayların hepsi aynı)
    toplam ortalamadan büyükse işaretlenir; geçmişte hiç harcama yoksa
    işaretlenmez.
    """
    variable = _variable_expenses(frame)
    if variable.empty:
        return []
    first_month = str(frame["month"].min())
    table = variable.pivot_table(
        index="category_id", columns="month", values="amount", aggfunc="sum", fill_value=0
    )
    found: list[MonthlyAnomaly] = []
    for month in months:
        if month not in table.columns:
            continue
        history_months = [
            add_months(month, -offset)
            for offset in range(1, MONTHLY_ANOMALY_LOOKBACK_MONTHS + 1)
            if add_months(month, -offset) >= first_month
        ]
        if len(history_months) < MONTHLY_ANOMALY_MIN_MONTHS:
            continue
        for category_id in table.index:
            current = int(table.at[category_id, month])
            history = [
                Decimal(int(table.at[category_id, m])) if m in table.columns else Decimal(0)
                for m in history_months
            ]
            mean = statistics.mean(history)
            std = statistics.stdev(history)
            if current == 0 or mean == 0:
                continue
            exceeds = current > mean + MONTHLY_ANOMALY_STD_MULTIPLIER * std
            if exceeds:
                found.append(MonthlyAnomaly(str(category_id), month, current, mean, std))
    return found
