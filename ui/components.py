"""Ortak arayüz bileşenleri: başlıklar, özet şeridi, çubuklar, notlar, tablolar.

Çubuklar ve notlar Streamlit'in hazır kutuları yerine küçük HTML
parçalarıyla çizilir (stiller ``ui/theme.py`` içinde). Kullanıcıdan gelen her
metin (kategori adı, açıklama) HTML'e konmadan önce ``html.escape`` ile
kaçırılır.
"""

import hashlib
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
from ui.theme import AMBER, INK, MUTED, RED

LEVEL_COLORS = {BudgetLevel.OK: INK, BudgetLevel.WARNING: AMBER, BudgetLevel.OVER: RED}
LEVEL_LABELS = {
    BudgetLevel.OK: "Yolunda",
    BudgetLevel.WARNING: "Sınıra yakın",
    BudgetLevel.OVER: "Aşıldı",
}

# Notların tonları: (etiket, ui/theme.py içindeki renk değişkeni)
TONES = {
    "critical": ("Kritik", "--pp-red"),
    "warning": ("Uyarı", "--pp-amber"),
    "info": ("Bilgi", "--pp-blue"),
    "positive": ("Olumlu", "--pp-green"),
    "neutral": ("Not", "--pp-soft"),
}
# Notlardaki tek renkli simgeler (16×16, çizgi notun rengini alır).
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
def page_header(title: str, lead: str | None = None) -> None:
    """Sayfa başlığı ve isteğe bağlı kısa açıklama."""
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


def kind_selector(
    key: str, label: str = "Tür", default: TransactionKind = TransactionKind.EXPENSE
) -> TransactionKind:
    """Gelir/gider seçimi (yatay). Düzenleme formları kaydın türünü ``default`` olarak verir."""
    kinds = [TransactionKind.EXPENSE, TransactionKind.INCOME]
    return st.radio(
        label,
        kinds,
        index=kinds.index(default),
        format_func=lambda kind: kind.label,
        horizontal=True,
        key=key,
    )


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
    """Gelir, gider, net ve tasarruf oranı şeridi (önceki döneme göre değişimle).

    Net, eksiden artıya geçebildiği için yüzdeyle değil tutar farkıyla
    karşılaştırılır; aksi hâlde "-%198" gibi anlamsız oranlar çıkar.
    """
    columns = st.columns(4)
    columns[0].metric(
        "Gelir",
        format_amount(summary.income),
        _delta_text(summary.income, previous.income),
    )
    columns[1].metric(
        "Gider",
        format_amount(summary.expense),
        _delta_text(summary.expense, previous.expense),
        delta_color="inverse",
    )
    columns[2].metric(
        "Kalan",
        format_amount(summary.net, signed=True),
        format_amount(summary.net - previous.net, signed=True),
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
        help="Kalan / gelir. O ay gelir yoksa hesaplanamaz.",
    )
    st.caption(f"Değişimler {comparison}.")


def _track(ratio: Decimal, color: str, marker: Decimal | None = None) -> str:
    """Oran çubuğu; ``marker`` verilirse o noktaya ince bir işaret konur."""
    width = min(max(ratio, Decimal(0)), Decimal(1)) * 100
    mark = f'<div class="pp-mark" style="left:{marker * 100:.1f}%"></div>' if marker else ""
    return (
        f'<div class="pp-track"><div class="pp-fill" style="width:{width:.1f}%;'
        f'background:{color}"></div>{mark}</div>'
    )


def bar_row(name: str, amount: str, track: str, remark: str = "", swatch: str = "") -> str:
    """Ad, tutar ve oran çubuğundan oluşan tek satır (HTML)."""
    chip = f'<span class="pp-swatch" style="background:{swatch}"></span>' if swatch else ""
    return (
        f'<div class="pp-bar"><div class="pp-bar-head">{chip}'
        f'<span class="pp-bar-name">{html.escape(name)}</span>'
        f'<span class="pp-bar-amount">{amount}</span></div>{track}{remark}</div>'
    )


def show_bars(rows: list[str]) -> None:
    """``bar_row`` satırlarını sayfaya yazar."""
    st.markdown(f'<div class="pp-bars">{"".join(rows)}</div>', unsafe_allow_html=True)


def budget_bars(
    statuses: list[BudgetStatus],
    categories: dict[str, Category],
    elapsed: Decimal | None = None,
) -> None:
    """Kategori bütçe çubukları: harcanan/limit, kalan ya da aşım.

    Args:
        statuses: Bütçe durumları.
        categories: Kategori sözlüğü.
        elapsed: İçinde bulunulan ayın geçen kısmı (0-1). Verilirse çubuklarda
            bugünün yeri işaretlenir; dolgu işareti geçtiyse harcama aydan hızlıdır.
    """
    if not statuses:
        note(
            "Bu ay için bütçe yok",
            "Bütçeler sayfasından kategorilere aylık limit koyabilirsin.",
            "neutral",
        )
        return
    rows = []
    for status in statuses:
        if status.level is BudgetLevel.OVER:
            remark = (
                f'<div class="pp-bar-note over">Limit {format_amount(-status.remaining)} '
                "aşıldı</div>"
            )
        else:
            remark = (
                f'<div class="pp-bar-note">{format_amount(status.remaining)} kaldı, '
                f"{format_percent(status.ratio)} kullanıldı</div>"
            )
        rows.append(
            bar_row(
                category_name(categories, status.category_id),
                f"{format_amount(status.spent)} / {format_amount(status.limit)}",
                _track(status.ratio, LEVEL_COLORS[status.level], elapsed),
                remark,
            )
        )
    show_bars(rows)
    if elapsed is not None:
        st.caption("Çubuktaki dik çizgi bugünü gösterir. Dolgu çizgiyi geçtiyse aydan hızlısın.")


def distribution_bars(totals: dict[str, int], categories: dict[str, Category]) -> None:
    """Kategori dağılımı: en çok harcanandan en aza sıralı çubuklar."""
    whole, largest = sum(totals.values()), max(totals.values())
    rows = []
    for category_id, amount in sorted(totals.items(), key=lambda item: item[1], reverse=True):
        category = categories.get(category_id)
        share = format_percent(Decimal(amount) / whole)
        rows.append(
            bar_row(
                category_name(categories, category_id),
                f"{format_amount(amount)} ({share})",
                _track(Decimal(amount) / largest, INK),
                swatch=category.color if category else MUTED,
            )
        )
    show_bars(rows)


def month_progress_bars(elapsed: Decimal, days: str, spent: int, income: int) -> None:
    """Ayın ve paranın ne kadarının gittiğini alt alta gösterir."""
    ratio = Decimal(spent) / income if income else Decimal(1)
    show_bars(
        [
            bar_row("Geçen gün", days, _track(elapsed, MUTED)),
            bar_row(
                "Harcanan para",
                f"{format_amount(spent)} / {format_amount(income)}",
                _track(ratio, RED if ratio > 1 else INK),
            ),
        ]
    )


def note(title: str, body: str = "", tone: str = "info", tag: str | None = None) -> None:
    """Simgeli kısa not (``body`` boşsa yalnızca başlık).

    ``tag`` verilirse başlığın önüne yazılır; verilmezse ton yalnızca simgeyle
    ve ekran okuyucular için gizli etiketle belirtilir.
    """
    label, variable = TONES[tone]
    body_html = f'<div class="pp-note-body">{html.escape(body)}</div>' if body else ""
    tag_html = f'<span class="pp-note-tag">{html.escape(tag)}:</span> ' if tag else ""
    st.markdown(
        f'<div class="pp-note" style="--pp-tone:var({variable})">'
        f'<span role="img" aria-label="{label}">{tone_icon(tone)}</span>'
        f'<div><div class="pp-note-title">{tag_html}{html.escape(title)}</div>{body_html}</div>'
        "</div>",
        unsafe_allow_html=True,
    )


def insight_box(insight: Insight) -> None:
    """Öneriyi önem derecesine uygun tonda bir not olarak gösterir."""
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


def selection_key(name: str, ids: list[str]) -> str:
    """Satır seçilebilen tablonun anahtarı; satırlar değişince seçim sıfırlanır.

    Streamlit seçimi satır numarasıyla hatırlar. Anahtar sabit olsaydı bir kayıt
    silindiğinde ya da liste yeniden sıralandığında seçim başka bir kayda kayardı.
    """
    digest = hashlib.sha256("|".join(ids).encode("utf-8")).hexdigest()[:16]
    return f"{name}_{digest}"


def right_aligned(*columns: str) -> dict[str, object]:
    """Tutar sütunlarını sağa yaslayan ``column_config``; basamaklar alt alta gelir."""
    return {name: st.column_config.TextColumn(alignment="right") for name in columns}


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
