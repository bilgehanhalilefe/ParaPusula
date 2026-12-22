"""Özet: ayın durumu, bütçeler, ay sonu tahmini ve en önemli öneriler."""

import html
from decimal import Decimal

import streamlit as st

from parapusula.config import DASHBOARD_TOP_INSIGHTS, RECENT_TRANSACTION_COUNT, UPCOMING_DAYS
from parapusula.demo import install_demo_data
from parapusula.enums import TransactionKind
from parapusula.services.allowance import DailyAllowance
from parapusula.services.analysis import category_totals, monthly_summary
from parapusula.services.container import ServiceContainer
from parapusula.services.forecast import MonthEndForecast
from parapusula.utils.dates import (
    days_in_month,
    format_date,
    format_date_long,
    month_key,
    previous_month,
)
from parapusula.utils.money import format_amount, round_to_kurus
from ui.components import (
    available_months,
    budget_bars,
    distribution_bars,
    insight_box,
    month_progress_bars,
    month_select,
    note,
    page_header,
    right_aligned,
    summary_cards,
    system_warnings,
    transactions_frame,
)
from ui.state import flash, get_services, reset_services, show_flash, ui_errors


def welcome(services: ServiceContainer) -> None:
    """Hiç veri yokken gösterilen karşılama ekranı."""
    page_header(
        "Paran nereye gidiyor, biliyor musun?",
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


def today_section(services: ServiceContainer) -> None:
    """Bugünün harcama payı ve ay sonu tahmini."""
    allowance = services.daily_allowance()
    forecast = services.month_end_forecast()
    left, right = st.columns([3, 2], gap="large")
    with left:
        _allowance_text(allowance)
    with right:
        days = forecast.elapsed_days + forecast.remaining_days
        month_progress_bars(
            Decimal(forecast.elapsed_days) / days,
            f"{forecast.elapsed_days} / {days}",
            forecast.variable_expense + forecast.recurring_expense,
            forecast.projected_income,
        )
        st.markdown(_forecast_text(forecast))
        st.caption(_forecast_basis(forecast))


def _allowance_text(allowance: DailyAllowance) -> None:
    if allowance.is_exhausted:
        label, figure = "Bu ay için harcanabilir paran kalmadı", format_amount(allowance.available)
        tone = "neg"
        text = (
            "Gelirin, düzenli ödemelerini ve şimdiye kadarki harcamanı karşılamıyor. "
            "Ay sonuna kadar yalnızca zorunlu harcamalar yapmak açığı büyütmez."
        )
    elif allowance.left_today < 0:
        label, figure = "Bugünkü payını aştın", format_amount(-allowance.left_today)
        tone = "neg"
        text = (
            f"Günlük payın {format_amount(allowance.per_day)}, bugün "
            f"{format_amount(allowance.spent_today)} harcadın. Yarının payı buna göre azalır."
        )
    else:
        label, figure = "Bugün harcayabileceğin", format_amount(allowance.left_today)
        tone = ""
        spent = (
            f"bugün {format_amount(allowance.spent_today)} harcadın"
            if allowance.spent_today
            else "bugün henüz harcama yok"
        )
        text = f"Günlük payın {format_amount(allowance.per_day)}, {spent}."
    goals = ""
    if allowance.goal_reserve and not allowance.is_exhausted:
        goals = (
            f'<p class="pp-today-text">Hedeflerine bu ay {format_amount(allowance.goal_reserve)} '
            f"daha ayırırsan günlük payın {format_amount(allowance.per_day_with_goals)} olur.</p>"
        )
    st.markdown(
        f'<div class="pp-today"><div class="pp-today-label">{label}</div>'
        f'<div class="pp-today-figure {tone}">{figure}</div>'
        f'<p class="pp-today-text">{text}</p>{goals}</div>',
        unsafe_allow_html=True,
    )


def _forecast_text(forecast: MonthEndForecast) -> str:
    net = forecast.projected_net
    outcome = "açıkla" if net < 0 else "artıyla"
    return f"Bu hızla ay sonunu **{format_amount(abs(net))}** {outcome} kapatacaksın."


def _forecast_basis(forecast: MonthEndForecast) -> str:
    basis = "son üç ayın ortalaması" if forecast.used_fallback else "bu ayki hızın"
    text = (
        f"Günde {format_amount(round_to_kurus(forecast.daily_rate))} harcama ({basis}) ve "
        f"{format_amount(forecast.recurring_expense)} düzenli ödeme hesaba katıldı."
    )
    if forecast.one_off_expense:
        text += (
            f" {format_amount(forecast.one_off_expense)} tutarındaki tek seferlik harcama "
            "günlük hıza eklenmedi."
        )
    return text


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
        page_header("Bu ay nasıl gidiyor?", lead=format_date_long(today))
    with month_col:
        month = month_select("Ay", available_months(services), "panel_month", current)
    system_warnings(services, include_cpi=False)
    if month == current:
        today_section(services)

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
        elapsed = (
            Decimal(today.day) / days_in_month(today.year, today.month)
            if month == current
            else None
        )
        budget_bars(services.budgets.statuses(month), categories, elapsed)
        totals = category_totals(frame, month)
        if totals:
            st.subheader("Harcamaların dağılımı")
            distribution_bars(totals, categories)
    with right:
        st.subheader("Göze çarpanlar")
        insights = services.insights(month)[:DASHBOARD_TOP_INSIGHTS]
        if not insights:
            note("Sakin bir ay", "Bu ay için dikkat çeken bir durum görünmüyor.", "neutral")
        for insight in insights:
            insight_box(insight)
        st.page_link("ui/pages/oneriler.py", label="Bütün öneriler")

    upcoming_col, recent_col = st.columns([2, 3], gap="large")
    with upcoming_col:
        st.subheader("Yaklaşan ödemeler")
        upcoming_list(services)
    with recent_col:
        st.subheader("Son işlemler")
        recent = services.transactions.recent(RECENT_TRANSACTION_COUNT)
        st.dataframe(
            transactions_frame(recent, categories),
            hide_index=True,
            column_config=right_aligned("Tutar"),
        )


with ui_errors():
    render()
