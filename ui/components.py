"""Ortak arayüz bileşenleri: özet kartları, ilerleme çubukları, tablolar, onay kutuları."""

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

LEVEL_ICONS = {BudgetLevel.OK: "🟢", BudgetLevel.WARNING: "🟡", BudgetLevel.OVER: "🔴"}
SEVERITY_BOXES = {
    Severity.CRITICAL: st.error,
    Severity.WARNING: st.warning,
    Severity.INFO: st.info,
    Severity.POSITIVE: st.success,
}


# ---------------------------------------------------------------------------
# Başlık ve seçiciler
# ---------------------------------------------------------------------------
def page_header(title: str, question: str | None = None) -> None:
    """Sayfa başlığı ve sayfanın cevap verdiği soru."""
    st.title(title)
    if question:
        st.caption(question)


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


def category_formatter(categories: dict[str, Category]) -> Callable[[str], str]:
    """Kategori kimliğini "🛒 Market" biçiminde gösteren fonksiyon."""

    def formatter(category_id: str) -> str:
        category = categories.get(category_id)
        if category is None:
            return category_id
        suffix = " (arşivde)" if category.archived else ""
        return f"{category.label}{suffix}"

    return formatter


def kind_selector(key: str, label: str = "Tür") -> TransactionKind:
    """Gelir/gider seçimi (yatay)."""
    kinds = [TransactionKind.EXPENSE, TransactionKind.INCOME]
    return st.radio(label, kinds, format_func=lambda kind: kind.label, horizontal=True, key=key)


# ---------------------------------------------------------------------------
# Kartlar ve çubuklar
# ---------------------------------------------------------------------------
def _delta_text(current: int, previous: int, comparison: str) -> str | None:
    change = compute_change(current, previous)
    if change.is_new:
        return "yeni"
    if change.ratio is None:
        return None
    return f"{format_percent(change.ratio, signed=True)} {comparison}"


def summary_cards(
    summary: MonthlySummary, previous: MonthlySummary, comparison: str = "geçen aya göre"
) -> None:
    """Gelir, gider, net ve tasarruf oranı kartları (önceki döneme göre değişimle).

    Net, eksiden artıya geçebildiği için yüzdeyle değil tutar farkıyla
    karşılaştırılır; aksi hâlde "-%198" gibi anlamsız oranlar çıkar.
    """
    columns = st.columns(4)
    columns[0].metric(
        "Toplam gelir",
        format_amount(summary.income),
        _delta_text(summary.income, previous.income, comparison),
        border=True,
    )
    columns[1].metric(
        "Toplam gider",
        format_amount(summary.expense),
        _delta_text(summary.expense, previous.expense, comparison),
        delta_color="inverse",
        border=True,
    )
    columns[2].metric(
        "Net",
        format_amount(summary.net, signed=True),
        f"{format_amount(summary.net - previous.net, signed=True)} {comparison}",
        border=True,
    )
    rate, previous_rate = summary.savings_rate, previous.savings_rate
    delta = None
    if rate is not None and previous_rate is not None:
        points = (rate - previous_rate) * 100
        sign = "+" if points >= 0 else "-"
        delta = f"{sign}{abs(points):.1f} puan {comparison}".replace(".", ",")
    columns[3].metric(
        "Tasarruf oranı",
        format_percent(rate) if rate is not None else "hesaplanamaz",
        delta,
        border=True,
        help="Net / gelir. Gelir yoksa hesaplanamaz.",
    )


def budget_bars(statuses: list[BudgetStatus], categories: dict[str, Category]) -> None:
    """Kategori bütçe ilerleme çubukları (yeşil / sarı / kırmızı)."""
    if not statuses:
        st.info("Bu ay için bütçe tanımlanmamış. Bütçeler sayfasından limit belirleyebilirsin.")
        return
    for status in statuses:
        category = categories.get(status.category_id)
        name = category.label if category else status.category_id
        text = (
            f"{LEVEL_ICONS[status.level]} **{name}** — {format_amount(status.spent)} / "
            f"{format_amount(status.limit)} ({format_percent(status.ratio)})"
        )
        st.markdown(text)
        st.progress(float(min(status.ratio, Decimal(1))))


def insight_box(insight: Insight) -> None:
    """İçgörüyü önem derecesine uygun renkli bir kutuda gösterir."""
    box = SEVERITY_BOXES[insight.severity]
    box(f"**{insight.title}**  \n{insight.message}", icon=insight.severity.icon)


def system_warnings(services: ServiceContainer, *, include_cpi: bool = True) -> None:
    """Yedekten kurtarma, okunamayan dosya ve örnek TÜFE gibi sistem uyarıları."""
    for message in services.repo.warnings:
        st.warning(message, icon="🛟")
    if include_cpi and services.inflation.get_cpi().is_sample:
        st.info(SAMPLE_CPI_WARNING, icon="ℹ️")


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
            "Tür": [tx.kind.label for tx in transactions],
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
    st.warning(prompt, icon="⚠️")
    yes, no = st.columns(2)
    if yes.button(confirm_label, key=f"{key}_yes", type="primary"):
        st.session_state[pending_key] = False
        return True
    if no.button("Vazgeç", key=f"{key}_no"):
        st.session_state[pending_key] = False
        st.rerun()
    return False
