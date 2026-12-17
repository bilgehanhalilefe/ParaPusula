"""Görsel kimlik: renk paleti, sayfaya eklenen CSS ve kenar çubuğu logosu.

Temel renkler ``.streamlit/config.toml`` içindeki temayla aynıdır. Elle
çizilen bileşenler (bütçe çubukları, not kartları) hem açık hem koyu temada
okunsun diye metin rengini temadan devralır; yalnızca vurgu renkleri ve yarı
saydam zeminler burada tanımlıdır.
"""

import streamlit as st

INK = "#2E6B5A"  # ana vurgu (koyu yeşil)
BRICK = "#B5534B"  # aşım, açık, gider
OCHRE = "#C08A2E"  # uyarı
SAGE = "#3F7D5C"  # olumlu, gelir
SLATE = "#3E6E8E"  # bilgi, net
MUTED = "#8E8A82"  # nötr

INCOME_COLOR = SAGE
EXPENSE_COLOR = BRICK
NET_COLOR = SLATE

# Isı haritası: neredeyse saydamdan tuğla rengine (iki temada da çalışır).
HEAT_SCALE = [[0.0, "rgba(181, 83, 75, 0.06)"], [1.0, "#9E4038"]]

_CSS = """
<style>
/* --- başlıklar ------------------------------------------------------- */
h1, h2, h3 { letter-spacing: -0.01em; }
.pp-kicker {
  font-size: 0.72rem; font-weight: 600; letter-spacing: 0.14em;
  text-transform: uppercase; color: #4A8571; margin-bottom: -0.6rem;
}
.pp-lead { opacity: 0.72; margin-top: -0.4rem; margin-bottom: 1.2rem; max-width: 46rem; }

/* --- metrik kartları ------------------------------------------------- */
[data-testid="stMetric"] { padding: 0.9rem 1rem 0.8rem; }
/* Etiketler büyük harfe çevrilmez: tarayıcı sayfayı İngilizce sandığından
   "Gelir" → "GELIR" olurdu. Kendi etiketlerimizde lang="tr" ile çözülüyor. */
[data-testid="stMetricLabel"] p { font-size: 0.8rem; letter-spacing: 0.02em; opacity: 0.75; }
[data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
[data-testid="stMetricValue"] > div {
  font-size: clamp(1.25rem, 1.9vw, 1.85rem); overflow: visible; text-overflow: clip;
}

/* --- bütçe çubukları ------------------------------------------------- */
.pp-budget { display: flex; flex-direction: column; gap: 0.85rem; margin: 0.3rem 0 1rem; }
.pp-budget-head { display: flex; align-items: baseline; gap: 0.5rem; font-size: 0.92rem; }
.pp-budget-name { font-weight: 600; }
.pp-budget-amount {
  margin-left: auto; font-variant-numeric: tabular-nums; opacity: 0.8; font-size: 0.85rem;
}
.pp-dot { width: 0.6rem; height: 0.6rem; border-radius: 50%; display: inline-block;
  transform: translateY(-0.05rem); }
.pp-track { height: 0.42rem; border-radius: 1rem; background: rgba(128, 128, 128, 0.18);
  overflow: hidden; margin-top: 0.3rem; }
.pp-fill { height: 100%; border-radius: 1rem; }
.pp-budget-note { font-size: 0.78rem; opacity: 0.7; margin-top: 0.2rem; }
.pp-budget-note.over { color: #B5534B; opacity: 1; font-weight: 600; }

/* --- not kartları (öneriler) ----------------------------------------- */
.pp-note {
  border-left: 3px solid var(--pp-accent); background: var(--pp-wash);
  padding: 0.7rem 0.9rem 0.75rem; border-radius: 0 0.4rem 0.4rem 0; margin-bottom: 0.7rem;
}
.pp-note-tag {
  font-size: 0.66rem; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase;
  color: var(--pp-accent); display: flex; align-items: center; gap: 0.35rem;
}
.pp-note-tag svg { width: 0.95rem; height: 0.95rem; flex: none; }
.pp-note-title { font-weight: 600; margin: 0.1rem 0 0.15rem; }
.pp-note-body { font-size: 0.9rem; opacity: 0.85; line-height: 1.45; }

/* --- büyük sayı (ay sonu tahmini) ------------------------------------ */
.pp-figure { font-family: Fraunces, serif; font-size: clamp(1.35rem, 2.1vw, 2rem);
  font-weight: 600; white-space: nowrap;
  line-height: 1.1; font-variant-numeric: tabular-nums; }
.pp-figure.neg { color: #B5534B; }
.pp-figure.pos { color: #3F7D5C; }
.pp-figure-label { font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase;
  opacity: 0.7; }

/* --- sade satır listesi (yaklaşan ödemeler) --------------------------- */
.pp-rows { display: flex; flex-direction: column; }
.pp-row { display: flex; gap: 0.8rem; padding: 0.45rem 0; font-size: 0.92rem;
  border-bottom: 1px solid rgba(128, 128, 128, 0.18); }
.pp-row:last-child { border-bottom: none; }
.pp-row-date { opacity: 0.6; font-variant-numeric: tabular-nums; min-width: 5.6rem; }
.pp-row-amount { margin-left: auto; font-variant-numeric: tabular-nums; }
.pp-row-amount.pos { color: #3F7D5C; }

/* --- kenar çubuğu logosu --------------------------------------------- */
.pp-brand { display: flex; align-items: center; gap: 0.6rem; margin: 0.2rem 0 0.4rem; }
.pp-brand-name { font-family: Fraunces, serif; font-size: 1.35rem; font-weight: 600;
  letter-spacing: -0.01em; line-height: 1; }
.pp-brand-sub { font-size: 0.72rem; opacity: 0.65; margin-top: 0.15rem; }
</style>
"""

# Elle çizilmiş pusula: dış halka, dört yön çentiği ve iki renkli ibre.
_LOGO_SVG = """
<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
  <circle cx="17" cy="17" r="15" fill="none" stroke="currentColor" stroke-opacity="0.55"
          stroke-width="1.5"/>
  <g stroke="currentColor" stroke-opacity="0.55" stroke-width="1.5" stroke-linecap="round">
    <line x1="17" y1="3.5" x2="17" y2="6.5"/><line x1="17" y1="27.5" x2="17" y2="30.5"/>
    <line x1="3.5" y1="17" x2="6.5" y2="17"/><line x1="27.5" y1="17" x2="30.5" y2="17"/>
  </g>
  <polygon points="17,7.5 20.2,17 13.8,17" fill="#B5534B"/>
  <polygon points="17,26.5 13.8,17 20.2,17" fill="#2E6B5A"/>
  <circle cx="17" cy="17" r="1.6" fill="currentColor"/>
</svg>
"""


def inject_styles() -> None:
    """Sayfaya ortak CSS'i ekler (her çalıştırmada bir kez)."""
    st.markdown(_CSS, unsafe_allow_html=True)


def sidebar_brand() -> None:
    """Kenar çubuğunun üstündeki logo ve ad."""
    st.sidebar.markdown(
        f"""<div class="pp-brand">{_LOGO_SVG}<div>
        <div class="pp-brand-name">ParaPusula</div>
        <div class="pp-brand-sub">öğrenci bütçe defteri</div></div></div>""",
        unsafe_allow_html=True,
    )
