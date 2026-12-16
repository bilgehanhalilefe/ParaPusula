"""Düzenli işlem kurallarının hangi tarihlerde gerçekleştiğini hesaplayan saf fonksiyonlar.

Ayın 31'i gibi günler kısa aylarda o ayın son gününe kaydırılır
(ör. 31 → 28 Şubat).
"""

from datetime import date, timedelta
from decimal import Decimal

from parapusula.enums import Frequency
from parapusula.models import RecurringRule
from parapusula.utils.dates import add_months, clamp_day, month_key, parse_month_key

WEEKS_PER_YEAR = Decimal(52)
MONTHS_PER_YEAR = Decimal(12)


def _monthly_dates(rule: RecurringRule, start: date, end: date) -> list[date]:
    dates: list[date] = []
    key = month_key(max(start, rule.start_date))
    while True:
        year, month = parse_month_key(key)
        occurrence = clamp_day(year, month, rule.day)
        if occurrence > end:
            break
        dates.append(occurrence)
        key = add_months(key, 1)
    return dates


def _weekly_dates(rule: RecurringRule, start: date, end: date) -> list[date]:
    first = max(start, rule.start_date)
    # isoweekday(): Pazartesi = 1 ... Pazar = 7 (kuraldaki "day" ile aynı)
    offset = (rule.day - first.isoweekday()) % 7
    current = first + timedelta(days=offset)
    dates: list[date] = []
    while current <= end:
        dates.append(current)
        current += timedelta(days=7)
    return dates


def _yearly_dates(rule: RecurringRule, start: date, end: date) -> list[date]:
    dates: list[date] = []
    for year in range(max(start, rule.start_date).year, end.year + 1):
        dates.append(clamp_day(year, rule.start_date.month, rule.day))
    return dates


def occurrences(rule: RecurringRule, start: date, end: date) -> list[date]:
    """Kuralın ``start`` ile ``end`` (dahil) arasındaki gerçekleşme tarihlerini verir.

    Kuralın kendi başlangıç ve bitiş tarihleri de dikkate alınır. Kuralın
    ``active`` alanına bakılmaz; o karar çağıran tarafa aittir.
    """
    last = min(end, rule.end_date) if rule.end_date else end
    if last < start or last < rule.start_date:
        return []
    builders = {
        Frequency.MONTHLY: _monthly_dates,
        Frequency.WEEKLY: _weekly_dates,
        Frequency.YEARLY: _yearly_dates,
    }
    candidates = builders[rule.frequency](rule, start, last)
    lower = max(start, rule.start_date)
    return [day for day in candidates if lower <= day <= last]


def monthly_equivalent(rule: RecurringRule) -> Decimal:
    """Kuralın aylık karşılığı (kuruş, ``Decimal``).

    Aylık: tutar; haftalık: tutar × 52 / 12; yıllık: tutar / 12.
    """
    amount = Decimal(rule.amount)
    if rule.frequency is Frequency.WEEKLY:
        return amount * WEEKS_PER_YEAR / MONTHS_PER_YEAR
    if rule.frequency is Frequency.YEARLY:
        return amount / MONTHS_PER_YEAR
    return amount
