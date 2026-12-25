"""Harcama hızı: ayın bu gününde olması gereken yerden ne kadar uzakta.

Düzenli ödemeler düşüldükten sonra kalan para ayın günlerine eşit bölünür. Bugüne
kadar bunun ne kadarının harcanmış olması beklendiği ile gerçekte ne kadar
harcandığı karşılaştırılır:

    ay payı  = beklenen gelir − ayın bütün düzenli giderleri
    beklenen = ay payı × geçen gün / ayın gün sayısı
    sapma    = (harcanan − beklenen) / ay payı

Telefondaki pusulanın ibresi bu sapmayı gösterir: 0 ise tam rotada, artı ise
plandan hızlı, eksi ise plandan yavaş harcanıyor demektir.
"""

from dataclasses import dataclass
from decimal import Decimal

from parapusula.services.forecast import MonthEndForecast

ON_COURSE = Decimal("0.04")


@dataclass(frozen=True)
class SpendingPace:
    """Ayın harcama hızı (tutarlar kuruş)."""

    planned: int
    expected: int
    spent: int

    @property
    def deviation(self) -> Decimal | None:
        """Ay payına oranla sapma, -1 ile 1 arasında; harcanabilecek para yoksa ``None``."""
        if self.planned <= 0:
            return None
        ratio = Decimal(self.spent - self.expected) / Decimal(self.planned)
        return max(Decimal(-1), min(Decimal(1), ratio))

    @property
    def verdict(self) -> str:
        """İbrenin sözle karşılığı."""
        if self.deviation is None:
            return "Bu ay için harcanabilir gelir görünmüyor"
        if self.deviation > ON_COURSE:
            return "Plandan hızlı harcıyorsun"
        if self.deviation < -ON_COURSE:
            return "Plandan yavaş harcıyorsun"
        return "Rotandasın"


def spending_pace(forecast: MonthEndForecast) -> SpendingPace:
    """Ay sonu tahminindeki verilerden harcama hızını hesaplar."""
    planned = forecast.projected_income - forecast.recurring_expense
    days = forecast.elapsed_days + forecast.remaining_days
    return SpendingPace(
        planned=planned,
        expected=max(planned, 0) * forecast.elapsed_days // days,
        spent=forecast.variable_expense,
    )
