"""Ayarlar sayfasının TÜFE, veri yönetimi ve genel ayar sekmeleri."""

from datetime import datetime
from decimal import Decimal

import pandas as pd
import streamlit as st

from parapusula.config import (
    DATA_FILE,
    MAX_WARNING_RATIO,
    MIN_WARNING_RATIO,
    is_public_demo,
)
from parapusula.defaults import default_app_data
from parapusula.demo import install_demo_data
from parapusula.exceptions import ValidationError
from parapusula.services.container import ServiceContainer
from parapusula.services.inflation import parse_cpi_month, parse_cpi_value
from parapusula.storage.serialization import parse_app_data, serialize_app_data
from parapusula.utils.dates import format_month
from ui.components import confirm_action, note
from ui.state import flash, reset_services, ui_errors

MONTH_COLUMN = "Ay (YYYY-AA)"
VALUE_COLUMN = "Endeks"


def _parse_cpi_table(edited: pd.DataFrame) -> dict[str, Decimal]:
    values: dict[str, Decimal] = {}
    for _, row in edited.iterrows():
        month_text = str(row[MONTH_COLUMN] or "").strip()
        value_text = str(row[VALUE_COLUMN] or "").strip()
        if not month_text and not value_text:
            continue
        month = parse_cpi_month(month_text)
        if month in values:
            raise ValidationError(f"{format_month(month)} iki kez girilmiş.")
        values[month] = parse_cpi_value(value_text)
    return values


def cpi_tab(services: ServiceContainer) -> None:
    """TÜFE verisini elle düzenleme ve CSV'den içe aktarma."""
    cpi = services.inflation.get_cpi()
    if cpi.is_sample:
        note(
            "Şu an örnek (yapay) TÜFE verisi kullanılıyor",
            "Bu değerler resmî değildir. Gerçek analiz için TÜİK'in yayımladığı TÜFE "
            "endekslerini (2003=100) gir ya da içe aktar. Girdiğin anda örnek veri devreden çıkar.",
            "warning",
            tag="Örnek veri",
        )
    st.caption(f"Kaynak: {cpi.source}, {len(cpi.values)} aylık değer")
    st.markdown("**CSV'den içe aktar.** Sütunlar: `ay;endeks` (ör. `2026-01;3412,55`)")
    upload = st.file_uploader("TÜFE CSV dosyası", type=["csv"], key="cpi_upload")
    if upload is not None and st.button("TÜFE verisini içe aktar"):
        with ui_errors():
            count = services.inflation.import_csv(upload.getvalue())
            flash(f"{count} aylık TÜFE değeri içe aktarıldı.")
            st.rerun()

    st.markdown("**Elle düzenle.** Satır ekleyip silebilirsin.")
    months = sorted(cpi.values, reverse=True)
    table = pd.DataFrame(
        {
            MONTH_COLUMN: months,
            VALUE_COLUMN: [f"{cpi.values[m]:.2f}".replace(".", ",") for m in months],
        }
    )
    with st.form("cpi_form", border=False):
        edited = st.data_editor(
            table,
            hide_index=True,
            num_rows="dynamic",
            column_config={
                MONTH_COLUMN: st.column_config.TextColumn(required=True),
                VALUE_COLUMN: st.column_config.TextColumn(required=True),
            },
            key="cpi_editor",
            height=320,
        )
        source = st.text_input("Kaynak", value="TÜİK" if cpi.is_sample else cpi.source)
        submitted = st.form_submit_button("TÜFE verisini kaydet", type="primary")
    if submitted:
        with ui_errors():
            values = _parse_cpi_table(edited)
            services.inflation.set_values(values, source=source.strip() or "Kullanıcı")
            flash(f"{len(values)} aylık TÜFE değeri kaydedildi.")
            st.rerun()


def _decode_json(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Bu bir ParaPusula JSON dosyası değil (metin okunamadı).") from exc


def _replace_all(services: ServiceContainer, data_text: str) -> None:
    services.repo.replace_data(parse_app_data(data_text))
    reset_services()


def data_tab(services: ServiceContainer) -> None:
    """Yedekleme, geri yükleme, demo verisi ve sıfırlama."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    st.download_button(
        "Bütün veriyi indir (JSON)",
        icon=":material/download:",
        data=serialize_app_data(services.repo.get_data()).encode("utf-8"),
        file_name=f"parapusula-{stamp}.json",
        mime="application/json",
    )
    if is_public_demo():
        st.caption(
            "Herkese açık deneme: veri yalnızca bu tarayıcı oturumunda tutulur ve diske "
            "yazılmaz. Saklamak istersen JSON olarak indir."
        )
    else:
        st.caption(f"Veri dosyası: {DATA_FILE}")

    st.markdown("#### Yedekler")
    st.caption("Her kayıttan önce otomatik yedek alınır; en yeni 10 yedek saklanır.")
    backups = services.repo.list_backups()
    if backups:
        names = [b.name for b in backups]
        info = {b.name: b for b in backups}
        choice = st.selectbox(
            "Geri yüklenecek yedek",
            names,
            format_func=lambda n: (
                f"{info[n].created_at:%d.%m.%Y %H:%M:%S} ({info[n].size_bytes // 1024 + 1} KB)"
            ),
        )
        if confirm_action(
            "restore_backup",
            "Seçili yedeği geri yükle",
            "Mevcut veri, seçili yedekle değiştirilecek (mevcut hâlin de önce yedeklenir).",
        ):
            with ui_errors():
                services.repo.restore_backup(choice)
                reset_services()
                flash("Yedek geri yüklendi.")
                st.rerun()
    elif is_public_demo():
        st.caption("Deneme modunda veri diske yazılmadığı için otomatik yedek de alınmaz.")
    else:
        st.caption("Henüz yedek yok.")

    st.markdown("#### Dosyadan geri yükle")
    upload = st.file_uploader("ParaPusula JSON dosyası", type=["json"], key="restore_upload")
    if upload is not None and confirm_action(
        "restore_upload",
        "Dosyadaki veriyi yükle",
        "Mevcut veri bu dosyadakiyle değiştirilecek (önce yedek alınır).",
    ):
        with ui_errors():
            _replace_all(services, _decode_json(upload.getvalue()))
            flash("Veri dosyadan yüklendi.")
            st.rerun()

    st.markdown("#### Demo verisi")
    if confirm_action(
        "load_demo",
        "Demo verisini yükle",
        "Mevcut verinin yerini Ayşe'nin 6 aylık demo verisi ve örnek TÜFE alacak "
        "(mevcut veri önce yedeklenir).",
    ):
        with ui_errors():
            install_demo_data(services.repo, services.today())
            reset_services()
            flash("Demo verisi yüklendi.")
            st.rerun()

    st.markdown("#### Sıfırla")
    understood = st.checkbox(
        "Bütün işlemlerin, bütçelerin, hedeflerin ve kuralların silineceğini anlıyorum.",
        key="reset_understood",
    )
    if understood and confirm_action(
        "reset_data",
        "Bütün veriyi sıfırla",
        "Son kez soruyoruz: bütün veri varsayılan kategorilerle boş bir hâle getirilecek. "
        "Mevcut veri yedeklenir.",
        confirm_label="Evet, sıfırla",
    ):
        with ui_errors():
            services.repo.replace_data(default_app_data())
            reset_services()
            st.session_state.pop("reset_understood", None)
            flash("Veri sıfırlandı.")
            st.rerun()


def general_tab(services: ServiceContainer) -> None:
    """Genel ayarlar: bütçe uyarı eşiği."""
    current = int(services.budgets.warning_ratio * 100)
    with st.form("general_settings", border=False):
        percent = st.slider(
            "Bütçe uyarı eşiği (%)",
            min_value=int(MIN_WARNING_RATIO * 100),
            max_value=int(MAX_WARNING_RATIO * 100),
            value=current,
            help="Bir kategoride limitin bu oranı harcandığında sarı uyarı verilir.",
        )
        submitted = st.form_submit_button("Kaydet", type="primary")
    if submitted:
        with ui_errors():
            services.budgets.set_warning_ratio(Decimal(percent) / 100)
            flash(f"Uyarı eşiği %{percent} yapıldı.")
            st.rerun()
    st.caption("Para birimi: Türk lirası (₺). Tutarlar kuruş hassasiyetinde saklanır.")
