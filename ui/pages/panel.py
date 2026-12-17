"""Özet: ayın durumu, bütçeler, ay sonu tahmini ve en önemli öneriler."""

import html

import streamlit as st

from parapusula.config import DASHBOARD_TOP_INSIGHTS, RECENT_TRANSACTION_COUNT, UPCOMING_DAYS
from parapusula.demo import install_demo_data
from parapusula.enums import TransactionKind
from parapusula.services.analysis import category_totals, monthly_summary
from parapusula.services.container import ServiceContainer
from parapusula.services.forecast import month_end_forecast
from parapusula.utils.dates import format_date, format_date_long, month_key, previous_month
from parapusula.utils.money import format_amount, round_to_kurus
from ui import charts
from ui.components import (
    available_months,
    budget_bars,
    insight_box,
    month_select,
    note,
    page_header,
    summary_cards,
    system_warnings,
    transactions_frame,
)
from ui.state import flash, get_services, reset_services, show_flash, ui_errors


def welcome(services: ServiceContainer) -> None:
    """Hiç veri yokken gösterilen karşılama ekranı."""
    page_header(
        "Paran nereye gidiyor, biliyor musun?",
        kicker="ParaPusula",
        lead=(
            "Harcamalarını kaydet, kategorilere bütçe koy, ay sonunu nasıl getireceğini "
            "önceden gör. Veriler yalnızca bu bilgisayarda, data/ klasöründe durur."
        ),
    )
    left, right = st.columns(2, gap="large")
    with left.container(border=True):
        st.subheader("Örnek veriyle dene")
        st.write(
            "Bilgisayar mühendisliği 2. sınıf öğrencisi Ayşe'nin son altı ayı yüklenir: "
            "harçlık, KYK, hafta sonu işi, yurt, market, birkaç beklenmedik harcama."
        )
        if st.button("Demo verisini yükle", type="primary", key="welcome_demo"):
            with ui_errors():
                install_demo_data(services.repo)
                reset_services()
                flash("Ayşe'nin son altı ayı yüklendi.")
                st.rerun()
    with right.container(border=True):
        st.subheader("Kendi verinle başla")
        st.write(
            "İlk harcamanı elle girebilir ya da bankandan indirdiğin ekstreyi (CSV/XLSX) "
            "yükleyebilirsin."
        )
        st.page_link("ui/pages/islemler.py", label="İşlem ekle", icon=":material/add:")
        st.page_link("ui/pages/ice_aktar.py", label="Ekstre yükle", icon=":material/upload_file:")


def forecast_card(services: ServiceContainer) -> None:
    """İçinde bulunulan ay için ay sonu tahmin kartı."""
    forecast = month_end_forecast(
        services.frame(), services.recurring.list_rules(), services.today()
    )
    net = forecast.projected_net
    with st.container(border=True):
        net_col, expense_col = st.columns(2)
        net_col.markdown(
            f'<div class="pp-figure-label" lang="tr">Tahmini net</div>'
            f'<div class="pp-figure {"neg" if net < 0 else "pos"}">'
            f"{format_amount(net, signed=True)}</div>",
            unsafe_allow_html=True,
        )
        expense_col.markdown(
            f'<div class="pp-figure-label" lang="tr">Tahmini toplam gider</div>'
            f'<div class="pp-figure">{format_amount(forecast.projected_expense)}</div>',
            unsafe_allow_html=True,
        )
        if net < 0:
            st.write(f"Bu hızla ay sonunu **{format_amount(-net)}** açıkla kapatacaksın.")
        else:
            st.write(f"Bu hızla ay sonunu **{format_amount(net)}** artıyla kapatacaksın.")
        basis = (
            "son üç ayın ortalaması (ayın ilk günleri)"
            if forecast.used_fallback
            else "bu ayki harcama hızın"
        )
        st.caption(
            f"Günlük değişken harcama {format_amount(round_to_kurus(forecast.daily_rate))} "
            f"({basis}), {forecast.remaining_days} gün kaldı; bu ayın düzenli ödemeleri "
            f"{format_amount(forecast.recurring_expense)}."
        )


def upcoming_list(services: ServiceContainer) -> None:
    """Önümüzdeki günlerde vadesi gelecek düzenli ödemeler."""
    upcoming = services.recurring.upcoming(UPCOMING_DAYS)
    if not upcoming:
        st.caption("Önümüzdeki günlerde düzenli ödeme yok.")
        return
    rows = []
    for item in upcoming:
        income = item.rule.kind is TransactionKind.INCOME
        amount = format_amount(item.rule.amount if income else -item.rule.amount, signed=income)
        rows.append(
            f'<div class="pp-row"><span class="pp-row-date">{format_date(item.day)}</span>'
            f"<span>{html.escape(item.rule.name)}</span>"
            f'<span class="pp-row-amount {"pos" if income else ""}">{amount}</span></div>'
        )
    st.markdown(f'<div class="pp-rows">{"".join(rows)}</div>', unsafe_allow_html=True)


def render() -> None:
    """Özet sayfasını çizer."""
    services = get_services()
    show_flash()
    if not services.has_transactions():
        welcome(services)
        return

    today = services.today()
    current = month_key(today)
    title_col, month_col = st.columns([4, 1], vertical_alignment="bottom")
    with title_col:
        page_header("Bu ay nasıl gidiyor?", kicker=format_date_long(today))
    with month_col:
        month = month_select("Ay", available_months(services), "panel_month", current)
    system_warnings(services)

    frame = services.frame()
    categories = services.categories.category_map()
    summary = monthly_summary(frame, month)
    if month == current:
        # Yarım kalan ay, geçen ayın tamamıyla değil aynı dönemiyle karşılaştırılır.
        previous = monthly_summary(frame, previous_month(month), until_day=today.day)
        summary_cards(summary, previous, f"geçen ayın ilk {today.day} gününe göre")
    else:
        summary_cards(summary, monthly_summary(frame, previous_month(month)))

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Bütçeler")
        budget_bars(services.budgets.statuses(month), categories)
        totals = category_totals(frame, month)
        if totals:
            st.subheader("Harcamaların dağılımı")
            st.plotly_chart(charts.category_donut(totals, categories), key="panel_donut")
    with right:
        if month == current:
            forecast_card(services)
        st.subheader("Göze çarpanlar")
        insights = services.insights(month)[:DASHBOARD_TOP_INSIGHTS]
        if not insights:
            note("Sakin bir ay", "Bu ay için dikkat çeken bir durum görünmüyor.", "neutral")
        for insight in insights:
            insight_box(insight)
        st.page_link(
            "ui/pages/oneriler.py", label="Bütün öneriler", icon=":material/arrow_forward:"
        )

    upcoming_col, recent_col = st.columns([2, 3], gap="large")
    with upcoming_col:
        st.subheader("Yaklaşan ödemeler")
        upcoming_list(services)
    with recent_col:
        st.subheader("Son işlemler")
        recent = services.transactions.recent(RECENT_TRANSACTION_COUNT)
        st.dataframe(transactions_frame(recent, categories), hide_index=True)


with ui_errors():
    render()
