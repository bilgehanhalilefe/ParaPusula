"""Tarih ve ay yardımcıları.

Ay anahtarları "YYYY-MM" biçimindedir. Türkçe ay ve gün adları, işletim
sisteminin ``locale`` ayarına bağlı kalmamak için elle tanımlanmıştır.
"""

import calendar
import re
from datetime import date, datetime, timedelta

from parapusula.exceptions import ValidationError

TURKISH_MONTHS: tuple[str, ...] = (
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
)
TURKISH_MONTHS_SHORT: tuple[str, ...] = (
    "Oca",
    "Şub",
    "Mar",
    "Nis",
    "May",
    "Haz",
    "Tem",
    "Ağu",
    "Eyl",
    "Eki",
    "Kas",
    "Ara",
)
# Python'da date.weekday(): Pazartesi = 0 ... Pazar = 6
TURKISH_WEEKDAYS: tuple[str, ...] = (
    "Pazartesi",
    "Salı",
    "Çarşamba",
    "Perşembe",
    "Cuma",
    "Cumartesi",
    "Pazar",
)
TURKISH_WEEKDAYS_SHORT: tuple[str, ...] = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
WEEKEND_DAYS: frozenset[int] = frozenset({5, 6})

_MONTH_KEY = re.compile(r"^(\d{4})-(\d{2})$")


def month_key(day: date) -> str:
    """Tarihin ay anahtarını verir: date(2026, 12, 14) → "2026-12"."""
    return f"{day.year:04d}-{day.month:02d}"


def parse_month_key(key: str) -> tuple[int, int]:
    """ "YYYY-MM" anahtarını (yıl, ay) ikilisine çevirir.

    Raises:
        ValidationError: Anahtar geçersizse.
    """
    match = _MONTH_KEY.match(str(key))
    if not match:
        raise ValidationError(f"'{key}' geçerli bir ay değil (YYYY-AA bekleniyor).")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValidationError(f"'{key}' geçerli bir ay değil (ay 1-12 arasında olmalı).")
    if year < 1:
        raise ValidationError(f"'{key}' geçerli bir ay değil.")
    return year, month


def is_valid_month_key(key: str) -> bool:
    """Anahtarın geçerli bir "YYYY-MM" olup olmadığını söyler."""
    try:
        parse_month_key(key)
    except ValidationError:
        return False
    return True


def add_months(key: str, count: int) -> str:
    """Ay anahtarına ay ekler ya da çıkarır: ("2026-12", 1) → "2027-01"."""
    year, month = parse_month_key(key)
    index = year * 12 + (month - 1) + count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def previous_month(key: str) -> str:
    """Bir önceki ayın anahtarını verir."""
    return add_months(key, -1)


def month_diff(start_key: str, end_key: str) -> int:
    """İki ay arasındaki ay farkını verir: ("2026-12", "2027-06") → 6."""
    start_year, start_month = parse_month_key(start_key)
    end_year, end_month = parse_month_key(end_key)
    return (end_year - start_year) * 12 + (end_month - start_month)


def month_range(start_key: str, end_key: str) -> list[str]:
    """İki ay (dahil) arasındaki bütün ay anahtarlarını sırayla verir."""
    count = month_diff(start_key, end_key)
    return [add_months(start_key, offset) for offset in range(count + 1)]


def last_n_months(end_key: str, count: int) -> list[str]:
    """``end_key`` dahil, geriye doğru ``count`` ayı eskiden yeniye sıralı verir."""
    return [add_months(end_key, offset) for offset in range(-count + 1, 1)]


def days_in_month(year: int, month: int) -> int:
    """Ayın gün sayısını verir (artık yıllar dahil)."""
    return calendar.monthrange(year, month)[1]


def month_start(key: str) -> date:
    """Ayın ilk gününü verir."""
    year, month = parse_month_key(key)
    return date(year, month, 1)


def month_end(key: str) -> date:
    """Ayın son gününü verir."""
    year, month = parse_month_key(key)
    return date(year, month, days_in_month(year, month))


def clamp_day(year: int, month: int, day: int) -> date:
    """Ay içinde olmayan günü ayın son gününe kaydırır.

    Örnek: (2026, 2, 31) → 28 Şubat 2026. Düzenli işlemlerde "ayın 31'i"
    gibi günler kısa aylarda bu fonksiyonla ayın son gününe kaydırılır.
    """
    return date(year, month, min(day, days_in_month(year, month)))


def shift_date_by_months(day: date, count: int) -> date:
    """Tarihi ay sayısı kadar kaydırır; gün taşarsa ayın son gününe çeker."""
    key = add_months(month_key(day), count)
    year, month = parse_month_key(key)
    return clamp_day(year, month, day.day)


def parse_iso_date(text: str) -> date:
    """ "YYYY-MM-DD" metnini tarihe çevirir.

    Raises:
        ValidationError: Metin geçerli bir tarih değilse.
    """
    try:
        return date.fromisoformat(str(text))
    except ValueError as exc:
        raise ValidationError(f"'{text}' geçerli bir tarih değil (YYYY-AA-GG bekleniyor).") from exc


def parse_iso_datetime(text: str) -> datetime:
    """ISO 8601 tarih-saat metnini ``datetime`` değerine çevirir."""
    try:
        return datetime.fromisoformat(str(text))
    except ValueError as exc:
        raise ValidationError(f"'{text}' geçerli bir tarih-saat değil.") from exc


def format_date(day: date) -> str:
    """Tarihi Türkçe biçimde yazar: date(2026, 12, 16) → "16.12.2026"."""
    return f"{day.day:02d}.{day.month:02d}.{day.year:04d}"


def format_date_long(day: date) -> str:
    """Tarihi uzun Türkçe biçimde yazar: "16 Aralık 2026 Çarşamba"."""
    return f"{day.day} {TURKISH_MONTHS[day.month - 1]} {day.year} {TURKISH_WEEKDAYS[day.weekday()]}"


def format_month(key: str, *, short: bool = False) -> str:
    """Ay anahtarını Türkçe yazar: "2026-12" → "Aralık 2026" (kısa: "Ara 2026")."""
    year, month = parse_month_key(key)
    names = TURKISH_MONTHS_SHORT if short else TURKISH_MONTHS
    return f"{names[month - 1]} {year}"


def weekday_name(day: date, *, short: bool = False) -> str:
    """Tarihin Türkçe gün adını verir."""
    names = TURKISH_WEEKDAYS_SHORT if short else TURKISH_WEEKDAYS
    return names[day.weekday()]


def iter_days(start: date, end: date) -> list[date]:
    """İki tarih (dahil) arasındaki bütün günleri verir."""
    if end < start:
        return []
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def count_weekdays(start: date, end: date) -> dict[int, int]:
    """Tarih aralığında haftanın her gününden kaç tane olduğunu sayar.

    Returns:
        {0: Pazartesi sayısı, ..., 6: Pazar sayısı}
    """
    counts = dict.fromkeys(range(7), 0)
    for day in iter_days(start, end):
        counts[day.weekday()] += 1
    return counts


def week_start(day: date) -> date:
    """Tarihin içinde bulunduğu haftanın pazartesisini verir."""
    return day - timedelta(days=day.weekday())
