"""Kısma planı: kategorileri kısmanın ay sonuna ve hedeflere etkisi."""

from decimal import Decimal

import pandas as pd
import streamlit as st

from parapusula.services.container import ServiceContainer
from parapusula.services.forecast import typical_variable_spend
from parapusula.services.goal_service import MAX_ESTIMATE_MONTHS
from parapusula.services.planning import goal_impacts, plan_cuts
from parapusula.utils.dates import month_key
from parapusula.utils.money import format_amount
from ui.components import category_name, page_header
from ui.state import get_services, ui_errors

MAX_CATEGORIES = 6


def cut_sliders(services: ServiceContainer, typical: dict[str, int]) -> dict[str, Decimal]:
    """En çok harcanan kategoriler için kısma oranı seçimi."""
    categories = services.categories.category_map()
    cuts: dict[str, Decimal] = {}
    for category_id in list(typical)[:MAX_CATEGORIES]:
        percent = st.slider(
            f"{category_name(categories, category_id)}, ayda {format_amount(typical[category_id])}",
            min_value=0,
            max_value=100,
            value=0,
            step=5,
            format="%%%d",
            key=f"cut_{category_id}",
        )
        if percent:
            cuts[category_id] = Decimal(percent) / 100
    return cuts


def _months(value: int | None) -> str:
    if value is None:
        return "katkı yok"
    return f"{value} ay" if value <= MAX_ESTIMATE_MONTHS else "100 yıldan uzun"


def results(services: ServiceContainer, typical: dict[str, int], cuts: dict[str, Decimal]) -> None:
    """Kazanç, ay sonu ve hedef etkisi."""
    plan = plan_cuts(typical, cuts, services.month_end_forecast())
    st.metric("Ayda elinde kalacak ek para", format_amount(plan.monthly_saving))
    st.metric("Bir yılda", format_amount(plan.yearly_saving))
    st.metric(
        "Bu ayın sonunda tahmini kalan",
        format_amount(plan.net_after, signed=True),
        format_amount(plan.this_month_saving, signed=True) if plan.this_month_saving else None,
        help="Bugünden başlarsan ayın kalan günlerinde yapacağın kazanç eklenmiştir.",
    )
    impacts = goal_impacts(services.goals.all_progress(), plan.monthly_saving)
    if not impacts:
        return
    st.subheader("Hedeflere etkisi")
    st.dataframe(
        pd.DataFrame(
            {
                "Hedef": [impact.name for impact in impacts],
                "Şimdiki hızla": [_months(impact.months_before) for impact in impacts],
                "Kısarsan": [_months(impact.months_after) for impact in impacts],
            }
        ),
        hide_index=True,
    )
    st.caption("Her satır, kazancın tamamını yalnızca o hedefe ayırdığını varsayar.")


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header(
        "Kısma planı",
        lead="Bir kategoriyi kısarsan ay sonunda ve hedeflerinde ne değişir, önceden gör.",
    )
    typical = typical_variable_spend(services.frame(), month_key(services.today()))
    if not typical:
        st.caption("Plan için en az bir tam aylık harcama kaydı gerekiyor.")
        return
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Ne kadar kısacaksın?")
        cuts = cut_sliders(services, typical)
        st.caption(
            "Tutarlar son üç tam ayın ortalamasıdır. Düzenli ödemeler ve tek seferlik büyük "
            "harcamalar dahil değildir."
        )
    with right:
        st.subheader("Kazancın")
        results(services, typical, cuts)


with ui_errors():
    render()
