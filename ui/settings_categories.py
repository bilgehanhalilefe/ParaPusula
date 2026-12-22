"""Ayarlar sayfasının kategori ve kategorilendirme kuralı sekmeleri."""

import pandas as pd
import streamlit as st

from parapusula.defaults import suggested_categorization_rules
from parapusula.enums import TransactionKind
from parapusula.exceptions import ValidationError
from parapusula.models import Category
from parapusula.services.category_service import PROTECTED_CATEGORY_IDS
from parapusula.services.container import ServiceContainer
from ui.components import category_formatter, confirm_action, kind_selector, selection_key
from ui.state import flash, ui_errors

DEFAULT_COLOR = "#8E8A82"
ICON_HELP = "İsteğe bağlı; boş bırakılırsa varsayılan simge kullanılır."
KIND_LOCKED_HELP = "İşlemi olan kategorilerin ve 'Diğer' kategorilerinin türü değiştirilemez."


def _category_table(services: ServiceContainer, categories: list[Category]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Simge": [c.icon for c in categories],
            "Kategori": [c.name for c in categories],
            "Tür": [c.kind.label for c in categories],
            "Renk": [c.color for c in categories],
            "İşlem sayısı": [services.categories.usage_count(c.id) for c in categories],
            "Durum": ["Arşivde" if c.archived else "Aktif" for c in categories],
            "Varsayılan": ["Evet" if c.is_default else "" for c in categories],
        }
    )


def _new_category(services: ServiceContainer) -> None:
    with st.expander("Yeni kategori"):
        kind = kind_selector("new_category_kind")
        with st.form("new_category", clear_on_submit=True, border=False):
            first, second, third = st.columns([4, 1, 1])
            name = first.text_input("Ad", placeholder="Örn. Spor salonu")
            icon = second.text_input("Simge", max_chars=4, help=ICON_HELP)
            color = third.color_picker("Renk", value=DEFAULT_COLOR)
            submitted = st.form_submit_button("Ekle", type="primary")
        if submitted:
            with ui_errors():
                services.categories.add(name, kind, color.upper(), icon)
                flash(f"'{name}' kategorisi eklendi.")
                st.rerun()


def _edit_category(services: ServiceContainer, category: Category) -> None:
    st.markdown(f"#### {category.name}")
    in_use = services.categories.usage_count(category.id) > 0
    kind_locked = in_use or category.id in PROTECTED_CATEGORY_IDS
    kinds = list(TransactionKind)
    with st.form(f"edit_category_{category.id}", border=True):
        first, second, third, fourth = st.columns([3, 2, 1, 1])
        name = first.text_input("Ad", value=category.name)
        kind = second.selectbox(
            "Tür",
            kinds,
            index=kinds.index(category.kind),
            format_func=lambda item: item.label,
            disabled=kind_locked,
            help=KIND_LOCKED_HELP if kind_locked else None,
        )
        icon = third.text_input("Simge", value=category.icon, max_chars=4, help=ICON_HELP)
        color = fourth.color_picker("Renk", value=category.color)
        submitted = st.form_submit_button("Kaydet", type="primary")
    if submitted:
        with ui_errors():
            services.categories.update(
                category.id, name=name, color=color.upper(), icon=icon, kind=kind
            )
            flash("Kategori güncellendi.")
            st.rerun()

    archive_label = "Arşivden çıkar" if category.archived else "Arşivle"
    if st.button(archive_label, key=f"archive_{category.id}"):
        with ui_errors():
            services.categories.set_archived(category.id, not category.archived)
            flash("Kategori arşivden çıkarıldı." if category.archived else "Kategori arşivlendi.")
            st.rerun()
    st.caption("Arşivdeki kategoriler yeni işlemlerde seçilemez; geçmiş işlemler korunur.")

    usage = services.categories.usage_count(category.id)
    targets = [
        c.id
        for c in services.categories.list_categories(category.kind, include_archived=False)
        if c.id != category.id
    ]
    if usage and targets:
        with st.form(f"move_{category.id}", border=False):
            target = st.selectbox(
                f"{usage} işlemi taşı",
                targets,
                format_func=category_formatter(services.categories.category_map()),
            )
            moved = st.form_submit_button("İşlemleri taşı")
        if moved:
            with ui_errors():
                count = services.categories.move_transactions(category.id, target)
                flash(f"{count} işlem taşındı.")
                st.rerun()
    if confirm_action(
        f"delete_category_{category.id}",
        "Kategoriyi sil",
        f"'{category.name}' silinecek; bütçe limitleri ve kuralları da silinir. Emin misin?",
    ):
        with ui_errors():
            services.categories.delete(category.id)
            flash("Kategori silindi.")
            st.rerun()


def categories_tab(services: ServiceContainer) -> None:
    """Kategori listesi, ekleme, düzenleme, arşivleme ve silme."""
    _new_category(services)
    categories = services.categories.list_categories(include_archived=True)
    event = st.dataframe(
        _category_table(services, categories),
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=selection_key("category_table", [c.id for c in categories]),
        column_config={"Renk": st.column_config.TextColumn(width="small")},
    )
    st.caption(
        "İşlemi olan bir kategori silinemez: önce işlemlerini başka kategoriye taşı ya da "
        "kategoriyi arşivle. Düzenlemek için bir satır seç."
    )
    rows = event.selection.rows if event is not None else []
    if rows and rows[0] < len(categories):
        _edit_category(services, categories[rows[0]])


def _add_suggested(services: ServiceContainer) -> None:
    added = 0
    for rule in suggested_categorization_rules():
        try:
            services.rules.add(rule.keyword, rule.category_id, rule.priority)
        except ValidationError:
            continue
        added += 1
    flash(f"{added} önerilen kural eklendi." if added else "Önerilen kuralların hepsi zaten var.")


def rules_tab(services: ServiceContainer) -> None:
    """İçe aktarmada kullanılan anahtar kelime → kategori kuralları."""
    categories = services.categories.category_map()
    label = category_formatter(categories)
    st.caption(
        "İçe aktarılan işlemin açıklamasında anahtar kelime geçiyorsa işlem o kategoriye "
        "atanır. Birden fazla kural eşleşirse önceliği yüksek olan, eşitse daha uzun "
        "anahtar kelime kazanır. Büyük/küçük harf ve Türkçe karakter farkı önemsizdir."
    )
    with st.expander("Yeni kural"):
        kind = kind_selector("new_rule_kind")
        options = [c.id for c in services.categories.list_categories(kind, include_archived=False)]
        with st.form("new_rule", clear_on_submit=True, border=False):
            first, second, third = st.columns([2, 2, 1])
            keyword = first.text_input("Anahtar kelime", placeholder="Örn. migros")
            category_id = second.selectbox("Kategori", options, format_func=label)
            priority = third.number_input("Öncelik", min_value=0, max_value=1000, value=10)
            submitted = st.form_submit_button("Ekle", type="primary")
        if submitted:
            with ui_errors():
                services.rules.add(keyword, category_id, int(priority))
                flash(f"'{keyword}' kuralı eklendi.")
                st.rerun()
    if st.button("Önerilen kuralları ekle"):
        with ui_errors():
            _add_suggested(services)
            st.rerun()

    rules = sorted(services.rules.list_rules(), key=lambda r: (-r.priority, r.keyword))
    if not rules:
        st.caption("Henüz kural yok.")
        return
    table = pd.DataFrame(
        {
            "Anahtar kelime": [r.keyword for r in rules],
            "Kategori": [label(r.category_id) for r in rules],
            "Öncelik": [r.priority for r in rules],
        }
    )
    event = st.dataframe(
        table,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=selection_key("rule_table", [r.id for r in rules]),
    )
    rows = event.selection.rows if event is not None else []
    if not rows or rows[0] >= len(rules):
        return
    rule = rules[rows[0]]
    kind = (
        categories[rule.category_id].kind
        if rule.category_id in categories
        else TransactionKind.EXPENSE
    )
    options = [c.id for c in services.categories.list_categories(kind, include_archived=False)]
    if rule.category_id not in options:
        options.append(rule.category_id)
    with st.form(f"edit_rule_{rule.id}", border=True):
        first, second, third = st.columns([2, 2, 1])
        keyword = first.text_input("Anahtar kelime", value=rule.keyword)
        category_id = second.selectbox(
            "Kategori", options, index=options.index(rule.category_id), format_func=label
        )
        priority = third.number_input("Öncelik", min_value=0, max_value=1000, value=rule.priority)
        submitted = st.form_submit_button("Kaydet", type="primary")
    if submitted:
        with ui_errors():
            services.rules.update(rule.id, keyword, category_id, int(priority))
            flash("Kural güncellendi.")
            st.rerun()
    if confirm_action(
        f"delete_rule_{rule.id}", "Kuralı sil", f"'{rule.keyword}' kuralı silinecek."
    ):
        with ui_errors():
            services.rules.delete(rule.id)
            flash("Kural silindi.")
            st.rerun()
