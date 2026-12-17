"""Ortak arayüz bileşenleri: başlıklar, özet kartları, bütçe çubukları, notlar, tablolar.

Bütçe çubukları ve not kartları Streamlit'in hazır kutuları yerine küçük HTML
parçalarıyla çizilir (stiller ``ui/theme.py`` içinde). Kullanıcıdan gelen her
metin (kategori adı, açıklama) HTML'e konmadan önce ``html.escape`` ile
kaçırılır.
"""

import html
from collections.abc import Callable
from decimal import Decimal

import pandas as pd
import streamlit as st

from parapusula.config import SAMPLE_CPI_WARNING
from parapusula.enums import TransactionKind
from parapusula.insights import Insight, Severity
from parapusula.models import Category, Transaction
from parapusula.services.analysis import MonthlySummary, compute_change
from parapusula.services.budget_service import BudgetLevel, BudgetStatus
from parapusula.services.container import ServiceContainer
from parapusula.utils.dates import add_months, format_date, format_month, month_key, month_range
from parapusula.utils.money import format_amount, format_percent
from ui.theme import BRICK, INK, MUTED, OCHRE, SAGE, SLATE

LEVEL_COLORS = {BudgetLevel.OK: INK, BudgetLevel.WARNING: OCHRE, BudgetLevel.OVER: BRICK}
LEVEL_LABELS = {
    BudgetLevel.OK: "Yolunda",
    BudgetLevel.WARNING: "Sınıra yakın",
    BudgetLevel.OVER: "Aşıldı",
}

# Not kartlarının tonları: (etiket, vurgu rengi, yarı saydam zemin)
TONES = {
    "critical": ("Dikkat", BRICK, "rgba(181, 83, 75, 0.09)"),
    "warning": ("Uyarı", OCHRE, "rgba(192, 138, 46, 0.10)"),
    "info": ("Bilgi", SLATE, "rgba(62, 110, 142, 0.08)"),
    "positive": ("İyi haber", SAGE, "rgba(63, 125, 92, 0.09)"),
    "neutral": ("Not", MUTED, "rgba(142, 138, 130, 0.10)"),
}
# Not kartlarındaki tek renkli simgeler (16×16, kenar çizgisi kartın vurgu rengini alır).
_ICON_PATHS = {
    "critical": '<path d="M8 1.8 15 14H1z"/><path d="M8 6.2v3.6M8 11.6v.4"/>',
    "warning": '<circle cx="8" cy="8" r="6.5"/><path d="M8 4.6v4.2M8 10.9v.4"/>',
    "info": '<circle cx="8" cy="8" r="6.5"/><path d="M8 7.2v4.4M8 4.8v.4"/>',
    "positive": '<circle cx="8" cy="8" r="6.5"/><path d="m5 8.2 2 2 4-4.2"/>',
    "neutral": '<circle cx="8" cy="8" r="6.5"/><path d="M5.2 8h5.6"/>',
}


def tone_icon(tone: str) -> str:
    """Not tonuna ait küçük çizgi simgeyi SVG olarak döndürür."""
    return (
        '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{_ICON_PATHS[tone]}</svg>"
    )


SEVERITY_TONES = {
    Severity.CRITICAL: "critical",
    Severity.WARNING: "warning",
    Severity.INFO: "info",
    Severity.POSITIVE: "positive",
}


# ---------------------------------------------------------------------------
# Başlık ve seçiciler
# ---------------------------------------------------------------------------
def page_header(title: str, kicker: str | None = None, lead: str | None = None) -> None:
    """Sayfa başlığı: üstte küçük bir bağlam etiketi, altta kısa açıklama."""
    if kicker:
        st.markdown(
            f'<div class="pp-kicker" lang="tr">{html.escape(kicker)}</div>', unsafe_allow_html=True
        )
    st.title(title)
    if lead:
        st.markdown(f'<p class="pp-lead">{html.escape(lead)}</p>', unsafe_allow_html=True)


def available_months(services: ServiceContainer, extra_past: int = 0) -> list[str]:
    """İşlemi olan ilk aydan bu aya kadarki aylar (yeniden eskiye)."""
    current = month_key(services.today())
    transactions = services.repo.get_data().transactions
    first = min((month_key(tx.date) for tx in transactions), default=current)
    first = min(first, add_months(current, -extra_past))
    return list(reversed(month_range(first, current)))


def month_select(label: str, months: list[str], key: str, default: str | None = None) -> str:
    """Türkçe ay adlarıyla ay seçici."""
    index = months.index(default) if default in months else 0
    return st.selectbox(label, months, index=index, format_func=format_month, key=key)


def category_name(categories: dict[str, Category], category_id: str) -> str:
    """Kategori adı (bilinmeyen kimlikte kimliğin kendisi)."""
    category = categories.get(category_id)
    return category.name if category else category_id


def category_formatter(categories: dict[str, Category]) -> Callable[[str], str]:
    """Seçicilerde ve tablolarda kategori adını gösteren fonksiyon."""

    def formatter(category_id: str) -> str:
        category = categories.get(category_id)
        if category is None:
            return category_id
        return f"{category.name} (arşivde)" if category.archived else category.name

    return formatter


def kind_selector(key: str, label: str = "Tür") -> TransactionKind:
    """Gelir/gider seçimi (yatay)."""
    kinds = [TransactionKind.EXPENSE, TransactionKind.INCOME]
    return st.radio(label, kinds, format_func=lambda kind: kind.label, horizontal=True, key=key)


# ---------------------------------------------------------------------------
# Kartlar, çubuklar, notlar
# ---------------------------------------------------------------------------
def _delta_text(current: int, previous: int) -> str | None:
    change = compute_change(current, previous)
    if change.is_new:
        return "yeni"
    if change.ratio is None:
        return None
    return format_percent(change.ratio, signed=True)


def summary_cards(
    summary: MonthlySummary, previous: MonthlySummary, comparison: str = "geçen aya göre"
) -> None:
    """Gelir, gider, net ve tasarruf oranı kartları (önceki döneme göre değişimle).

    Net, eksiden artıya geçebildiği için yüzdeyle değil tutar farkıyla
    karşılaştırılır; aksi hâlde "-%198" gibi anlamsız oranlar çıkar.
    """
    columns = st.columns(4)
    columns[0].metric(
        "Gelir",
        format_amount(summary.income),
        _delta_text(summary.income, previous.income),
        border=True,
    )
    columns[1].metric(
        "Gider",
        format_amount(summary.expense),
        _delta_text(summary.expense, previous.expense),
        delta_color="inverse",
        border=True,
    )
    columns[2].metric(
        "Kalan",
        format_amount(summary.net, signed=True),
        format_amount(summary.net - previous.net, signed=True),
        border=True,
    )
    rate, previous_rate = summary.savings_rate, previous.savings_rate
    delta = None
    if rate is not None and previous_rate is not None:
        points = (rate - previous_rate) * 100
        sign = "+" if points >= 0 else "-"
        delta = f"{sign}{abs(points):.1f} puan".replace(".", ",")
    columns[3].metric(
        "Tasarruf oranı",
        format_percent(rate) if rate is not None else "—",
        delta,
        border=True,
        help="Kalan / gelir. O ay gelir yoksa hesaplanamaz.",
    )
    st.caption(f"Kartlardaki değişimler {comparison}.")


def budget_bars(statuses: list[BudgetStatus], categories: dict[str, Category]) -> None:
    """Kategori bütçe çubukları: renk noktası, harcanan/limit, kalan ya da aşım."""
    if not statuses:
        note(
            "Bu ay için bütçe yok",
            "Bütçeler sayfasından kategorilere aylık limit koyabilirsin.",
            "neutral",
        )
        return
    rows = []
    for status in statuses:
        category = categories.get(status.category_id)
        dot = category.color if category else MUTED
        width = min(status.ratio, Decimal(1)) * 100
        if status.level is BudgetLevel.OVER:
            remark = (
                f'<div class="pp-budget-note over">{format_amount(-status.remaining)} aşıldı</div>'
            )
        else:
            remark = (
                f'<div class="pp-budget-note">{format_percent(status.ratio)} kullanıldı · '
                f"{format_amount(status.remaining)} kaldı</div>"
            )
        rows.append(
            '<div><div class="pp-budget-head">'
            f'<span class="pp-dot" style="background:{dot}"></span>'
            f'<span class="pp-budget-name">'
            f"{html.escape(category_name(categories, status.category_id))}</span>"
            f'<span class="pp-budget-amount">{format_amount(status.spent)} / '
            f"{format_amount(status.limit)}</span></div>"
            f'<div class="pp-track"><div class="pp-fill" style="width:{width:.1f}%;'
            f'background:{LEVEL_COLORS[status.level]}"></div></div>{remark}</div>'
        )
    st.markdown(f'<div class="pp-budget">{"".join(rows)}</div>', unsafe_allow_html=True)


def note(title: str, body: str = "", tone: str = "info", tag: str | None = None) -> None:
    """Sol kenarı renkli, simgeli, sade bir not kartı (``body`` boşsa yalnızca başlık)."""
    label, accent, wash = TONES[tone]
    body_html = f'<div class="pp-note-body">{html.escape(body)}</div>' if body else ""
    st.markdown(
        f'<div class="pp-note" style="--pp-accent:{accent};--pp-wash:{wash}">'
        f'<div class="pp-note-tag" lang="tr">{tone_icon(tone)}'
        f"<span>{html.escape(tag or label)}</span></div>"
        f'<div class="pp-note-title">{html.escape(title)}</div>{body_html}</div>',
        unsafe_allow_html=True,
    )


def insight_box(insight: Insight) -> None:
    """Öneriyi önem derecesine uygun tonda bir not kartı olarak gösterir."""
    note(insight.title, insight.message, SEVERITY_TONES[insight.severity])


def system_warnings(services: ServiceContainer, *, include_cpi: bool = True) -> None:
    """Yedekten kurtarma, okunamayan dosya ve örnek TÜFE gibi sistem uyarıları."""
    for message in services.repo.warnings:
        note("Veri dosyası", message, "warning")
    if include_cpi and services.inflation.get_cpi().is_sample:
        note("Örnek TÜFE verisi", SAMPLE_CPI_WARNING, "warning", tag="Örnek veri")


# ---------------------------------------------------------------------------
# Tablolar
# ---------------------------------------------------------------------------
def transactions_frame(
    transactions: list[Transaction], categories: dict[str, Category]
) -> pd.DataFrame:
    """İşlemleri gösterim için biçimlendirilmiş bir tabloya çevirir."""
    label = category_formatter(categories)
    return pd.DataFrame(
        {
            "Tarih": [format_date(tx.date) for tx in transactions],
            "Kategori": [label(tx.category_id) for tx in transactions],
            "Açıklama": [tx.description for tx in transactions],
            "Tutar": [
                format_amount(tx.amount if tx.kind is TransactionKind.INCOME else -tx.amount)
                for tx in transactions
            ],
            "Ödeme": [tx.payment_method.label for tx in transactions],
            "Kaynak": [tx.source.label for tx in transactions],
        }
    )


# ---------------------------------------------------------------------------
# Onay
# ---------------------------------------------------------------------------
def confirm_action(
    key: str, label: str, prompt: str, *, confirm_label: str = "Evet, eminim"
) -> bool:
    """İki adımlı onay: önce düğme, sonra "emin misin?" sorusu.

    Returns:
        Kullanıcı onayladığı turda ``True``.
    """
    pending_key = f"confirm_{key}"
    if not st.session_state.get(pending_key):
        if st.button(label, key=f"{key}_ask"):
            st.session_state[pending_key] = True
            st.rerun()
        return False
    note(prompt, tone="critical", tag="Onay gerekiyor")
    yes, no = st.columns(2)
    if yes.button(confirm_label, key=f"{key}_yes", type="primary"):
        st.session_state[pending_key] = False
        return True
    if no.button("Vazgeç", key=f"{key}_no"):
        st.session_state[pending_key] = False
        st.rerun()
    return False
