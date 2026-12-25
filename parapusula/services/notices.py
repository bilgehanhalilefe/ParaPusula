"""Bildirim kuralları: hangi durumda, hangi metinle, kaç kez haber verilir.

Bu modül bildirim göndermez; yalnızca "şu an söylenmesi gerekenleri" listeler.
Her bildirimin bir anahtarı vardır (ör. ``budget:2026-12:market:over``). Sunucu
aynı anahtarı ikinci kez kaydetmez; böylece denetim günde on kez çalışsa da
kullanıcı aynı şeyi bir kez duyar.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from parapusula.enums import TransactionKind, TransactionSource
from parapusula.services.budget_service import BudgetLevel
from parapusula.services.container import ServiceContainer
from parapusula.services.frames import expenses, in_range, total
from parapusula.utils.dates import month_end, month_key, week_start
from parapusula.utils.money import format_amount, format_amount_short, format_percent

PAYMENT_LEAD_DAYS = 1
INACTIVE_DAYS = 3
DEFICIT_MIN_ELAPSED_DAYS = 7
DEFICIT_MIN_KURUS = 5000


class NoticeKind(StrEnum):
    """Kullanıcının ayrı ayrı açıp kapatabildiği bildirim türleri."""

    BUDGET = "budget"
    PAYMENT = "payment"
    DEFICIT = "deficit"
    WEEKLY = "weekly"
    DAILY = "daily"
    INACTIVE = "inactive"

    @property
    def label(self) -> str:
        """Ayarlar ekranındaki ad."""
        return {
            "budget": "Limit uyarısı",
            "payment": "Yaklaşan ödeme",
            "deficit": "Ay sonu açığı",
            "weekly": "Haftalık özet",
            "daily": "Günün harcama payı",
            "inactive": "Kayıt hatırlatması",
        }[self.value]

    @property
    def explanation(self) -> str:
        """Ne zaman geleceğinin tek cümlelik açıklaması."""
        return {
            "budget": "Bir kategoride limite yaklaşınca ve limit aşılınca",
            "payment": "Düzenli ödemeden bir gün önce",
            "deficit": "Ay sonunda para yetmeyecek gibi görünürse, haftada en çok bir kez",
            "weekly": "Pazartesi sabahı, geçen haftanın toplamı",
            "daily": "Her sabah, o gün ne kadar harcayabileceğin",
            "inactive": "Üç gün hiç harcama girilmezse",
        }[self.value]

    @property
    def enabled_by_default(self) -> bool:
        """Yeni hesapta açık mı. Her gün gelenler kullanıcı isterse açılır."""
        return self not in {NoticeKind.DAILY, NoticeKind.INACTIVE}


@dataclass(frozen=True)
class Notice:
    """Gösterilecek bir bildirim.

    Attributes:
        key: Aynı bildirimin ikinci kez gönderilmesini önleyen anahtar.
        target: Dokununca açılacak ekran.
        category_id: Bildirim tek bir kategoriyle ilgiliyse o kategori.
    """

    key: str
    kind: NoticeKind
    title: str
    body: str
    target: str
    category_id: str | None = None


def budget_notices(services: ServiceContainer) -> list[Notice]:
    """Bu ay limitine yaklaşan ya da limitini aşan kategoriler."""
    today = services.today()
    month = month_key(today)
    names = services.categories.category_map()
    days_left = (month_end(month) - today).days
    ends = f"Ay sonuna {days_left} gün var." if days_left else "Bugün ayın son günü."
    notices = []
    for status in services.budgets.statuses(month):
        if status.level is BudgetLevel.OK:
            continue
        name = names[status.category_id].name
        limit = format_amount_short(status.limit)
        if status.level is BudgetLevel.OVER:
            title = f"{name} limiti aşıldı"
            body = f"{limit} limitin {format_amount(-status.remaining)} üstündesin. {ends}"
        else:
            title = f"{name} limitinin {format_percent(status.ratio)} kadarı bitti"
            body = f"{limit} limitten {format_amount(status.remaining)} kaldı. {ends}"
        notices.append(
            Notice(
                key=f"budget:{month}:{status.category_id}:{status.level.value}",
                kind=NoticeKind.BUDGET,
                title=title,
                body=body,
                target="plan/limitler",
                category_id=status.category_id,
            )
        )
    return notices


def payment_notices(services: ServiceContainer) -> list[Notice]:
    """Yarın yapılacak düzenli ödemeler."""
    today = services.today()
    notices = []
    for payment in services.recurring.upcoming(PAYMENT_LEAD_DAYS, today):
        rule = payment.rule
        if payment.day <= today or rule.kind is not TransactionKind.EXPENSE:
            continue
        notices.append(
            Notice(
                key=f"payment:{rule.id}:{payment.day.isoformat()}",
                kind=NoticeKind.PAYMENT,
                title=f"Yarın ödeme var: {rule.name}",
                body=f"{format_amount(rule.amount)} hesabında hazır olsun.",
                target="plan/duzenli",
            )
        )
    return notices


def deficit_notices(services: ServiceContainer) -> list[Notice]:
    """Bu hızla gidilirse ay sonunda oluşacak açık."""
    today = services.today()
    forecast = services.month_end_forecast()
    if forecast.elapsed_days < DEFICIT_MIN_ELAPSED_DAYS or not forecast.projected_income:
        return []
    if forecast.projected_net > -DEFICIT_MIN_KURUS:
        return []
    allowance = services.daily_allowance()
    if allowance.is_exhausted:
        advice = "Bu ay için harcanabilecek para kalmadı."
    else:
        advice = f"Günde {format_amount_short(allowance.per_day)} ile kalırsan açık vermezsin."
    return [
        Notice(
            key=f"deficit:{week_start(today).isoformat()}",
            kind=NoticeKind.DEFICIT,
            title=f"Ay sonunda {format_amount_short(-forecast.projected_net)} açık görünüyor",
            body=advice,
            target="ozet",
        )
    ]


def weekly_notices(services: ServiceContainer) -> list[Notice]:
    """Pazartesi günü geçen haftanın toplamı ve önceki haftayla farkı."""
    today = services.today()
    if today != week_start(today):
        return []
    frame = expenses(services.frame())
    last = in_range(frame, today - timedelta(days=7), today - timedelta(days=1))
    before = in_range(frame, today - timedelta(days=14), today - timedelta(days=8))
    spent, previous = total(last), total(before)
    if not spent:
        return []
    top = last.groupby("category_id")["amount"].sum().sort_values(ascending=False)
    name = services.categories.category_map()[str(top.index[0])].name
    body = f"En çok {name}: {format_amount_short(int(top.iloc[0]))}."
    if previous:
        gap = spent - previous
        direction = "fazla" if gap > 0 else "az"
        body = f"Önceki haftadan {format_amount_short(abs(gap))} {direction}. {body}"
    return [
        Notice(
            key=f"weekly:{today.isoformat()}",
            kind=NoticeKind.WEEKLY,
            title=f"Geçen hafta {format_amount_short(spent)} harcadın",
            body=body,
            target="analiz",
        )
    ]


def daily_notices(services: ServiceContainer) -> list[Notice]:
    """Günün harcama payı."""
    today = services.today()
    if not services.month_end_forecast().projected_income:
        return []
    allowance = services.daily_allowance()
    if allowance.is_exhausted:
        title = "Bugün için harcama payı kalmadı"
        body = "Bu ayın geliri giderini karşılamıyor. Özet ekranında nedenini görebilirsin."
    else:
        title = f"Bugün {format_amount_short(allowance.per_day)} harcayabilirsin"
        days = allowance.days_left
        body = "Bugün ayın son günü." if days == 1 else f"Bugün dahil {days} güne bölünmüş pay."
    return [Notice(f"daily:{today.isoformat()}", NoticeKind.DAILY, title, body, "ozet")]


def inactive_notices(services: ServiceContainer) -> list[Notice]:
    """Birkaç gündür elle ya da fişle kayıt girilmediyse tek bir hatırlatma."""
    today = services.today()
    own = {TransactionSource.MANUAL, TransactionSource.RECEIPT}
    days = [tx.date for tx in services.transactions.all_transactions() if tx.source in own]
    if not days:
        return []
    last = max(days)
    gap = (today - last).days
    if gap < INACTIVE_DAYS:
        return []
    return [
        Notice(
            key=f"inactive:{last.isoformat()}",
            kind=NoticeKind.INACTIVE,
            title=f"{gap} gündür harcama girmedin",
            body="Fişlerin duruyorsa şimdi çek; ay sonu tahmini şaşmasın.",
            target="ekle",
        )
    ]


_RULES: dict[NoticeKind, Callable[[ServiceContainer], list[Notice]]] = {
    NoticeKind.BUDGET: budget_notices,
    NoticeKind.PAYMENT: payment_notices,
    NoticeKind.DEFICIT: deficit_notices,
    NoticeKind.WEEKLY: weekly_notices,
    NoticeKind.DAILY: daily_notices,
    NoticeKind.INACTIVE: inactive_notices,
}


def default_kinds() -> set[NoticeKind]:
    """Yeni hesapta açık olan bildirim türleri."""
    return {kind for kind in NoticeKind if kind.enabled_by_default}


def current_notices(services: ServiceContainer, enabled: set[NoticeKind]) -> list[Notice]:
    """Açık türlerin şu an geçerli bütün bildirimleri."""
    return [notice for kind, rule in _RULES.items() if kind in enabled for notice in rule(services)]
