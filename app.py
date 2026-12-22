"""ParaPusula giriş noktası: sayfa yönlendirme ve servislerin kurulması.

Çalıştırma: ``streamlit run app.py``

Sayfalar, uygulamanın cevap verdiği üç soruya göre gruplanmıştır:
1. Param nereye gidiyor?   2. Ay sonunu getirebilecek miyim?   3. Nereden kısabilirim?
"""

import streamlit as st

from parapusula.config import PUBLIC_DEMO_NOTICE, is_public_demo
from parapusula.logging_setup import setup_logging
from ui.state import get_services, services_ready, ui_errors
from ui.theme import FAVICON, inject_styles, show_logo

PAGES_DIR = "ui/pages"


def _page(file: str, title: str, icon: str, *, default: bool = False) -> st.Page:
    return st.Page(f"{PAGES_DIR}/{file}", title=title, icon=f":material/{icon}:", default=default)


def main() -> None:
    """Sayfa ayarlarını yapar, servisleri kurar ve seçilen sayfayı çalıştırır."""
    st.set_page_config(page_title="ParaPusula", page_icon=FAVICON, layout="wide")
    setup_logging()
    inject_styles()
    with ui_errors():
        get_services()
    if not services_ready():
        # Veri açılamadı: hata yukarıda gösterildi, sayfalar aynı hatayı tekrarlamasın.
        st.stop()

    pages = {
        "": [_page("panel.py", "Özet", "space_dashboard", default=True)],
        "Param nereye gidiyor?": [
            _page("islemler.py", "İşlemler", "receipt_long"),
            _page("analiz.py", "Analiz", "monitoring"),
            _page("ice_aktar.py", "Ekstre yükle", "upload_file"),
        ],
        "Ay sonunu getirebilecek miyim?": [
            _page("butceler.py", "Bütçeler", "donut_large"),
            _page("duzenli_islemler.py", "Düzenli ödemeler", "event_repeat"),
            _page("hedefler.py", "Hedefler", "flag"),
        ],
        "Nereden kısabilirim?": [
            _page("oneriler.py", "Öneriler", "lightbulb"),
            _page("kisma_plani.py", "Kısma planı", "content_cut"),
        ],
        "Uygulama": [_page("ayarlar.py", "Ayarlar", "tune")],
    }
    show_logo()
    if is_public_demo():
        st.sidebar.caption(PUBLIC_DEMO_NOTICE)
    navigation = st.navigation(pages)
    navigation.run()


main()
