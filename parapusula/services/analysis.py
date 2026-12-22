"""Temel analizler: aylık özet, değişim, kategori tabloları, haftanın günleri ve ısı haritası.

Bütün fonksiyonlar saf fonksiyondur: DataFrame alır, sonuç döndürür, hiçbir
şeyi değiştirmez. Formüller ve örnekler ``docs/algoritmalar.md`` dosyasındadır.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import pairwise

import pandas as pd

from parapusula.config import AVERAGE_INCOME_MONTHS
from parapusula.enums import TransactionKind
from parapusula.services.frames import expenses, in_month, in_range, incomes, one_off_mask, total
from parapusula.utils.dates import WEEKEND_DAYS, add_months, count_weekdays, iter_days, week_start
from parapusula.utils.money import round_to_kurus, safe_ratio


# ---------------------------------------------------------------------------
# Aylık özet ve değişim
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MonthlySummary:
    """Bir ayın gelir, gider, net ve tasarruf oranı.

    Formül: net = gelir − gider; tasarruf oranı = net / gelir
    (gelir 0 ise hesaplanamaz → ``None``).
    """

    month: str
    income: int
    expense: int

    @property
    def net(self) -> int:
        """Gelir − gider (kuruş)."""
        return self.income - self.expense

    @property
    def savings_rate(self) -> Decimal | None:
        """Net / gelir; gelir yoksa ``None``."""
        return safe_ratio(self.net, self.income)


@dataclass(frozen=True)
class Change:
    """İki dönem arasındaki değişim.

    Formül: (bu ay − geçen ay) / geçen ay. Geçen ay 0 ve bu ay 0'dan büyükse
    oran hesaplanamaz, ``is_new`` doğrudur ("yeni" etiketi).
    """

    current: int
    previous: int
    ratio: Decimal | None
    is_new: bool

    @property
    def difference(self) -> int:
        """Bu ay − geçen ay."""
        return self.current - self.previous


def compute_change(current: int, previous: int) -> Change:
    """İki değer arasındaki yüzde değişimi hesaplar."""
    if previous == 0:
        if current == 0:
            return Change(current, previous, Decimal(0), is_new=False)
        return Change(current, previous, None, is_new=True)
    return Change(current, previous, Decimal(current - previous) / Decimal(previous), False)


def monthly_summary(
    frame: pd.DataFrame, month: str, until_day: int | None = None
) -> MonthlySummary:
    """Verilen ayın özetini hesaplar.

    Args:
        frame: İşlem tablosu.
        month: Ay ("YYYY-MM").
        until_day: Verilirse yalnızca ayın ilk ``until_day`` günü sayılır. Yarım
            kalan bu ayı geçen ayın aynı dönemiyle karşılaştırmak için kullanılır.
    """
    month_frame = in_month(frame, month)
    if until_day is not None:
        month_frame = month_frame[month_frame["date"].dt.day <= until_day]
    return MonthlySummary(
        month=month,
        income=total(incomes(month_frame)),
        expense=total(expenses(month_frame)),
    )


def monthly_summaries(frame: pd.DataFrame, months: list[str]) -> list[MonthlySummary]:
    """Birden çok ayın özetini sırayla verir."""
    return [monthly_summary(frame, month) for month in months]


def months_with_data(frame: pd.DataFrame) -> list[str]:
    """İşlemi olan ayları eskiden yeniye sıralı verir."""
    return sorted(frame["month"].unique().tolist()) if not frame.empty else []


def average_monthly_income(
    frame: pd.DataFrame, reference_month: str, months: int = AVERAGE_INCOME_MONTHS
) -> int:
    """Referans aydan önceki ``months`` ayın ortalama gelirini verir (kuruş).

    İçinde bulunulan ay henüz bitmediği için hesaba katılmaz. Yalnızca gelir
    girilmiş aylar ortalamaya girer (uygulamayı yeni kullanmaya başlayan
    birinin boş ayları ortalamayı düşürmesin). Önceki aylarda hiç gelir yoksa
    referans ayın geliri kullanılır.
    """
    totals = [
        monthly_summary(frame, add_months(reference_month, -offset)).income
        for offset in range(1, months + 1)
    ]
    with_income = [value for value in totals if value > 0]
    if not with_income:
        return monthly_summary(frame, reference_month).income
    return round_to_kurus(Decimal(sum(with_income)) / len(with_income))


# ---------------------------------------------------------------------------
# Kategori analizleri
# ---------------------------------------------------------------------------
def category_totals(
    frame: pd.DataFrame,
    month: str,
    kind: TransactionKind = TransactionKind.EXPENSE,
    *,
    until_day: int | None = None,
) -> dict[str, int]:
    """Ayın kategori bazlı toplamlarını verir.

    Args:
        frame: İşlem DataFrame'i.
        month: Ay anahtarı.
        kind: Gelir ya da gider.
        until_day: Verilirse yalnızca ayın ilk ``until_day`` günü hesaba katılır
            (yarım ayı geçen ayın aynı dönemiyle karşılaştırmak için).
    """
    month_frame = in_month(frame, month)
    month_frame = month_frame[month_frame["kind"] == kind.value]
    if until_day is not None:
        month_frame = month_frame[month_frame["date"].dt.day <= until_day]
    grouped = month_frame.groupby("category_id")["amount"].sum()
    return {str(key): int(value) for key, value in grouped.items()}


def category_month_table(
    frame: pd.DataFrame, months: list[str], kind: TransactionKind = TransactionKind.EXPENSE
) -> pd.DataFrame:
    """Kategori × ay tablosu (satır: kategori, sütun: ay, değer: kuruş int64)."""
    selected = frame[(frame["kind"] == kind.value) & (frame["month"].isin(months))]
    table = selected.pivot_table(
        index="category_id", columns="month", values="amount", aggfunc="sum", fill_value=0
    )
    table = table.reindex(columns=months, fill_value=0).astype("int64")
    table.columns.name = None
    table.index.name = "category_id"
    return table


def category_change_table(table: pd.DataFrame) -> pd.DataFrame:
    """Kategori × ay tablosundan geçen aya göre yüzde değişim tablosu üretir.

    Değerler ``Decimal`` oran ya da ``None`` (geçen ay 0 ise) olur; ilk ay
    için karşılaştırma yapılamayacağı için o sütun yoktur.
    """
    months = list(table.columns)
    result = pd.DataFrame(index=table.index, columns=months[1:], dtype=object)
    for previous, current in pairwise(months):
        for category_id in table.index:
            change = compute_change(
                int(table.at[category_id, current]), int(table.at[category_id, previous])
            )
            result.at[category_id, current] = change.ratio
    return result


# ---------------------------------------------------------------------------
# Haftanın günleri ve ısı haritası
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class WeekdayStat:
    """Haftanın bir günü için toplam harcama ve o günden kaç tane olduğu."""

    weekday: int
    total: int
    day_count: int

    @property
    def average(self) -> Decimal | None:
        """Ortalama günlük harcama = toplam / gün sayısı (işlem sayısı değil)."""
        return safe_ratio(self.total, self.day_count)


def _variable_expenses(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Düzenli işlemler hariç, tarih aralığındaki giderler.

    Kira ve abonelik gibi düzenli ödemeler belirli bir güne denk geldiği için
    günlük harcama örüntülerini çarpıtır; bu yüzden bu analizlerde dışarıda kalır.
    """
    selected = expenses(in_range(frame, start, end))
    return selected[~selected["is_recurring"]]


def weekday_averages(frame: pd.DataFrame, start: date, end: date) -> list[WeekdayStat]:
    """Haftanın her günü için ortalama günlük harcamayı hesaplar.

    Bölen, dönemde o günden kaç tane olduğudur. Örneğin 4 pazartesi olan bir
    ayda pazartesi günleri toplam 400 ₺ harcandıysa ortalama 100 ₺'dir. Tek
    seferlik büyük harcamalar katılmaz: bir kez yapılan telefon tamiri o günü
    "pahalı gün" yapmaz.
    """
    selected = _variable_expenses(frame, start, end)
    selected = selected[~one_off_mask(selected, (end - start).days + 1)]
    sums = selected.groupby(selected["date"].dt.day_of_week)["amount"].sum()
    counts = count_weekdays(start, end)
    return [
        WeekdayStat(weekday=day, total=int(sums.get(day, 0)), day_count=counts[day])
        for day in range(7)
    ]


def weekend_ratio(stats: list[WeekdayStat]) -> Decimal | None:
    """Hafta sonu ortalama günlük harcamasının hafta içine oranı.

    Hafta içi ortalaması 0 ise ya da gün sayısı yoksa ``None`` döner.
    """
    weekend_total = sum(s.total for s in stats if s.weekday in WEEKEND_DAYS)
    weekend_days = sum(s.day_count for s in stats if s.weekday in WEEKEND_DAYS)
    weekday_total = sum(s.total for s in stats if s.weekday not in WEEKEND_DAYS)
    weekday_days = sum(s.day_count for s in stats if s.weekday not in WEEKEND_DAYS)
    weekend_avg = safe_ratio(weekend_total, weekend_days)
    weekday_avg = safe_ratio(weekday_total, weekday_days)
    if weekend_avg is None or not weekday_avg:
        return None
    return weekend_avg / weekday_avg


def daily_heatmap(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Günlük harcama ısı haritası verisi.

    Satırlar haftanın günleri (0 = Pazartesi), sütunlar haftaların pazartesi
    tarihleri; değerler o günün toplam harcaması (kuruş). Dönem dışında kalan
    hücreler boştur (``<NA>``).
    """
    selected = _variable_expenses(frame, start, end)
    daily = selected.groupby(selected["date"].dt.date)["amount"].sum()
    weeks = sorted({week_start(day) for day in iter_days(start, end)})
    heatmap = pd.DataFrame(index=range(7), columns=weeks, dtype="Int64")
    for day in iter_days(start, end):
        heatmap.at[day.weekday(), week_start(day)] = int(daily.get(day, 0))
    return heatmap


def top_expenses(frame: pd.DataFrame, start: date, end: date, count: int = 10) -> pd.DataFrame:
    """Dönemin en büyük ``count`` harcamasını büyükten küçüğe verir."""
    selected = expenses(in_range(frame, start, end))
    return selected.sort_values(["amount", "date"], ascending=[False, False]).head(count)
