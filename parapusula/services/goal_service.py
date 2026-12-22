"""Hedef servisi: birikim hedefleri, katkılar ve ilerleme hesabı.

Hedef katkıları birer işlem değildir. Gelir ya da gider yaratmazlar; yalnızca
zaten biriktirilmiş paranın hangi hedefe ayrıldığını gösterirler. Bu yüzden
katkı eklemek aylık özetleri değiştirmez.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal
from enum import StrEnum

from parapusula.exceptions import NotFoundError
from parapusula.models import Goal, GoalContribution
from parapusula.services.common import Clock, system_clock
from parapusula.storage.base import Repository
from parapusula.utils.dates import add_months, last_n_months, month_diff, month_end, month_key
from parapusula.utils.money import round_to_kurus

RECENT_RATE_MONTHS = 3
MAX_ESTIMATE_MONTHS = 1200  # 100 yıldan uzak bir bitiş tarihi anlamlı değildir


class GoalStatus(StrEnum):
    """Hedefin durumu."""

    COMPLETED = "completed"
    ON_TRACK = "on_track"
    BEHIND = "behind"

    @property
    def label(self) -> str:
        """Arayüzde gösterilecek Türkçe ad."""
        return {"completed": "Tamamlandı", "on_track": "Yolunda", "behind": "Geride"}[self.value]


@dataclass(frozen=True)
class GoalProgress:
    """Bir hedefin ilerleme özeti.

    Attributes:
        goal: Hedef.
        saved: Biriken tutar (kuruş).
        months_left: Hedef ayına kadar kalan ay sayısı (en az 1).
        required_monthly: Hedefe yetişmek için gereken aylık katkı (kuruş, yukarı yuvarlanır).
        recent_monthly_rate: Son 3 ayın ortalama aylık katkısı (kuruş).
        estimated_completion: Bu hızla tahmini bitiş tarihi (hız 0 ise ya da 100 yılı
            aşıyorsa ``None``).
        status: Tamamlandı / yolunda / geride.
        is_overdue: Hedef tarihi geçti ama hedef tamamlanmadı.
    """

    goal: Goal
    saved: int
    months_left: int
    required_monthly: int
    recent_monthly_rate: int
    estimated_completion: date | None
    status: GoalStatus
    is_overdue: bool = False

    @property
    def remaining(self) -> int:
        """Kalan tutar (kuruş, en az 0)."""
        return max(self.goal.target_amount - self.saved, 0)

    @property
    def ratio(self) -> Decimal:
        """İlerleme oranı (0-1 arası)."""
        return min(Decimal(self.saved) / Decimal(self.goal.target_amount), Decimal(1))


def compute_progress(goal: Goal, today: date) -> GoalProgress:
    """Hedefin ilerlemesini hesaplar.

    * Kalan ay: bu aydan hedef ayına kadar olan ay farkı (en az 1). Örnek:
      Aralık 2026'dan Haziran 2027'ye 6 ay.
    * Gereken aylık tutar = kalan / kalan ay (yukarı yuvarlanır).
    * Son 3 ayın hızı = bu ay dahil son 3 aydaki katkıların toplamı / 3.
    * Tahmini bitiş = bugün + ⌈kalan / hız⌉ ay.
    * Durum: kalan 0 ise tamamlandı; hız ≥ gereken aylık tutar ve hedef
      tarihi geçmemişse yolunda; değilse geride.
    """
    saved = goal.saved_amount
    remaining = max(goal.target_amount - saved, 0)
    current_month = month_key(today)
    months_left = max(month_diff(current_month, month_key(goal.target_date)), 1)
    required = int((Decimal(remaining) / months_left).to_integral_value(rounding=ROUND_CEILING))

    window = set(last_n_months(current_month, RECENT_RATE_MONTHS))
    recent_total = sum(c.amount for c in goal.contributions if month_key(c.date) in window)
    rate = round_to_kurus(Decimal(recent_total) / RECENT_RATE_MONTHS)

    if remaining == 0:
        last = max((c.date for c in goal.contributions), default=today)
        return GoalProgress(goal, saved, months_left, 0, rate, last, GoalStatus.COMPLETED)

    estimated: date | None = None
    if rate > 0:
        months_needed = int((Decimal(remaining) / rate).to_integral_value(rounding=ROUND_CEILING))
        if months_needed <= MAX_ESTIMATE_MONTHS:
            estimated = month_end(add_months(current_month, months_needed))
    on_track = goal.target_date >= today and rate >= required
    status = GoalStatus.ON_TRACK if on_track else GoalStatus.BEHIND
    overdue = goal.target_date < today
    return GoalProgress(goal, saved, months_left, required, rate, estimated, status, overdue)


class GoalService:
    """Hedeflerle ilgili iş kuralları.

    Args:
        repo: Veri deposu.
        clock: "Bugün"ü veren fonksiyon.
    """

    def __init__(self, repo: Repository, clock: Clock = system_clock) -> None:
        self._repo = repo
        self._clock = clock

    def list_goals(self) -> list[Goal]:
        """Hedefleri hedef tarihine göre sıralı verir."""
        return sorted(self._repo.get_data().goals, key=lambda goal: goal.target_date)

    def get(self, goal_id: str) -> Goal:
        """Kimliği verilen hedefi döndürür.

        Raises:
            NotFoundError: Hedef yoksa.
        """
        for goal in self._repo.get_data().goals:
            if goal.id == goal_id:
                return goal
        raise NotFoundError("Hedef bulunamadı.")

    def add(self, name: str, target_amount: int, target_date: date) -> Goal:
        """Yeni hedef ekler."""
        goal = Goal(name=name, target_amount=target_amount, target_date=target_date)
        self._repo.get_data().goals.append(goal)
        self._repo.save()
        return goal

    def update(self, goal_id: str, name: str, target_amount: int, target_date: date) -> Goal:
        """Hedefin adını, tutarını ve tarihini günceller; katkılar korunur."""
        current = self.get(goal_id)
        updated = Goal(
            id=current.id,
            name=name,
            target_amount=target_amount,
            target_date=target_date,
            contributions=list(current.contributions),
        )
        goals = self._repo.get_data().goals
        goals[goals.index(current)] = updated
        self._repo.save()
        return updated

    def delete(self, goal_id: str) -> None:
        """Hedefi ve katkılarını siler."""
        goal = self.get(goal_id)
        self._repo.get_data().goals.remove(goal)
        self._repo.save()

    def add_contribution(self, goal_id: str, amount: int, day: date) -> GoalContribution:
        """Hedefe katkı ekler."""
        goal = self.get(goal_id)
        contribution = GoalContribution(date=day, amount=amount)
        goal.contributions.append(contribution)
        goal.contributions.sort(key=lambda item: item.date)
        self._repo.save()
        return contribution

    def remove_contribution(self, goal_id: str, position: int) -> None:
        """Yanlış girilmiş bir katkıyı siler.

        Args:
            goal_id: Hedef kimliği.
            position: Katkının ``goal.contributions`` içindeki sırası.

        Raises:
            NotFoundError: Hedef ya da katkı yoksa.
        """
        contributions = self.get(goal_id).contributions
        if not 0 <= position < len(contributions):
            raise NotFoundError("Katkı bulunamadı; silinmiş olabilir.")
        del contributions[position]
        self._repo.save()

    def progress(self, goal: Goal, today: date | None = None) -> GoalProgress:
        """Hedefin ilerleme özetini verir."""
        return compute_progress(goal, today or self._clock())

    def all_progress(self, today: date | None = None) -> list[GoalProgress]:
        """Bütün hedeflerin ilerleme özetlerini verir."""
        return [self.progress(goal, today) for goal in self.list_goals()]
