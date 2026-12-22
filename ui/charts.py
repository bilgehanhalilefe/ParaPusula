"""Plotly grafik fonksiyonları.

* Renkler ``ui/theme.py`` içindeki tek renk ailesinden gelir; kırmızı yalnızca
  aşım ve net tutar için kullanılır.
* ``separators=",."`` ile eksenlerde Türkçe sayı biçimi kullanılır.
* Üzerine gelince çıkan etiketlerde tutar, ``format_amount`` ile hazırlanmış
  "1.234,56 ₺" metni olarak gösterilir (``customdata``).
* Tutarlar yalnızca çizim için ``to_display_float`` ile TL'ye çevrilir.
"""

from decimal import Decimal

import pandas as pd
import plotly.graph_objects as go

from parapusula.models import Category
from parapusula.services.analysis import MonthlySummary, WeekdayStat
from parapusula.services.budget_service import BudgetLevel, BudgetStatus
from parapusula.services.forecast import NextMonthForecast
from parapusula.services.inflation import RealSeries
from parapusula.utils.dates import (
    TURKISH_WEEKDAYS,
    TURKISH_WEEKDAYS_SHORT,
    format_date,
    format_month,
)
from parapusula.utils.money import (
    format_amount,
    format_percent,
    round_to_kurus,
    to_display_float,
)
from ui.theme import (
    AMBER,
    EXPENSE_COLOR,
    HEAT_SCALE,
    INCOME_COLOR,
    INK,
    MUTED,
    NET_COLOR,
    RED,
)

NEUTRAL_COLOR = MUTED
LEVEL_COLORS = {BudgetLevel.OK: INK, BudgetLevel.WARNING: AMBER, BudgetLevel.OVER: RED}
HOVER_AMOUNT = "%{x}<br>%{customdata}<extra></extra>"


def _layout(fig: go.Figure, height: int = 360, **kwargs: object) -> go.Figure:
    fig.update_layout(
        separators=",.",
        height=height,
        margin={"l": 10, "r": 10, "t": 30, "b": 10},
        legend={"orientation": "h", "y": -0.15},
        hoverlabel={"namelength": -1},
        bargap=0.32,
        **kwargs,
    )
    return fig


def _lira_axis(axis: str) -> dict[str, str]:
    """Eksen değerlerini "20.000 ₺" biçiminde yazdıran ayarlar."""
    return {f"{axis}axis_tickformat": ",.0f", f"{axis}axis_ticksuffix": " ₺"}


def _name(categories: dict[str, Category], category_id: str) -> str:
    category = categories.get(category_id)
    return category.name if category else category_id


def monthly_trend(summaries: list[MonthlySummary]) -> go.Figure:
    """Aylık gelir, gider (çubuk) ve net (çizgi) trendi."""
    months = [format_month(s.month, short=True) for s in summaries]
    fig = go.Figure()
    for label, values, color in (
        ("Gelir", [s.income for s in summaries], INCOME_COLOR),
        ("Gider", [s.expense for s in summaries], EXPENSE_COLOR),
    ):
        fig.add_bar(
            x=months,
            y=[to_display_float(v) for v in values],
            name=label,
            marker_color=color,
            customdata=[format_amount(v) for v in values],
            hovertemplate=f"{label}, %{{x}}<br>%{{customdata}}<extra></extra>",
        )
    nets = [s.net for s in summaries]
    fig.add_scatter(
        x=months,
        y=[to_display_float(v) for v in nets],
        name="Net",
        mode="lines+markers",
        line={"color": NET_COLOR, "width": 2.5},
        customdata=[format_amount(v, signed=True) for v in nets],
        hovertemplate="Net, %{x}<br>%{customdata}<extra></extra>",
    )
    return _layout(fig, barmode="group", **_lira_axis("y"))


def savings_rate_chart(summaries: list[MonthlySummary]) -> go.Figure:
    """Aylık tasarruf oranı trendi (gelir olmayan aylar boş bırakılır)."""
    points = [(s.month, s.savings_rate) for s in summaries]
    fig = go.Figure(
        go.Scatter(
            x=[format_month(month, short=True) for month, _ in points],
            y=[float(rate * 100) if rate is not None else None for _, rate in points],
            customdata=[format_percent(rate) for _, rate in points],
            mode="lines+markers",
            line={"color": EXPENSE_COLOR, "width": 2.5},
            hovertemplate="%{x}<br>Tasarruf oranı: %{customdata}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dot", line_color=NEUTRAL_COLOR)
    percents = [int(rate * 100) for _, rate in points if rate is not None] or [0]
    low, high = min(percents), max(percents)
    step = max((high - low) // 5, 1)
    step = next((s for s in (5, 10, 20, 25, 50, 100, 200, 500) if s >= step), step)
    ticks = list(range(low // step * step, high + step + 1, step))
    # Türkçede eksi yüzde "-%20" yazılır; plotly'nin öneki "%−20" üretirdi.
    labels = [format_percent(Decimal(tick) / 100) for tick in ticks]
    return _layout(fig, 300, yaxis_tickvals=ticks, yaxis_ticktext=labels)


def budget_chart(statuses: list[BudgetStatus], categories: dict[str, Category]) -> go.Figure:
    """Bütçe ve gerçekleşen karşılaştırması (yatay çubuk)."""
    ordered = list(reversed(statuses))
    names = [_name(categories, s.category_id) for s in ordered]
    fig = go.Figure()
    fig.add_bar(
        y=names,
        x=[to_display_float(s.limit) for s in ordered],
        orientation="h",
        name="Limit",
        marker_color="rgba(139,147,165,0.30)",
        customdata=[format_amount(s.limit) for s in ordered],
        hovertemplate="%{y}<br>Limit: %{customdata}<extra></extra>",
    )
    fig.add_bar(
        y=names,
        x=[to_display_float(s.spent) for s in ordered],
        orientation="h",
        name="Harcanan",
        marker_color=[LEVEL_COLORS[s.level] for s in ordered],
        customdata=[f"{format_amount(s.spent)} ({format_percent(s.ratio)})" for s in ordered],
        hovertemplate="%{y}<br>Harcanan: %{customdata}<extra></extra>",
    )
    return _layout(
        fig,
        60 + 38 * max(len(ordered), 1),
        barmode="overlay",
        **_lira_axis("x"),
    )


def weekday_chart(stats: list[WeekdayStat]) -> go.Figure:
    """Haftanın günlerine göre ortalama günlük harcama."""
    averages = [s.average or Decimal(0) for s in stats]
    fig = go.Figure(
        go.Bar(
            x=list(TURKISH_WEEKDAYS_SHORT),
            y=[float(value) / 100 for value in averages],
            marker_color=[EXPENSE_COLOR if s.weekday >= 5 else INCOME_COLOR for s in stats],
            customdata=[
                f"{format_amount(round_to_kurus(value))} ({s.day_count} gün)"
                for value, s in zip(averages, stats, strict=True)
            ],
            hovertemplate="%{x}<br>Ortalama: %{customdata}<extra></extra>",
        )
    )
    return _layout(fig, 300, **_lira_axis("y"))


def _color_ceiling(values: list[list[int | None]]) -> float | None:
    """Renk ölçeğinin üst sınırı (TL): harcama yapılan günlerin %95'lik dilimi.

    Tek bir çok büyük gün ölçeği belirlerse bütün diğer günler aynı renkte görünür.
    """
    spent = sorted(v for row in values for v in row if v)
    return spent[int((len(spent) - 1) * 0.95)] / 100 if spent else None


def heatmap_chart(heatmap: pd.DataFrame) -> go.Figure:
    """Günlük harcama ısı haritası (satır: gün, sütun: hafta)."""
    weeks = list(heatmap.columns)
    values = [
        [None if pd.isna(heatmap.at[day, week]) else int(heatmap.at[day, week]) for week in weeks]
        for day in range(7)
    ]
    fig = go.Figure(
        go.Heatmap(
            z=[[None if v is None else v / 100 for v in row] for row in values],
            x=[format_date(week) for week in weeks],
            y=list(TURKISH_WEEKDAYS),
            customdata=[["—" if v is None else format_amount(v) for v in row] for row in values],
            colorscale=HEAT_SCALE,
            hovertemplate="%{y}, %{x} haftası<br>%{customdata}<extra></extra>",
            xgap=2,
            ygap=2,
            zmin=0,
            zmax=_color_ceiling(values),
            colorbar={"title": "₺", "tickformat": ",.0f"},
        )
    )
    fig.update_yaxes(autorange="reversed")
    return _layout(fig, 320)


def nominal_real_chart(series: RealSeries) -> go.Figure:
    """Nominal ve reel (baz ay fiyatlarıyla) aylık gider."""
    months = [format_month(p.month, short=True) for p in series.points]
    fig = go.Figure()
    fig.add_scatter(
        x=months,
        y=[to_display_float(p.nominal) for p in series.points],
        name="Nominal",
        mode="lines+markers",
        line={"color": EXPENSE_COLOR},
        customdata=[format_amount(p.nominal) for p in series.points],
        hovertemplate="Nominal, %{x}<br>%{customdata}<extra></extra>",
    )
    fig.add_scatter(
        x=months,
        y=[to_display_float(p.real) if p.real is not None else None for p in series.points],
        name=f"Reel ({format_month(series.base_month) if series.base_month else '—'} fiyatlarıyla)",
        mode="lines+markers",
        line={"color": MUTED, "dash": "dash"},
        customdata=[
            format_amount(p.real) if p.real is not None else "TÜFE yok" for p in series.points
        ],
        hovertemplate="Reel, %{x}<br>%{customdata}<extra></extra>",
    )
    return _layout(fig, 340, **_lira_axis("y"))


def forecast_chart(forecast: NextMonthForecast, categories: dict[str, Category]) -> go.Figure:
    """Gelecek ay kategori tahmini (değişken + düzenli, yığılmış yatay çubuk)."""
    items = list(reversed(forecast.items))
    names = [_name(categories, item.category_id) for item in items]
    fig = go.Figure()
    fig.add_bar(
        y=names,
        x=[to_display_float(i.variable) for i in items],
        orientation="h",
        name="Değişken (tahmin)",
        marker_color=INK,
        customdata=[format_amount(i.variable) for i in items],
        hovertemplate="%{y}<br>Değişken: %{customdata}<extra></extra>",
    )
    fig.add_bar(
        y=names,
        x=[to_display_float(i.recurring) for i in items],
        orientation="h",
        name="Düzenli",
        marker_color=NEUTRAL_COLOR,
        customdata=[format_amount(i.recurring) for i in items],
        hovertemplate="%{y}<br>Düzenli: %{customdata}<extra></extra>",
    )
    return _layout(
        fig,
        60 + 34 * max(len(items), 1),
        barmode="stack",
        **_lira_axis("x"),
    )
