"""ParaPusula giriş noktası: sayfa yönlendirme ve servislerin kurulması.

Çalıştırma: ``streamlit run app.py``

Sayfalar, uygulamanın cevap verdiği üç soruya göre gruplanmıştır:
1. Param nereye gidiyor?   2. Ay sonunu getirebilecek miyim?   3. Nereden kısabilirim?
"""

import streamlit as st

from parapusula.logging_setup import setup_logging
from ui.state import get_services, ui_errors

PAGES_DIR = "ui/pages"


def main() -> None:
    """Sayfa ayarlarını yapar, servisleri kurar ve seçilen sayfayı çalıştırır."""
    st.set_page_config(page_title="ParaPusula", page_icon="🧭", layout="wide")
    setup_logging()
    with ui_errors():
        get_services()

    pages = {
        "Genel": [
            st.Page(f"{PAGES_DIR}/panel.py", title="Panel", icon="🏠", default=True),
        ],
        "Param nereye gidiyor?": [
            st.Page(f"{PAGES_DIR}/islemler.py", title="İşlemler", icon="📋"),
            st.Page(f"{PAGES_DIR}/analiz.py", title="Analiz", icon="📊"),
            st.Page(f"{PAGES_DIR}/ice_aktar.py", title="İçe Aktar", icon="📥"),
        ],
        "Ay sonunu getirebilecek miyim?": [
            st.Page(f"{PAGES_DIR}/butceler.py", title="Bütçeler", icon="🎯"),
            st.Page(f"{PAGES_DIR}/duzenli_islemler.py", title="Düzenli İşlemler", icon="🔁"),
            st.Page(f"{PAGES_DIR}/hedefler.py", title="Hedefler", icon="🏁"),
        ],
        "Nereden kısabilirim?": [
            st.Page(f"{PAGES_DIR}/oneriler.py", title="Öneriler", icon="💡"),
        ],
        "Uygulama": [
            st.Page(f"{PAGES_DIR}/ayarlar.py", title="Ayarlar", icon="⚙️"),
        ],
    }
    st.sidebar.markdown("### 🧭 ParaPusula")
    st.sidebar.caption("Öğrenciler için bütçe takibi")
    navigation = st.navigation(pages)
    navigation.run()


main()
