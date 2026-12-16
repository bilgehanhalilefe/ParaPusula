"""Öneriler: içgörü motorunun ürettiği bütün öneriler, önem derecesine göre."""

import streamlit as st

from parapusula.insights import Severity
from parapusula.utils.dates import format_month, month_key
from ui.components import available_months, insight_box, month_select, page_header
from ui.state import get_services, ui_errors

SEVERITY_ORDER = [Severity.CRITICAL, Severity.WARNING, Severity.INFO, Severity.POSITIVE]


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header("💡 Öneriler", "Nereden kısabilirim? Verine bakarak hazırlanan öneriler.")
    if not services.has_transactions():
        st.info("Öneri üretebilmek için önce işlem eklemelisin.")
        return
    current = month_key(services.today())
    month = month_select("Ay", available_months(services), "insight_month", current)
    insights = services.insights(month)
    if not insights:
        st.success(f"{format_month(month)} için dikkat çeken bir durum bulunamadı.")
        return
    counts = dict.fromkeys(SEVERITY_ORDER, 0)
    for insight in insights:
        counts[insight.severity] += 1
    columns = st.columns(len(SEVERITY_ORDER))
    for column, severity in zip(columns, SEVERITY_ORDER, strict=True):
        column.metric(f"{severity.icon} {severity.label}", counts[severity], border=True)
    for severity in SEVERITY_ORDER:
        group = [insight for insight in insights if insight.severity is severity]
        if not group:
            continue
        st.subheader(f"{severity.icon} {severity.label}")
        for insight in group:
            insight_box(insight)
    st.caption(
        "Öneriler kural tabanlıdır: her kural verindeki belirli bir durumu (bütçe aşımı, "
        "olağandışı harcama, hafta sonu harcaması vb.) kontrol eder. Eşikler sabit tutarlar "
        "değil, senin gelirine ve geçmişine göre görece değerlerdir."
    )


with ui_errors():
    render()
