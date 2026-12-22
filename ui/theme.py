"""Görsel kimlik: renk paleti, sayfaya eklenen CSS ve logo.

Çıkış noktası banka hesap cüzdanıdır: mürekkep mavisi kapak (menü), beyaz
sayfa, satırları ayıran ince çizgiler ve alt alta hizalanan rakamlar. Eksi
tutarlar kırmızı yazılır. Temel renkler ``.streamlit/config.toml`` ile aynıdır.
"""

import streamlit as st

from parapusula.config import IMAGE_DIR

# Grafik renkleri: açık ve koyu zeminin ikisinde de seçilebilen orta tonlar.
INK = "#3D5CC4"  # ana renk
INK_SOFT = "#A3B4E8"  # ikinci seri, ana rengin açığı
RED = "#D0455A"  # aşım, açık
AMBER = "#C4821F"  # sınıra yakın
GREEN = "#2C9468"  # azalış, olumlu
MUTED = "#8B93A5"  # nötr

INCOME_COLOR = INK_SOFT
EXPENSE_COLOR = INK
NET_COLOR = RED

# Isı haritası: neredeyse saydamdan ana renge (iki temada da çalışır).
HEAT_SCALE = [[0.0, "rgba(61, 92, 196, 0.06)"], [1.0, "#2B469F"]]

FAVICON = str(IMAGE_DIR / "favicon.png")

# Metin renkleri zemine göre değişir; küçük yazıda da en az 4,5:1 karşıtlık verir.
_LIGHT = (
    "--pp-red:#C2263A;--pp-amber:#925600;--pp-green:#1B7F56;--pp-blue:#2447B8;--pp-soft:#5B6478"
)
_DARK = "--pp-red:#F0788A;--pp-amber:#E0A84E;--pp-green:#5CC297;--pp-blue:#8FA8F2;--pp-soft:#A4ACBD"

_CSS = """
<style>
:root { %s; --pp-rule: rgba(128, 138, 160, 0.32); --pp-track: rgba(128, 138, 160, 0.20); }

/* --- başlıklar ------------------------------------------------------- */
h1 { font-variation-settings: "wdth" 108; letter-spacing: -0.022em; line-height: 1.12; }
h2, h3 { letter-spacing: -0.012em; }
.block-container { padding-top: 3.4rem; max-width: 76rem; }
.pp-lead { color: var(--pp-soft); margin: -0.5rem 0 1rem; max-width: 42rem; }

/* --- metrikler: kutusuz, cetvel çizgili ------------------------------- */
[data-testid="stMetric"] { border-top: 1px solid var(--pp-rule); padding: 0.65rem 0 0.3rem; }
[data-testid="stMetricLabel"] p { font-size: 0.86rem; color: var(--pp-soft); }
[data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
[data-testid="stMetricValue"] > div {
  font-size: clamp(1.15rem, 1.65vw, 1.5rem); font-weight: 620; letter-spacing: -0.01em;
  overflow: visible; text-overflow: clip;
}

/* --- günlük pay ------------------------------------------------------- */
.pp-today { margin: 0.4rem 0 1.8rem; }
.pp-today-label { font-size: 1rem; }
.pp-today-figure {
  font-size: clamp(2.6rem, 5.6vw, 4.4rem); font-weight: 680; line-height: 1.02;
  font-variation-settings: "wdth" 106; letter-spacing: -0.035em; white-space: nowrap;
  font-variant-numeric: tabular-nums; margin: 0.15rem 0 0.5rem;
}
.pp-today-text { max-width: 34rem; line-height: 1.5; margin: 0; }
.pp-today-text + .pp-today-text { color: var(--pp-soft); margin-top: 0.35rem; }
.neg { color: var(--pp-red); }
.pos { color: var(--pp-green); }

/* --- çubuklar ---------------------------------------------------------- */
.pp-bars { display: flex; flex-direction: column; margin: 0 0 1rem; }
.pp-bar { padding: 0.6rem 0 0.65rem; border-top: 1px solid var(--pp-rule); }
.pp-bar-head { display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
.pp-bar-name { font-weight: 600; }
.pp-bar-amount { margin-left: auto; font-variant-numeric: tabular-nums; }
.pp-swatch { width: 0.55rem; height: 0.55rem; display: inline-block; }
.pp-track { height: 0.4rem; background: var(--pp-track); margin-top: 0.4rem; position: relative; }
.pp-fill { height: 100%%; }
.pp-mark { position: absolute; top: -0.2rem; bottom: -0.2rem; width: 2px;
  background: currentColor; }
.pp-bar-note { font-size: 0.86rem; color: var(--pp-soft); margin-top: 0.35rem; }
.pp-bar-note.over { color: var(--pp-red); font-weight: 600; }

/* --- notlar (öneriler) ------------------------------------------------- */
.pp-note { display: grid; grid-template-columns: 1.25rem 1fr; column-gap: 0.6rem;
  border-top: 1px solid var(--pp-rule); padding: 0.7rem 0 0.75rem; }
.pp-note svg { width: 1.15rem; height: 1.15rem; margin-top: 0.15rem; color: var(--pp-tone); }
.pp-note-title { font-weight: 620; }
.pp-note-tag { color: var(--pp-tone); }
.pp-note-body { line-height: 1.5; margin-top: 0.1rem; }

/* --- satır listesi (yaklaşan ödemeler) --------------------------------- */
.pp-row { display: flex; gap: 0.8rem; padding: 0.5rem 0; border-top: 1px solid var(--pp-rule); }
.pp-row-date { color: var(--pp-soft); font-variant-numeric: tabular-nums; min-width: 5.4rem; }
.pp-row-amount { margin-left: auto; font-variant-numeric: tabular-nums; white-space: nowrap; }

/* --- dosya yükleme (Streamlit'in İngilizce yazıları) -------------------- */
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p {
  font-size: 0; }
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after {
  content: "Dosya seç"; font-size: 0.9rem; }
[data-testid="stFileUploaderDropzoneInstructions"] { font-size: 0; }
[data-testid="stFileUploaderDropzoneInstructions"] * { font-size: 0; }
[data-testid="stFileUploaderDropzoneInstructions"]::after {
  content: "ya da buraya sürükle"; font-size: 0.86rem; color: var(--pp-soft); }

/* --- menü -------------------------------------------------------------- */
[data-testid="stSidebarNav"] a[aria-current="page"] span { font-weight: 650; }
[data-testid="stLogo"] { height: 1.9rem; max-width: none; }
</style>
"""


def inject_styles() -> None:
    """Sayfaya ortak CSS'i ekler (her çalıştırmada bir kez)."""
    dark = getattr(st.context.theme, "type", None) == "dark"
    st.markdown(_CSS % (_DARK if dark else _LIGHT), unsafe_allow_html=True)


def show_logo() -> None:
    """Menünün üstündeki logo; menü kapalıyken yalnızca simge görünür."""
    st.logo(str(IMAGE_DIR / "logo.svg"), icon_image=str(IMAGE_DIR / "simge.svg"), size="large")
