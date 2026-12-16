"""Servislerin ortak kullandığı küçük yardımcılar."""

from collections.abc import Callable
from datetime import date

# "Bugün"ü veren fonksiyon. Servislere dışarıdan verilir; böylece testler
# sabit bir tarihle çalışabilir (ör. lambda: date(2026, 6, 20)).
Clock = Callable[[], date]


def system_clock() -> date:
    """Gerçek bugünü verir."""
    return date.today()
