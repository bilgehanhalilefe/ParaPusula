"""Ayarlar: kategoriler, kurallar, TÜFE, veri yönetimi ve genel ayarlar."""

import streamlit as st

from ui.components import page_header, system_warnings
from ui.settings_categories import categories_tab, rules_tab
from ui.settings_data import cpi_tab, data_tab, general_tab
from ui.state import get_services, show_flash, ui_errors


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header("Ayarlar", kicker="Uygulama")
    show_flash()
    system_warnings(services, include_cpi=False)
    tabs = st.tabs(
        ["Kategoriler", "Otomatik kategori kuralları", "TÜFE", "Veri ve yedekler", "Genel"]
    )
    sections = [categories_tab, rules_tab, cpi_tab, data_tab, general_tab]
    for tab, section in zip(tabs, sections, strict=True):
        with tab, ui_errors():
            section(services)


with ui_errors():
    render()
