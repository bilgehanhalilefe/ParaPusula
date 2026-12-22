"""Bütçeler: kategori bazlı aylık limitler, geçmişten öneri ve gerçekleşenle karşılaştırma."""

from decimal import Decimal

import pandas as pd
import streamlit as st

from parapusula.enums import TransactionKind
from parapusula.exceptions import ValidationError
from parapusula.models import Category
from parapusula.services.analysis import category_totals
from parapusula.services.budget_service import BudgetStatus
from parapusula.services.container import ServiceContainer
from parapusula.services.planning import suggest_limits
from parapusula.utils.dates import format_month, month_key
from parapusula.utils.money import amount_input_text, format_amount, format_percent, parse_amount
from ui import charts
from ui.components import (
    LEVEL_COLORS,
    LEVEL_LABELS,
    available_months,
    category_name,
    month_select,
    note,
    page_header,
    right_aligned,
)
from ui.state import flash, get_services, show_flash, ui_errors

LIMIT_COLUMN = "Aylık limit (₺)"


def _parse_limits(edited: pd.DataFrame, ids: list[str]) -> dict[str, int | None]:
    limits: dict[str, int | None] = {}
    errors: list[str] = []
    for category_id, (_, row) in zip(ids, edited.iterrows(), strict=True):
        text = str(row[LIMIT_COLUMN] or "").strip()
        if not text:
            limits[category_id] = None
            continue
        try:
            limits[category_id] = parse_amount(text)
        except ValidationError as exc:
            errors.append(f"{row['Kategori']}: {exc.user_message}")
    if errors:
        raise ValidationError("Bazı limitler okunamadı. " + " ".join(errors))
    return limits


def _active_categories(services: ServiceContainer) -> list[Category]:
    return services.categories.list_categories(TransactionKind.EXPENSE, include_archived=False)


def limit_editor(services: ServiceContainer, month: str) -> None:
    """Ayın limitlerini düzenleme tablosu."""
    effective = services.budgets.effective_budget(month)
    if effective.is_inherited and effective.source_month:
        st.caption(
            f"Bu ay için ayrı bir bütçe kaydedilmedi; {format_month(effective.source_month)} "
            "bütçesi geçerli. Kaydettiğinde bu aya özel bütçe oluşur."
        )
    categories = services.categories.list_categories(
        TransactionKind.EXPENSE, include_archived=False
    )
    ids = [category.id for category in categories]
    table = pd.DataFrame(
        {
            "Kategori": [category.name for category in categories],
            LIMIT_COLUMN: [
                amount_input_text(effective.limits[c.id]) if c.id in effective.limits else ""
                for c in categories
            ],
        }
    )
    with st.form(f"budget_form_{month}", border=False):
        edited = st.data_editor(
            table,
            hide_index=True,
            disabled=["Kategori"],
            column_config={
                LIMIT_COLUMN: st.column_config.TextColumn(
                    alignment="right",
                    help="Örn. 1.500 ya da 1500,50. Boş bırakılan kategorinin limiti olmaz.",
                )
            },
            key=f"budget_editor_{month}",
        )
        submitted = st.form_submit_button("Bütçeyi kaydet", type="primary")
    if submitted:
        with ui_errors():
            services.budgets.set_limits(month, _parse_limits(edited, ids))
            flash(f"{format_month(month)} bütçesi kaydedildi.")
            st.rerun()
    if st.button("Geçen ayın bütçesini kopyala", key=f"copy_budget_{month}"):
        with ui_errors():
            copied = services.budgets.copy_previous_month(month)
            flash(f"{len(copied)} kategorinin limiti geçen aydan kopyalandı.")
            st.rerun()


def suggestion_panel(services: ServiceContainer, month: str) -> None:
    """Geçmiş harcamadan limit önerisi; onaylanınca ayın bütçesine yazılır."""
    with st.expander("Geçmişime göre limit öner"):
        percent = st.slider(
            "Ne kadar kısmak istiyorsun?",
            min_value=0,
            max_value=30,
            value=10,
            step=5,
            format="%%%d",
            key=f"suggest_cut_{month}",
            help="Kira ve abonelik gibi düzenli ödemelere uygulanmaz.",
        )
        suggested = suggest_limits(services.frame(), month, Decimal(percent) / 100)
        active = {
            c.id
            for c in services.categories.list_categories(
                TransactionKind.EXPENSE, include_archived=False
            )
        }
        suggested = {key: value for key, value in suggested.items() if key in active}
        if not suggested:
            st.caption("Öneri için bu aydan önce en az iki aylık harcama kaydı gerekiyor.")
            return
        categories = services.categories.category_map()
        limits = services.budgets.effective_budget(month).limits
        ordered = sorted(suggested, key=lambda key: suggested[key], reverse=True)
        st.dataframe(
            pd.DataFrame(
                {
                    "Kategori": [category_name(categories, key) for key in ordered],
                    "Şimdiki": [
                        format_amount(limits[key]) if key in limits else "yok" for key in ordered
                    ],
                    "Önerilen": [format_amount(suggested[key]) for key in ordered],
                }
            ),
            hide_index=True,
            column_config=right_aligned("Şimdiki", "Önerilen"),
        )
        st.caption(
            f"Toplam {format_amount(sum(suggested.values()))}. Son üç ayın ortanca harcaması "
            "alındı, kısma payı düşüldü ve 50 ₺'nin katına yuvarlandı."
        )
        if st.button("Önerilen limitleri uygula", key=f"apply_suggestion_{month}"):
            with ui_errors():
                services.budgets.set_limits(month, {**limits, **suggested})
                # Düzenleme tablosu eski değerleri hatırlamasın.
                st.session_state.pop(f"budget_editor_{month}", None)
                flash(f"{len(suggested)} kategoriye önerilen limit uygulandı.")
                st.rerun()


def comparison_table(statuses: list[BudgetStatus], categories: dict[str, Category]) -> None:
    """Limit, harcanan, kalan ve kullanım yüzdesi tablosu; durum sütunu renkli."""
    ordered = sorted(statuses, key=lambda s: s.ratio, reverse=True)
    table = pd.DataFrame(
        {
            "Kategori": [category_name(categories, s.category_id) for s in ordered],
            "Limit": [format_amount(s.limit) for s in ordered],
            "Harcanan": [format_amount(s.spent) for s in ordered],
            "Kalan": [format_amount(s.remaining) for s in ordered],
            "Kullanım": [format_percent(s.ratio) for s in ordered],
            "Durum": [LEVEL_LABELS[s.level] for s in ordered],
        }
    )
    colors = {LEVEL_LABELS[level]: color for level, color in LEVEL_COLORS.items()}
    styled = table.style.map(
        lambda value: f"color: {colors[value]}; font-weight: 600", subset=["Durum"]
    )
    st.dataframe(
        styled,
        hide_index=True,
        column_config=right_aligned("Limit", "Harcanan", "Kalan", "Kullanım"),
    )


def budget_totals(services: ServiceContainer, month: str) -> None:
    """Toplam bütçe, toplam gider ve bütçenin gelire oranı."""
    spent_total = sum(category_totals(services.frame(), month).values())
    first, second, third = st.columns(3)
    first.metric("Toplam bütçe", format_amount(services.budgets.total_budget(month)))
    second.metric("Toplam gider", format_amount(spent_total))
    ratio = services.budgets.budget_to_income_ratio(month)
    third.metric(
        "Bütçenin gelire oranı",
        format_percent(ratio) if ratio is not None else "gelir yok",
        help="Toplam bütçenin son aylardaki ortalama gelire oranı. %100'ün üstü, "
        "bütçenin gelirden büyük olduğunu gösterir.",
    )
    if ratio is not None and ratio > 1:
        note(
            "Bütçe gelirden büyük",
            "Limitlerin toplamı ortalama aylık gelirini aşıyor; birkaç kategoriyi "
            "kısmak gerekebilir.",
            "warning",
        )


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header(
        "Bütçeler",
        lead=(
            "Her kategoriye aylık bir üst sınır koy. Koymadığın ay, bir önceki ayın"
            " limitleri geçerli olur."
        ),
    )
    show_flash()
    current = month_key(services.today())
    month = month_select("Ay", available_months(services), "budget_month", current)
    budget_totals(services, month)
    statuses = services.budgets.statuses(month)
    categories = services.categories.category_map()
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Limitler")
        limit_editor(services, month)
        suggestion_panel(services, month)
    with right:
        st.subheader("Limit ve gerçekleşen")
        if statuses:
            st.plotly_chart(charts.budget_chart(statuses, categories), key="budget_chart")
        else:
            st.caption("Bu ay için tanımlı limit yok.")
    if statuses:
        st.subheader("Ayrıntı")
        comparison_table(statuses, categories)
        st.caption(
            f"Limitin %{int(services.budgets.warning_ratio * 100)}'i harcandığında kategori "
            "sınıra yakın sayılır. Bu eşiği Ayarlar'dan değiştirebilirsin."
        )


with ui_errors():
    render()
