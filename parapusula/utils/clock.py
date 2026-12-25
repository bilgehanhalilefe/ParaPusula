"""Uygulamanın saati.

Bilgisayarda sistem saati kullanılır. Sunucu ise dünyanın başka bir yerinde,
çoğunlukla UTC ile çalışır: Türkiye'de gece 01.00'de girilen harcama sunucuya
göre "yarın" olur ve reddedilirdi. Sunucu bu yüzden açılışta Türkiye saatini seçer.
"""

from datetime import date, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_zone: tzinfo | None = None


def use_turkey_time() -> None:
    """Bundan sonra "bugün" ve "şimdi" Türkiye saatine göre verilir."""
    global _zone
    try:
        _zone = ZoneInfo("Europe/Istanbul")
    except ZoneInfoNotFoundError:
        # Saat dilimi verisi olmayan sistemler için: Türkiye 2016'dan beri hep UTC+3.
        _zone = timezone(timedelta(hours=3))


def use_system_time() -> None:
    """Bilgisayarın kendi saatine döner."""
    global _zone
    _zone = None


def now() -> datetime:
    """Şu anki yerel tarih ve saat (saat dilimi bilgisi taşımaz)."""
    return datetime.now(_zone).replace(tzinfo=None)


def today() -> date:
    """Bugünün yerel tarihi."""
    return now().date()
