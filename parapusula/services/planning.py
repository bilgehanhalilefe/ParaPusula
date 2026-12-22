"""Geçmiş harcamadan bütçe önerisi ve "şunu kısarsam ne olur?" hesabı.

Bütçe önerisi:
    kategorinin son 3 tam aydaki toplamlarının medyanı; istenirse yalnızca
    değişken kısımdan kısma oranı düşülür ve 50 ₺'nin katına yukarı yuvarlanır.
    Medyan seçildi, çünkü tek bir olağandışı ay ortalamayı şişirirdi.

Kısma planı:
    aylık kazanç  = Σ olağan aylık değişken harcama × kısma oranı
    bu ay kazanç  = günlük hız × kalan gün × (kısılan pay / toplam pay)
    hedef süresi  = ⌈kalan / (son 3 ayın katkı hızı + aylık kazanç)⌉ ay
"""

from dataclasses import dataclass
from decimal import Decimal
from statistics import median

import pandas as pd

from parapusula.config import (
    SUGGESTION_MIN_MONTHS,
    SUGGESTION_MONTHS,
    SUGGESTION_ROUND_KURUS,
)
from parapusula.services.forecast import MonthEndForecast
from parapusula.services.frames import expenses, in_month
from parapusula.services.goal_service import GoalProgress
from parapusula.utils.dates import add_months
from parapusula.utils.money import round_to_kurus


def suggest_limits(frame: pd.DataFrame, month: str, cut: Decimal = Decimal(0)) -> dict[str, int]:
    """``month`` için kategori limitleri önerir (kuruş); yeterli geçmiş yoksa boş sözlük.

    Args:
        frame: Bütün işlemler.
        month: Önerinin yapılacağı ay; ondan önceki 3 ay kullanılır.
        cut: Değişken harcamadan kısılacak oran (0-1). Kira gibi düzenli
            ödemeler kısılamayacağı için oran onlara uygulanmaz.
    """
    keys = [add_months(month, -offset) for offset in range(1, SUGGESTION_MONTHS + 1)]
    active = [key for key in keys if not in_month(frame, key).empty]
    if len(active) < SUGGESTION_MIN_MONTHS:
        return {}
    history = expenses(frame[frame["month"].isin(active)])
    result: dict[str, int] = {}
    for category_id, group in history.groupby("category_id"):
        monthly = []
        for key in active:
            rows = in_month(group, key)
            fixed = int(rows.loc[rows["is_recurring"], "amount"].sum())
            variable = int(rows.loc[~rows["is_recurring"], "amount"].sum())
            monthly.append(Decimal(fixed) + Decimal(variable) * (1 - cut))
        typical = round_to_kurus(Decimal(median(monthly)))
        if typical > 0:
            step = SUGGESTION_ROUND_KURUS
            result[str(category_id)] = -(-typical // step) * step
    return result


@dataclass(frozen=True)
class GoalImpact:
    """Kısmanın bir hedefin bitişine etkisi (ay sayısı; hız 0 ise ``None``)."""

    name: str
    months_before: int | None
    months_after: int | None


@dataclass(frozen=True)
class CutPlan:
    """Kısma planının sonucu (tutarlar kuruş)."""

    monthly_saving: int
    this_month_saving: int
    net_before: int

    @property
    def yearly_saving(self) -> int:
        """Aynı düzen bir yıl sürerse toplam kazanç."""
        return self.monthly_saving * 12

    @property
    def net_after(self) -> int:
        """Bugünden başlanırsa ay sonunda kalacak tahmini tutar."""
        return self.net_before + self.this_month_saving


def plan_cuts(
    typical: dict[str, int], cuts: dict[str, Decimal], forecast: MonthEndForecast
) -> CutPlan:
    """Seçilen kısma oranlarının bu aya ve sonraki aylara etkisini hesaplar.

    Args:
        typical: Kategori → olağan aylık değişken harcama.
        cuts: Kategori → kısma oranı (0-1).
        forecast: Bu ayın ay sonu tahmini.
    """
    saving = sum(
        (Decimal(typical.get(key, 0)) * ratio for key, ratio in cuts.items()), start=Decimal(0)
    )
    base = sum(typical.values())
    share = saving / base if base else Decimal(0)
    return CutPlan(
        monthly_saving=round_to_kurus(saving),
        this_month_saving=round_to_kurus(forecast.daily_rate * forecast.remaining_days * share),
        net_before=forecast.projected_net,
    )


def _months_needed(remaining: int, monthly: int) -> int | None:
    return -(-remaining // monthly) if monthly > 0 else None


def goal_impacts(goals: list[GoalProgress], monthly_saving: int) -> list[GoalImpact]:
    """Kazancın tamamı tek bir hedefe ayrılırsa her hedefin ne kadar sürede biteceği."""
    return [
        GoalImpact(
            name=goal.goal.name,
            months_before=_months_needed(goal.remaining, goal.recent_monthly_rate),
            months_after=_months_needed(goal.remaining, goal.recent_monthly_rate + monthly_saving),
        )
        for goal in goals
        if goal.remaining > 0
    ]
