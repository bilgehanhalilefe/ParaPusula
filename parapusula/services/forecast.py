"""Tahminler: içinde bulunulan ayın sonu ve gelecek ay.

Ay sonu tahmini (yalnızca içinde bulunulan ay için):
    düzenli    = bu ay vadesi gelmiş + gelecek bütün düzenli giderler
    değişken   = bu ay şimdiye kadar yapılan düzenli olmayan giderler
    günlük hız = değişken / geçen gün sayısı
                 (geçen gün < 5 ise son 3 ayın günlük değişken ortalaması)
                 tek seferlik büyük harcamalar (ör. telefon tamiri) toplamda
                 kalır ama hıza katılmaz: her gün tekrarlanmaları beklenmez
    tahmini gider = düzenli + değişken + günlük hız × kalan gün
    tahmini net   = (şimdiye kadarki gelir + vadesi gelecek düzenli gelirler) − tahmini gider

Gelecek ay tahmini: kategori bazlı ağırlıklı hareketli ortalama (son 3 tam
ay, ağırlıklar 0,5 / 0,3 / 0,2; en yeni ay en ağır) + düzenli işlemlerin
kural tutarları.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd

from parapusula.config import (
    FORECAST_FALLBACK_MONTHS,
    FORECAST_MIN_ELAPSED_DAYS,
    NEXT_MONTH_MIN_MONTHS,
    NEXT_MONTH_WEIGHTS,
    ONE_OFF_DAYS,
    ONE_OFF_MIN_OTHERS,
)
from parapusula.enums import TransactionKind
from parapusula.models import RecurringRule
from parapusula.services.frames import expenses, in_month, incomes, total
from parapusula.services.schedule import occurrences
from parapusula.utils.dates import (
    add_months,
    days_in_month,
    month_end,
    month_key,
    month_start,
    parse_month_key,
)
from parapusula.utils.money import round_to_kurus


# ---------------------------------------------------------------------------
# Ay sonu tahmini
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MonthEndForecast:
    """İçinde bulunulan ayın sonu için tahmin (tutarlar kuruş)."""

    month: str
    elapsed_days: int
    remaining_days: int
    recurring_expense: int
    variable_expense: int
    daily_rate: Decimal
    used_fallback: bool
    income_so_far: int
    expected_recurring_income: int
    projected_expense: int
    one_off_expense: int = 0

    @property
    def projected_income(self) -> int:
        """Şimdiye kadarki gelir + vadesi gelecek düzenli gelirler."""
        return self.income_so_far + self.expected_recurring_income

    @property
    def projected_net(self) -> int:
        """Tahmini gelir − tahmini gider (eksi ise açık)."""
        return self.projected_income - self.projected_expense


def _future_recurring(
    rules: list[RecurringRule], kind: TransactionKind, start: date, end: date
) -> int:
    """Aktif kuralların ``start``-``end`` arasında vadesi gelecek toplam tutarı."""
    return sum(
        rule.amount * len(occurrences(rule, start, end))
        for rule in rules
        if rule.active and rule.kind is kind
    )


def _variable(frame: pd.DataFrame) -> pd.DataFrame:
    selected = expenses(frame)
    return selected[~selected["is_recurring"]]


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


def fallback_daily_rate(frame: pd.DataFrame, month: str) -> Decimal | None:
    """Önceki 3 ayın günlük değişken harcama ortalaması (işlemi olan aylar üzerinden).

    Hiç geçmiş veri yoksa ``None`` döner.
    """
    months = [add_months(month, -offset) for offset in range(1, FORECAST_FALLBACK_MONTHS + 1)]
    active = [m for m in months if not in_month(frame, m).empty]
    if not active:
        return None
    days = sum(days_in_month(*parse_month_key(m)) for m in active)
    history = _variable(frame[frame["month"].isin(active)])
    spent = total(history[~one_off_mask(history, days)])
    return Decimal(spent) / Decimal(days)


def month_end_forecast(
    frame: pd.DataFrame, rules: list[RecurringRule], today: date
) -> MonthEndForecast:
    """İçinde bulunulan ay için ay sonu tahminini hesaplar.

    Args:
        frame: Bütün işlemlerin DataFrame'i.
        rules: Düzenli işlem kuralları.
        today: Bugün (ayın kaçıncı günü olduğu buradan alınır).
    """
    month = month_key(today)
    month_frame = in_month(frame, month)
    month_frame = month_frame[month_frame["date"] <= pd.Timestamp(today)]
    elapsed = today.day
    remaining = days_in_month(today.year, today.month) - elapsed
    tomorrow, last_day = today + timedelta(days=1), month_end(month)

    due_recurring = total(expenses(month_frame)[expenses(month_frame)["is_recurring"]])
    recurring = due_recurring + _future_recurring(
        rules, TransactionKind.EXPENSE, tomorrow, last_day
    )
    variable_frame = _variable(month_frame)
    variable = total(variable_frame)
    one_off = _current_one_offs(frame, variable_frame, month, elapsed)

    used_fallback = False
    rate = Decimal(variable - one_off) / Decimal(elapsed)
    if elapsed < FORECAST_MIN_ELAPSED_DAYS:
        history_rate = fallback_daily_rate(frame, month)
        if history_rate is not None:
            rate, used_fallback = history_rate, True

    projected = round_to_kurus(Decimal(recurring + variable) + rate * remaining)
    return MonthEndForecast(
        month=month,
        elapsed_days=elapsed,
        remaining_days=remaining,
        recurring_expense=recurring,
        variable_expense=variable,
        daily_rate=rate,
        used_fallback=used_fallback,
        income_so_far=total(incomes(month_frame)),
        expected_recurring_income=_future_recurring(
            rules, TransactionKind.INCOME, tomorrow, last_day
        ),
        projected_expense=projected,
        one_off_expense=one_off,
    )


def _current_one_offs(
    frame: pd.DataFrame, variable_frame: pd.DataFrame, month: str, elapsed: int
) -> int:
    """Bu ayın tek seferlik harcamalarının toplamı.

    Ay başında bu ayın işlemleri karar vermeye yetmez; bu yüzden önceki
    ayların harcamalarıyla birlikte değerlendirilir.
    """
    months = [add_months(month, -offset) for offset in range(1, FORECAST_FALLBACK_MONTHS + 1)]
    active = [m for m in months if not in_month(frame, m).empty]
    pool = pd.concat([_variable(frame[frame["month"].isin(active)]), variable_frame])
    days = elapsed + sum(days_in_month(*parse_month_key(m)) for m in active)
    mask = one_off_mask(pool, days)
    return total(variable_frame[mask.loc[variable_frame.index]])


def typical_variable_spend(
    frame: pd.DataFrame, current_month: str, months: int = FORECAST_FALLBACK_MONTHS
) -> dict[str, int]:
    """Kategorilerin olağan aylık değişken harcaması (son tam ayların ortalaması).

    Düzenli ödemeler ve tek seferlik büyük harcamalar hariçtir; yani kullanıcının
    gerçekten kısabileceği tutarı gösterir.
    """
    keys = [add_months(current_month, -offset) for offset in range(1, months + 1)]
    active = [m for m in keys if not in_month(frame, m).empty]
    if not active:
        return {}
    history = _variable(frame[frame["month"].isin(active)])
    days = sum(days_in_month(*parse_month_key(m)) for m in active)
    usual = history[~one_off_mask(history, days)]
    grouped = usual.groupby("category_id")["amount"].sum().sort_values(ascending=False)
    return {str(k): round_to_kurus(Decimal(int(v)) / len(active)) for k, v in grouped.items()}


# ---------------------------------------------------------------------------
# Gelecek ay tahmini
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CategoryForecast:
    """Bir kategorinin gelecek ay tahmini (kuruş)."""

    category_id: str
    variable: int
    recurring: int

    @property
    def total(self) -> int:
        """Değişken + düzenli."""
        return self.variable + self.recurring


@dataclass(frozen=True)
class NextMonthForecast:
    """Gelecek ayın kategori bazlı gider tahmini."""

    month: str
    items: list[CategoryForecast]
    months_used: list[str]
    has_enough_data: bool

    @property
    def total(self) -> int:
        """Bütün kategorilerin tahmini toplamı."""
        return sum(item.total for item in self.items)


def next_month_forecast(
    frame: pd.DataFrame, rules: list[RecurringRule], current_month: str
) -> NextMonthForecast:
    """Gelecek ay için kategori bazlı ağırlıklı hareketli ortalama tahmini.

    İçinde bulunulan ay henüz bitmediği için kullanılmaz; son 3 tam ay
    (en yeniden eskiye 0,5 / 0,3 / 0,2 ağırlıkla) kullanılır. Verisi olmayan
    aylar atlanır ve kalan ağırlıklar toplamları 1 olacak şekilde ölçeklenir.
    En az 2 aylık veri yoksa tahmin yapılmaz.
    """
    target = add_months(current_month, 1)
    candidates = [add_months(current_month, -offset) for offset in range(1, 4)]
    weighted = [
        (month, weight)
        for month, weight in zip(candidates, NEXT_MONTH_WEIGHTS, strict=True)
        if not in_month(frame, month).empty
    ]
    used = [month for month, _ in weighted]
    if len(weighted) < NEXT_MONTH_MIN_MONTHS:
        return NextMonthForecast(target, [], used, has_enough_data=False)

    weight_sum = sum((weight for _, weight in weighted), start=Decimal(0))
    variable_totals: dict[str, Decimal] = {}
    for month, weight in weighted:
        grouped = _variable(in_month(frame, month)).groupby("category_id")["amount"].sum()
        for category_id, amount in grouped.items():
            share = Decimal(int(amount)) * weight / weight_sum
            variable_totals[str(category_id)] = variable_totals.get(str(category_id), 0) + share

    recurring_totals: dict[str, int] = {}
    start, end = month_start(target), month_end(target)
    for rule in rules:
        if rule.active and rule.kind is TransactionKind.EXPENSE:
            amount = rule.amount * len(occurrences(rule, start, end))
            if amount:
                recurring_totals[rule.category_id] = (
                    recurring_totals.get(rule.category_id, 0) + amount
                )

    categories = sorted(set(variable_totals) | set(recurring_totals))
    items = [
        CategoryForecast(
            category_id=category_id,
            variable=round_to_kurus(variable_totals.get(category_id, Decimal(0))),
            recurring=recurring_totals.get(category_id, 0),
        )
        for category_id in categories
    ]
    items.sort(key=lambda item: item.total, reverse=True)
    return NextMonthForecast(target, items, used, has_enough_data=True)
