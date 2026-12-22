"""Günlük harcama payı: "Bugün ne kadar harcayabilirim?"

Formül:
    harcanabilir = (şimdiye kadarki gelir + ay içinde beklenen düzenli gelir)
                   − bu ayın bütün düzenli giderleri − yapılan değişken harcama
    günün payı   = (harcanabilir + bugün yapılan değişken harcama) / kalan gün
                   (bugün dahil; kuruşun altı aşağı yuvarlanır)
    bugün kalan  = günün payı − bugün yapılan değişken harcama

Bugünkü harcama paya geri eklenir; yoksa sabah alınan kahve, akşamki payı
bütün aya bölünmüş olarak değiştirir ve kullanıcı gün içinde sabit bir hedef
göremezdi. Hesap yalnızca bu ayın gelir ve giderine bakar; önceki aylardan
devreden para uygulamada tutulmadığı için katılmaz.
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd

from parapusula.services.forecast import MonthEndForecast
from parapusula.services.frames import expenses, total
from parapusula.services.goal_service import GoalProgress
from parapusula.utils.dates import month_diff, month_key


@dataclass(frozen=True)
class DailyAllowance:
    """Bugünün harcama payı (tutarlar kuruş)."""

    available: int
    days_left: int
    spent_today: int
    goal_reserve: int

    def _share(self, amount: int) -> int:
        return max((amount + self.spent_today) // self.days_left, 0)

    @property
    def per_day(self) -> int:
        """Bugün dahil kalan günlere düşen günlük pay."""
        return self._share(self.available)

    @property
    def per_day_with_goals(self) -> int:
        """Hedeflere bu ay ayrılması gereken para düşüldükten sonraki günlük pay."""
        return self._share(self.available - self.goal_reserve)

    @property
    def left_today(self) -> int:
        """Bugün için kalan pay (aşıldıysa eksi)."""
        return self.per_day - self.spent_today

    @property
    def is_exhausted(self) -> bool:
        """Bu ay harcanabilecek para kalmadı mı."""
        return self.per_day == 0


def goal_reserve(goals: list[GoalProgress], today: date) -> int:
    """Hedeflere yetişmek için bu ay daha ayrılması gereken toplam tutar.

    Bu ay yapılmış katkılar düşülür: ayın payını zaten ayıran biri için 0'dır.
    """
    month = month_key(today)
    reserve = 0
    for progress in goals:
        if progress.remaining == 0:
            continue
        added = sum(c.amount for c in progress.goal.contributions if month_key(c.date) == month)
        months = max(month_diff(month, month_key(progress.goal.target_date)), 1)
        monthly_share = -(-(progress.remaining + added) // months)
        reserve += max(monthly_share - added, 0)
    return reserve


def daily_allowance(
    frame: pd.DataFrame, forecast: MonthEndForecast, goals: list[GoalProgress], today: date
) -> DailyAllowance:
    """Ay sonu tahminindeki gelir ve düzenli ödemelerden günlük payı hesaplar."""
    spent = expenses(frame)
    spent = spent[(spent["date"] == pd.Timestamp(today)) & ~spent["is_recurring"]]
    return DailyAllowance(
        available=forecast.projected_income
        - forecast.recurring_expense
        - forecast.variable_expense,
        days_left=forecast.remaining_days + 1,
        spent_today=total(spent),
        goal_reserve=goal_reserve(goals, today),
    )
