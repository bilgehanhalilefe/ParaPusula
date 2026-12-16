"""Yapay örnek TÜFE verisi.

Değerler gerçek değildir: 2020 Ocak'ta 100'den başlayıp her ay sabit %2
oranında artan açıkça yapay bir dizidir ve ``is_sample`` alanı ``True``
olarak işaretlenir. Gerçek analiz için kullanıcı TÜİK'in aylık endeks
değerlerini Ayarlar sayfasından girmelidir.
"""

from decimal import ROUND_HALF_UP, Decimal

from parapusula.app_data import CpiData
from parapusula.utils.dates import add_months, month_diff

SAMPLE_START_MONTH = "2020-01"
SAMPLE_END_MONTH = "2032-12"
SAMPLE_MONTHLY_RATE = Decimal("0.02")
SAMPLE_START_VALUE = Decimal(100)


def build_sample_cpi() -> CpiData:
    """Yapay örnek TÜFE verisini üretir (100 × 1,02ⁿ, iki ondalığa yuvarlanmış)."""
    values: dict[str, Decimal] = {}
    for offset in range(month_diff(SAMPLE_START_MONTH, SAMPLE_END_MONTH) + 1):
        value = SAMPLE_START_VALUE * (1 + SAMPLE_MONTHLY_RATE) ** offset
        values[add_months(SAMPLE_START_MONTH, offset)] = value.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    return CpiData(source="ÖRNEK — yapay veri, TÜİK verisi değildir", is_sample=True, values=values)
