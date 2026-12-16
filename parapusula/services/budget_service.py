"""Bütçe servisi: aylık kategori limitleri, devralma ve eşik kontrolü.

Kural: Bir ay için bütçe tanımlı değilse ondan önceki en son tanımlı ayın
limitleri geçerlidir. Böylece kullanıcı bütçesini her ay yeniden girmek
zorunda kalmaz.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from parapusula.app_data import Settings
from parapusula.enums import TransactionKind
from parapusula.exceptions import ValidationError
from parapusula.services.analysis import average_monthly_income, category_totals
from parapusula.services.frames import transactions_to_frame
from parapusula.storage.base import Repository
from parapusula.utils.dates import parse_month_key, previous_month
from parapusula.utils.money import format_percent, safe_ratio
from parapusula.validation import validate_amount


class BudgetLevel(StrEnum):
    """Bütçe kullanım düzeyi (arayüzde yeşil / sarı / kırmızı)."""

    OK = "ok"
    WARNING = "warning"
    OVER = "over"


@dataclass(frozen=True)
class EffectiveBudget:
    """Bir ay için geçerli limitler ve nereden geldikleri.

    Attributes:
        month: İstenen ay.
        source_month: Limitlerin tanımlandığı ay (devralındıysa önceki bir ay;
            hiç bütçe yoksa ``None``).
        limits: Kategori → limit (kuruş).
    """

    month: str
    source_month: str | None
    limits: dict[str, int]

    @property
    def is_inherited(self) -> bool:
        """Limitler önceki bir aydan mı devralındı."""
        return self.source_month is not None and self.source_month != self.month


@dataclass(frozen=True)
class BudgetStatus:
    """Bir kategorinin bir aydaki bütçe durumu."""

    category_id: str
    limit: int
    spent: int
    level: BudgetLevel

    @property
    def remaining(self) -> int:
        """Limit − harcanan (aşıldıysa eksi)."""
        return self.limit - self.spent

    @property
    def ratio(self) -> Decimal:
        """Harcanan / limit."""
        return Decimal(self.spent) / Decimal(self.limit)


@dataclass(frozen=True)
class BudgetAlert:
    """Yeni bir gider bütçe eşiğini aştığında arayüze verilecek uyarı."""

    status: BudgetStatus
    message: str


def level_for_ratio(ratio: Decimal, warning_ratio: Decimal) -> BudgetLevel:
    """Kullanım oranının düzeyi: eşik altı OK, eşik ile %100 arası WARNING, üstü OVER."""
    if ratio > 1:
        return BudgetLevel.OVER
    if ratio >= warning_ratio:
        return BudgetLevel.WARNING
    return BudgetLevel.OK


def resolve_budget(budgets: dict[str, dict[str, int]], month: str) -> EffectiveBudget:
    """Ay için geçerli limitleri bulur; ay tanımlı değilse önceki en son aydan devralır."""
    parse_month_key(month)
    candidates = [key for key in budgets if key <= month]
    if not candidates:
        return EffectiveBudget(month=month, source_month=None, limits={})
    source = max(candidates)
    return EffectiveBudget(month=month, source_month=source, limits=dict(budgets[source]))


def compute_statuses(
    limits: dict[str, int], spent: dict[str, int], warning_ratio: Decimal
) -> list[BudgetStatus]:
    """Limiti olan kategorilerin durumunu kullanım oranına göre azalan sırada verir."""
    result = [
        BudgetStatus(
            category_id=category_id,
            limit=limit,
            spent=spent.get(category_id, 0),
            level=level_for_ratio(
                Decimal(spent.get(category_id, 0)) / Decimal(limit), warning_ratio
            ),
        )
        for category_id, limit in limits.items()
    ]
    return sorted(result, key=lambda status: status.ratio, reverse=True)


class BudgetService:
    """Bütçelerle ilgili iş kuralları.

    Args:
        repo: Veri deposu.
    """

    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    # ------------------------------------------------------------------
    # Ayarlar
    # ------------------------------------------------------------------
    @property
    def warning_ratio(self) -> Decimal:
        """Uyarı eşiği (varsayılan 0,8 = %80)."""
        return self._repo.get_data().settings.budget_warning_ratio

    def set_warning_ratio(self, ratio: Decimal) -> None:
        """Uyarı eşiğini değiştirir (%50-%99 arası)."""
        settings = self._repo.get_data().settings
        validated = Settings(currency=settings.currency, budget_warning_ratio=ratio)
        settings.budget_warning_ratio = validated.budget_warning_ratio
        self._repo.save()

    def level_for(self, ratio: Decimal) -> BudgetLevel:
        """Kullanım oranının düzeyini verir: eşik altı OK, eşik-%100 WARNING, üstü OVER."""
        return level_for_ratio(ratio, self.warning_ratio)

    # ------------------------------------------------------------------
    # Limitler
    # ------------------------------------------------------------------
    def effective_budget(self, month: str) -> EffectiveBudget:
        """Ay için geçerli limitleri verir (tanımlı değilse önceki en son aydan devralır)."""
        return resolve_budget(self._repo.get_data().budgets, month)

    def set_limits(self, month: str, limits: dict[str, int | None]) -> None:
        """Ayın bütün limitlerini verilenlerle değiştirir; boş ya da 0 limitler atlanır.

        Raises:
            ValidationError: Kategori yoksa, gelir kategorisiyse ya da tutar geçersizse.
        """
        parse_month_key(month)
        categories = self._repo.get_data().category_map()
        cleaned: dict[str, int] = {}
        for category_id, amount in limits.items():
            if not amount:
                continue
            category = categories.get(category_id)
            if category is None:
                raise ValidationError("Bütçede bilinmeyen bir kategori var.")
            if category.kind is not TransactionKind.EXPENSE:
                raise ValidationError(f"'{category.name}' bir gelir kategorisi; bütçe verilemez.")
            cleaned[category_id] = validate_amount(amount, f"{category.name} limiti")
        self._repo.get_data().budgets[month] = cleaned
        self._repo.save()

    def copy_previous_month(self, month: str) -> dict[str, int]:
        """Geçen ayın (ya da ondan devralınan) limitlerini bu aya kopyalar.

        Raises:
            ValidationError: Kopyalanacak bir bütçe yoksa.
        """
        previous = self.effective_budget(previous_month(month))
        if not previous.limits:
            raise ValidationError("Geçen ay için tanımlı bir bütçe yok.")
        self.set_limits(month, dict(previous.limits))
        return previous.limits

    def total_budget(self, month: str) -> int:
        """Ayın toplam bütçesi (kuruş)."""
        return sum(self.effective_budget(month).limits.values())

    # ------------------------------------------------------------------
    # Durum
    # ------------------------------------------------------------------
    def statuses(self, month: str) -> list[BudgetStatus]:
        """Limiti olan kategorilerin bu ayki durumunu kullanım oranına göre azalan sırada verir."""
        frame = transactions_to_frame(self._repo.get_data().transactions)
        return compute_statuses(
            self.effective_budget(month).limits, category_totals(frame, month), self.warning_ratio
        )

    def expense_alert(self, category_id: str, month: str, added_amount: int) -> BudgetAlert | None:
        """Az önce eklenen gider kategoriyi eşiğin ya da limitin üstüne çıkardıysa uyarı verir.

        Uyarı yalnızca düzey kötüleştiğinde (ör. yeşilden sarıya) verilir;
        zaten kırmızı olan bir kategoride her harcamada tekrar uyarılmaz.
        """
        limit = self.effective_budget(month).limits.get(category_id)
        if not limit:
            return None
        frame = transactions_to_frame(self._repo.get_data().transactions)
        spent_after = category_totals(frame, month).get(category_id, 0)
        before = self.level_for(Decimal(spent_after - added_amount) / Decimal(limit))
        status = BudgetStatus(
            category_id, limit, spent_after, self.level_for(Decimal(spent_after) / limit)
        )
        order = [BudgetLevel.OK, BudgetLevel.WARNING, BudgetLevel.OVER]
        if order.index(status.level) <= order.index(before):
            return None
        name = self._repo.get_data().category_map()[category_id].name
        if status.level is BudgetLevel.OVER:
            message = (
                f"{name} kategorisinde bu ayın bütçesi aşıldı: limitin "
                f"{format_percent(status.ratio)} kadarı harcandı."
            )
        else:
            message = (
                f"{name} kategorisinde bu ayın bütçesinin {format_percent(status.ratio)} "
                "kadarı kullanıldı; limite yaklaşıyorsun."
            )
        return BudgetAlert(status=status, message=message)

    def budget_to_income_ratio(self, month: str) -> Decimal | None:
        """Toplam bütçenin ortalama aylık gelire oranı; gelir yoksa ``None``."""
        frame = transactions_to_frame(self._repo.get_data().transactions)
        return safe_ratio(self.total_budget(month), average_monthly_income(frame, month))
