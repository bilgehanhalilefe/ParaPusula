"""Analiz: kategori dağılımı, trendler, harcama alışkanlıkları, tahmin ve enflasyon."""

from decimal import Decimal

import pandas as pd
import streamlit as st

from parapusula.config import SAMPLE_CPI_WARNING
from parapusula.models import Category
from parapusula.services.analysis import (
    category_change_table,
    category_month_table,
    category_totals,
    daily_heatmap,
    monthly_summaries,
    top_expenses,
    weekday_averages,
    weekend_ratio,
)
from parapusula.services.anomaly import detect_monthly_anomalies, detect_transaction_anomalies
from parapusula.services.container import ServiceContainer
from parapusula.services.forecast import next_month_forecast
from parapusula.services.inflation import build_real_series, describe_real_change, real_change
from parapusula.utils.dates import (
    add_months,
    format_date,
    format_month,
    month_end,
    month_key,
    month_range,
    month_start,
)
from parapusula.utils.money import format_amount, format_percent
from ui import charts
from ui.components import (
    available_months,
    category_name,
    distribution_bars,
    month_select,
    note,
    page_header,
    right_aligned,
    system_warnings,
)
from ui.state import get_services, ui_errors
from ui.theme import GREEN, RED

PERIOD_OPTIONS = {3: "Son 3 ay", 6: "Son 6 ay", 12: "Son 12 ay"}
UP_STYLE = f"color: {RED}; font-weight: 600"
DOWN_STYLE = f"color: {GREEN}; font-weight: 600"


def _names(categories: dict[str, Category], ids: pd.Index) -> list[str]:
    return [category_name(categories, c) for c in ids]


def _change_style(value: object) -> str:
    if isinstance(value, Decimal) and value > 0:
        return UP_STYLE
    if isinstance(value, Decimal) and value < 0:
        return DOWN_STYLE
    return ""


def _change_text(value: object) -> str:
    return format_percent(value, signed=True) if isinstance(value, Decimal) else "—"


def category_section(services: ServiceContainer, months: list[str]) -> None:
    """Kategori dağılımı, kategori × ay tablosu ve değişim tablosu."""
    frame = services.frame()
    categories = services.categories.category_map()
    month = months[-1]
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader(f"{format_month(month)} dağılımı")
        totals = category_totals(frame, month)
        if totals:
            distribution_bars(totals, categories)
        else:
            st.caption("Bu ay gider yok.")
    with right:
        st.subheader("Aylık gelir, gider ve net")
        st.plotly_chart(charts.monthly_trend(monthly_summaries(frame, months)), key="trend")

    table = category_month_table(frame, months)
    if table.empty:
        return
    labels = {m: format_month(m, short=True) for m in months}
    st.subheader("Kategori × ay")
    amounts = table.copy()
    amounts.index = _names(categories, table.index)
    st.dataframe(amounts.rename(columns=labels).style.format(format_amount))
    if len(months) > 1:
        st.subheader("Geçen aya göre değişim")
        st.caption("Kırmızı artış, yeşil azalış. Çizgi (—), geçen ay harcama olmadığını gösterir.")
        changes = category_change_table(table)
        changes.index = _names(categories, table.index)
        styled = changes.rename(columns=labels).style.map(_change_style).format(_change_text)
        st.dataframe(styled)


def habits_section(services: ServiceContainer, months: list[str]) -> None:
    """Haftanın günleri, ısı haritası ve en büyük harcamalar."""
    frame = services.frame()
    categories = services.categories.category_map()
    start = month_start(months[0])
    end = min(month_end(months[-1]), services.today())
    st.caption(
        f"{format_date(start)} – {format_date(end)} arası. Kira ve abonelik gibi düzenli ödemeler "
        "günlük alışkanlıkları çarpıtmasın diye bu bölümde hariç tutulur. Haftalık ortalamalara "
        "tek seferlik büyük harcamalar da katılmaz."
    )
    stats = weekday_averages(frame, start, end)
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Haftanın günlerine göre ortalama")
        st.plotly_chart(charts.weekday_chart(stats), key="weekday")
        ratio = weekend_ratio(stats)
        if ratio is not None:
            st.markdown(
                f"Hafta sonu günlük ortalaman hafta içinin **{format_percent(ratio)}** kadarı."
            )
    with right:
        st.subheader("Günlük harcama ısı haritası")
        heat_start = max(start, month_start(add_months(months[-1], -2)))
        st.plotly_chart(charts.heatmap_chart(daily_heatmap(frame, heat_start, end)), key="heat")
    st.subheader("En büyük 10 harcama")
    top = top_expenses(frame, start, end)
    if top.empty:
        st.caption("Bu dönemde gider yok.")
        return
    st.dataframe(
        pd.DataFrame(
            {
                "Tarih": [format_date(d.date()) for d in top["date"]],
                "Kategori": _names(categories, pd.Index(top["category_id"])),
                "Açıklama": top["description"].tolist(),
                "Tutar": [format_amount(int(a)) for a in top["amount"]],
            }
        ),
        hide_index=True,
        column_config=right_aligned("Tutar"),
    )


def forecast_section(services: ServiceContainer, months: list[str]) -> None:
    """Tasarruf oranı trendi ve gelecek ay tahmini."""
    frame = services.frame()
    categories = services.categories.category_map()
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Tasarruf oranı")
        st.plotly_chart(charts.savings_rate_chart(monthly_summaries(frame, months)), key="rate")
    with right:
        current = month_key(services.today())
        forecast = next_month_forecast(frame, services.recurring.list_rules(), current)
        st.subheader(f"{format_month(forecast.month)} tahmini")
        if not forecast.has_enough_data:
            st.caption("Tahmin için en az iki tam aylık veri gerekiyor.")
            return
        st.metric("Tahmini toplam gider", format_amount(forecast.total))
        st.plotly_chart(charts.forecast_chart(forecast, categories), key="forecast")
        used = ", ".join(format_month(m, short=True) for m in forecast.months_used)
        st.caption(
            f"Bu bir tahmin. Son tam ayların ({used}) ağırlıklı ortalaması "
            "(en yeni ay en ağır) ve düzenli ödemeler kullanıldı."
        )


def inflation_section(services: ServiceContainer, months: list[str]) -> None:
    """Nominal ve reel harcama karşılaştırması."""
    cpi = services.inflation.get_cpi()
    if not cpi.values:
        st.caption("TÜFE verisi yok. Ayarlar sayfasından ekleyebilirsin.")
        return
    if cpi.is_sample:
        note("Örnek TÜFE verisi", SAMPLE_CPI_WARNING, "warning", tag="Örnek veri")
    # Yarım kalan ay, aylık toplamı henüz eksik olduğu için karşılaştırmaya katılmaz.
    current = month_key(services.today())
    complete = [m for m in months if m < current]
    if len(complete) < 2:
        st.caption("Enflasyon karşılaştırması için en az iki tamamlanmış ay gerekiyor.")
        return
    nominal = {s.month: s.expense for s in monthly_summaries(services.frame(), complete)}
    cpi_months = sorted(cpi.values, reverse=True)
    default = max((m for m in cpi_months if m <= months[-1]), default=cpi_months[0])
    base = st.selectbox(
        "Baz ay (reel tutarlar bu ayın fiyatlarıyla)",
        cpi_months,
        index=cpi_months.index(default),
        format_func=format_month,
        key="cpi_base",
    )
    series = build_real_series(nominal, cpi, base)
    st.plotly_chart(charts.nominal_real_chart(series), key="real")
    change = real_change(series)
    if change is not None:
        st.markdown(f"**{describe_real_change(change)}**")
    if series.missing_months:
        missing = ", ".join(format_month(m) for m in series.missing_months)
        st.caption(f"TÜFE verisi olmayan aylar reel hesaba katılmadı: {missing}.")
    st.caption(
        f"Kaynak: {cpi.source}. Reel tutar = nominal × TÜFE(baz ay) / TÜFE(o ay). "
        "İçinde bulunulan ay tamamlanmadığı için gösterilmez."
    )


def anomaly_section(services: ServiceContainer, months: list[str]) -> None:
    """Olağandışı işlemler ve kategori ayları."""
    frame = services.frame()
    categories = services.categories.category_map()
    start = month_start(months[0])
    end = min(month_end(months[-1]), services.today())
    items = detect_transaction_anomalies(frame, start, end)
    monthly = detect_monthly_anomalies(frame, months)
    if not items and not monthly:
        note("Her şey olağan", "Bu dönemde olağandışı bir harcama görünmüyor.", "neutral")
    for item in items:
        name = category_name(categories, item.category_id)
        note(
            f"{item.description or name}, {format_amount(item.amount)}",
            f"{format_date(item.date)}, {name}. Bu kategoride tipik harcama "
            f"{format_amount(int(item.check.median))} civarında.",
            "warning",
            tag="Olağandışı işlem",
        )
    for anomaly in monthly:
        name = category_name(categories, anomaly.category_id)
        note(
            f"{name}, {format_month(anomaly.month)}",
            f"Ay toplamı {format_amount(anomaly.total)}; önceki ayların ortalaması "
            f"{format_amount(int(anomaly.mean))}.",
            "warning",
            tag="Olağandışı ay",
        )
    st.caption(
        "İşlemler kategorinin son 6 ayına göre robust z-skoru (medyan ve MAD) ile, "
        "aylık toplamlar ortalama + 2 standart sapma ile karşılaştırılır."
    )


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header("Analiz")
    system_warnings(services, include_cpi=False)
    if not services.has_transactions():
        st.caption("Analiz için önce birkaç işlem eklemelisin.")
        return
    first, second, third = st.columns([3, 3, 2], vertical_alignment="bottom")
    current = month_key(services.today())
    with first:
        end_month = month_select("Son ay", available_months(services), "analysis_month", current)
    with second:
        count = st.selectbox(
            "Dönem", list(PERIOD_OPTIONS), index=1, format_func=PERIOD_OPTIONS.get, key="period"
        )
    third.download_button(
        "Raporu indir (PDF)",
        data=lambda: services.monthly_report(end_month),
        file_name=f"parapusula-rapor-{end_month}.pdf",
        mime="application/pdf",
        icon=":material/download:",
        on_click="ignore",
        width="stretch",
    )
    months = month_range(add_months(end_month, -(count - 1)), end_month)
    tabs = st.tabs(["Kategoriler", "Alışkanlıklar", "Tahmin", "Enflasyon", "Olağandışı"])
    sections = [
        category_section,
        habits_section,
        forecast_section,
        inflation_section,
        anomaly_section,
    ]
    for tab, section in zip(tabs, sections, strict=True):
        with tab, ui_errors():
            section(services, months)


with ui_errors():
    render()
