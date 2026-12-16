"""Panel: ayın özeti, bütçe durumu, ay sonu tahmini, en önemli öneriler."""

import streamlit as st

from parapusula.config import DASHBOARD_TOP_INSIGHTS, RECENT_TRANSACTION_COUNT, UPCOMING_DAYS
from parapusula.demo import install_demo_data
from parapusula.services.analysis import category_totals, monthly_summary
from parapusula.services.container import ServiceContainer
from parapusula.services.forecast import month_end_forecast
from parapusula.utils.dates import format_date, format_month, month_key, previous_month
from parapusula.utils.money import format_amount
from ui import charts
from ui.components import (
    available_months,
    budget_bars,
    insight_box,
    month_select,
    page_header,
    summary_cards,
    system_warnings,
    transactions_frame,
)
from ui.state import flash, get_services, reset_services, show_flash, ui_errors


def welcome(services: ServiceContainer) -> None:
    """Hiç veri yokken gösterilen karşılama ekranı."""
    st.title("🧭 ParaPusula'ya hoş geldin!")
    st.markdown(
        "ParaPusula, kısıtlı bir bütçeyle yaşayan üniversite öğrencileri için üç soruya "
        "cevap verir:\n\n"
        "1. **Param nereye gidiyor?** — kategori bazlı kayıt ve analiz\n"
        "2. **Ay sonunu getirebilecek miyim?** — bütçe limitleri ve ay sonu tahmini\n"
        "3. **Nereden kısabilirim?** — otomatik öneriler"
    )
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("🎬 Demo ile keşfet")
        st.write(
            "Bilgisayar mühendisliği öğrencisi Ayşe'nin son 6 ayına ait örnek veriyi yükle; "
            "bütün sayfalar dolu görünsün."
        )
        if st.button("Demo verisini yükle", type="primary", key="welcome_demo"):
            with ui_errors():
                install_demo_data(services.repo)
                reset_services()
                flash("Demo verisi yüklendi. Ayşe'nin bütçesine hoş geldin!")
                st.rerun()
    with right.container(border=True):
        st.subheader("✍️ Kendi verinle başla")
        st.write("İlk işlemini ekleyerek ya da banka ekstreni içe aktararak başlayabilirsin.")
        st.page_link("ui/pages/islemler.py", label="İşlem ekle", icon="➕")
        st.page_link("ui/pages/ice_aktar.py", label="Ekstre içe aktar", icon="📥")


def forecast_card(services: ServiceContainer) -> None:
    """İçinde bulunulan ay için ay sonu tahmin kartı."""
    today = services.today()
    forecast = month_end_forecast(services.frame(), services.recurring.list_rules(), today)
    with st.container(border=True):
        st.subheader("🔮 Ay sonu tahmini")
        first, second = st.columns(2)
        first.metric("Tahmini toplam gider", format_amount(forecast.projected_expense))
        second.metric("Tahmini net", format_amount(forecast.projected_net, signed=True))
        if forecast.projected_net < 0:
            st.error(
                f"Bu hızla ay sonunu **{format_amount(-forecast.projected_net)}** açıkla "
                "kapatacaksın."
            )
        else:
            st.success(
                f"Bu hızla ay sonunu **{format_amount(forecast.projected_net)}** artıyla "
                "kapatacaksın."
            )
        note = " (ilk günler olduğu için son 3 ayın ortalaması kullanıldı)"
        st.caption(
            f"Günlük değişken harcama hızı: {format_amount(int(forecast.daily_rate))}"
            f"{note if forecast.used_fallback else ''}. Kalan gün: {forecast.remaining_days}. "
            f"Düzenli giderler: {format_amount(forecast.recurring_expense)}."
        )


def render() -> None:
    """Paneli çizer."""
    services = get_services()
    show_flash()
    if not services.has_transactions():
        welcome(services)
        return

    page_header("🏠 Panel", "Bu ay nasıl gidiyor? Üç sorunun kısa cevabı burada.")
    system_warnings(services)
    current = month_key(services.today())
    month = month_select("Ay", available_months(services), "panel_month", current)

    frame = services.frame()
    categories = services.categories.category_map()
    summary = monthly_summary(frame, month)
    if month == current:
        # Yarım kalan ay, geçen ayın tamamıyla değil aynı dönemiyle karşılaştırılır.
        day = services.today().day
        previous = monthly_summary(frame, previous_month(month), until_day=day)
        summary_cards(summary, previous, f"geçen ayın ilk {day} gününe göre")
    else:
        summary_cards(summary, monthly_summary(frame, previous_month(month)))

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader(f"🎯 Bütçe durumu — {format_month(month)}")
        budget_bars(services.budgets.statuses(month), categories)
        totals = category_totals(frame, month)
        if totals:
            st.subheader("💸 Param nereye gitti?")
            st.plotly_chart(charts.category_donut(totals, categories), key="panel_donut")
    with right:
        if month == current:
            forecast_card(services)
        st.subheader("💡 En önemli öneriler")
        insights = services.insights(month)[:DASHBOARD_TOP_INSIGHTS]
        if not insights:
            st.success("Bu ay için dikkat çeken bir durum yok. Böyle devam!")
        for insight in insights:
            insight_box(insight)
        st.page_link("ui/pages/oneriler.py", label="Bütün öneriler", icon="➡️")

    upcoming_col, recent_col = st.columns([2, 3], gap="large")
    with upcoming_col:
        st.subheader(f"📅 Önümüzdeki {UPCOMING_DAYS} gün")
        upcoming = services.recurring.upcoming(UPCOMING_DAYS)
        if not upcoming:
            st.caption("Yaklaşan düzenli ödeme yok.")
        for item in upcoming:
            sign = "+" if item.rule.kind.value == "income" else "-"
            st.markdown(
                f"**{format_date(item.day)}** — {item.rule.name}: "
                f"{sign}{format_amount(item.rule.amount)}"
            )
    with recent_col:
        st.subheader(f"🧾 Son {RECENT_TRANSACTION_COUNT} işlem")
        recent = services.transactions.recent(RECENT_TRANSACTION_COUNT)
        st.dataframe(transactions_frame(recent, categories), hide_index=True)


with ui_errors():
    render()
