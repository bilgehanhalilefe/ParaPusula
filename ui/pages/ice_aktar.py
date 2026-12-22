"""Ekstre içe aktarma: CSV/XLSX yükleme, sütun eşleme, önizleme ve kaydetme."""

import pandas as pd
import streamlit as st

from parapusula.enums import TransactionKind
from parapusula.models import Category
from parapusula.services.container import ServiceContainer
from parapusula.services.importer import PreviewRow
from parapusula.services.statement_reader import (
    ColumnMapping,
    DateFormat,
    RawStatement,
    read_statement,
    suggest_date_format,
    suggest_mapping,
)
from parapusula.utils.dates import format_date
from parapusula.utils.money import format_amount
from ui.components import note, page_header
from ui.state import flash, get_services, show_flash, ui_errors

STATEMENT_KEY = "import_statement"
PREVIEW_KEY = "import_preview"
VERSION_KEY = "import_version"
NONE_OPTION = "— yok —"
AMOUNT_MODES = ("Tek tutar sütunu (eksi = gider)", "Ayrı borç / alacak sütunları")


def _category_labels(categories: list[Category]) -> dict[str, str]:
    """Kategori kimliği → tabloda görünen benzersiz ad."""
    labels: dict[str, str] = {}
    seen: set[str] = set()
    for category in categories:
        label = category.name
        if label in seen:
            label = f"{label} ({category.kind.label.lower()})"
        seen.add(label)
        labels[category.id] = label
    return labels


def _status(row: PreviewRow) -> str:
    if row.error:
        return f"Hata: {row.error}"
    if row.is_duplicate:
        return "Zaten kayıtlı"
    if row.matched_id:
        return f"Uygulamada var: {row.matched_name}"
    return "Eklenecek"


def _index(options: list[str], value: str | None) -> int:
    return options.index(value) if value in options else 0


def mapping_form(statement: RawStatement) -> ColumnMapping | None:
    """Sütun eşleme formu; "Önizle"ye basıldığında eşlemeyi döndürür."""
    suggestion = suggest_mapping(statement.columns)
    columns = statement.columns
    optional = [NONE_OPTION, *columns]
    formats = list(DateFormat)
    date_guess = suggestion.date_column if suggestion else columns[0]
    suggested_format = suggest_date_format(statement, date_guess)
    with st.form("mapping_form", border=True):
        st.markdown("**Sütun eşleme.** Önerilen eşleme otomatik seçildi, kontrol et.")
        first, second, third = st.columns(3)
        date_column = first.selectbox(
            "Tarih sütunu", columns, index=_index(columns, suggestion and suggestion.date_column)
        )
        description_column = second.selectbox(
            "Açıklama sütunu",
            columns,
            index=_index(columns, suggestion and suggestion.description_column),
        )
        date_format = third.selectbox(
            "Tarih biçimi",
            formats,
            index=formats.index(suggested_format),
            format_func=lambda item: item.label,
        )
        has_split = bool(suggestion and not suggestion.amount_column and suggestion.debit_column)
        mode = st.radio("Tutar", AMOUNT_MODES, index=int(has_split), horizontal=True)
        fourth, fifth, sixth = st.columns(3)
        amount_column = fourth.selectbox(
            "Tutar sütunu",
            optional,
            index=_index(optional, suggestion and suggestion.amount_column),
        )
        debit_column = fifth.selectbox(
            "Borç (gider) sütunu",
            optional,
            index=_index(optional, suggestion and suggestion.debit_column),
        )
        credit_column = sixth.selectbox(
            "Alacak (gelir) sütunu",
            optional,
            index=_index(optional, suggestion and suggestion.credit_column),
        )
        invert = st.checkbox("İşaretleri ters çevir (bankam gideri artı yazıyor)")
        submitted = st.form_submit_button("Önizle", type="primary")
    if not submitted:
        return None

    def pick(value: str) -> str | None:
        return None if value == NONE_OPTION else value

    single = mode == AMOUNT_MODES[0]
    return ColumnMapping(
        date_column=date_column,
        description_column=description_column,
        amount_column=pick(amount_column) if single else None,
        debit_column=None if single else pick(debit_column),
        credit_column=None if single else pick(credit_column),
        date_format=date_format,
        invert_sign=invert,
    )


def preview_editor(services: ServiceContainer, rows: list[PreviewRow]) -> list[PreviewRow]:
    """Önizleme tablosu; kategoriler düzeltilebilir. Düzeltilmiş satırları döndürür."""
    categories = services.categories.list_categories()
    labels = _category_labels(categories)
    by_label = {label: category_id for category_id, label in labels.items()}
    table = pd.DataFrame(
        {
            "Ekle": [row.will_import for row in rows],
            "Satır": [row.row_number for row in rows],
            "Tarih": [format_date(row.date) if row.date else "—" for row in rows],
            "Açıklama": [row.description for row in rows],
            "Tutar": [
                format_amount(row.amount if row.kind is TransactionKind.INCOME else -row.amount)
                if row.kind
                else "—"
                for row in rows
            ],
            "Kategori": [labels.get(row.category_id or "", None) for row in rows],
            "Durum": [_status(row) for row in rows],
        }
    )
    edited = st.data_editor(
        table,
        hide_index=True,
        disabled=["Satır", "Tarih", "Açıklama", "Tutar", "Durum"],
        column_config={
            "Tutar": st.column_config.TextColumn(alignment="right"),
            "Ekle": st.column_config.CheckboxColumn(width="small"),
            "Kategori": st.column_config.SelectboxColumn(
                options=list(labels.values()), required=True, width="medium"
            ),
        },
        key=f"preview_editor_{st.session_state.get(VERSION_KEY, 0)}",
    )
    result: list[PreviewRow] = []
    for row, label, selected in zip(rows, edited["Kategori"], edited["Ekle"], strict=True):
        category_id = by_label.get(label) if isinstance(label, str) else None
        if row.importable and category_id:
            row = services.importer.with_category(row, category_id)
        if row.importable:
            row = services.importer.with_selection(row, bool(selected))
        result.append(row)
    return result


def rule_from_correction(
    services: ServiceContainer, original: list[PreviewRow], edited: list[PreviewRow]
) -> None:
    """Kullanıcının düzelttiği satırlardan otomatik kategori kuralı oluşturma."""
    corrected = [
        new for old, new in zip(original, edited, strict=True) if new.category_id != old.category_id
    ]
    if not corrected:
        return
    labels = _category_labels(services.categories.list_categories())
    with st.expander(f"Düzeltmelerden kural oluştur ({len(corrected)} düzeltme)"):
        st.caption("Bir dahaki ekstrede aynı açıklamalar otomatik olarak doğru kategoriye düşsün.")
        with st.form("rule_from_correction", border=False):
            choice = st.selectbox(
                "Düzeltilen satır",
                range(len(corrected)),
                format_func=lambda i: (
                    f"{corrected[i].description} → {labels.get(corrected[i].category_id or '', '')}"
                ),
            )
            keyword = st.text_input(
                "Anahtar kelime (açıklamada geçmesi yeterli)",
                help="Boş bırakırsan açıklamanın tamamı kullanılır.",
            )
            submitted = st.form_submit_button("Kuralı ekle")
        if submitted:
            with ui_errors():
                row = corrected[choice]
                services.rules.add(keyword.strip() or row.description, row.category_id or "")
                statement = st.session_state[STATEMENT_KEY][1]
                st.session_state[PREVIEW_KEY] = (
                    st.session_state[PREVIEW_KEY][0],
                    services.importer.preview(statement, st.session_state[PREVIEW_KEY][0]),
                )
                st.session_state[VERSION_KEY] = st.session_state.get(VERSION_KEY, 0) + 1
                flash("Kural eklendi ve önizleme yeniden kategorilendirildi.")
                st.rerun()


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header(
        "Ekstre yükle",
        lead=(
            "Bankandan indirdiğin CSV ya da Excel dosyasını yükle; satırlar "
            "kategorilere ayrılır, daha önce eklenenler atlanır."
        ),
    )
    show_flash()
    st.caption(
        "Desteklenen dosyalar: .csv ve .xlsx. Tablodan önceki hesap bilgisi "
        "satırları kendiliğinden atlanır. "
        "Örnek dosya: sample_data/ornek_ekstre.csv"
    )
    upload = st.file_uploader("Ekstre dosyası", type=["csv", "xlsx"])
    if upload is None:
        for key in (STATEMENT_KEY, PREVIEW_KEY):
            st.session_state.pop(key, None)
        return
    stored = st.session_state.get(STATEMENT_KEY)
    if stored is None or stored[0] != upload.file_id:
        st.session_state.pop(PREVIEW_KEY, None)
        statement = read_statement(upload.getvalue(), upload.name)
        st.session_state[STATEMENT_KEY] = (upload.file_id, statement)
    statement: RawStatement = st.session_state[STATEMENT_KEY][1]
    details = f"{len(statement.rows)} satır, {len(statement.columns)} sütun"
    if statement.encoding:
        details += f", kodlama {statement.encoding}, ayraç '{statement.delimiter}'"
    st.caption(f"Dosya okundu: {details}.")
    with st.expander("Ham veri (ilk 5 satır)"):
        st.dataframe(pd.DataFrame(statement.rows[:5], columns=statement.columns), hide_index=True)

    mapping = mapping_form(statement)
    if mapping is not None:
        with ui_errors():
            st.session_state[PREVIEW_KEY] = (mapping, services.importer.preview(statement, mapping))
            st.session_state[VERSION_KEY] = st.session_state.get(VERSION_KEY, 0) + 1
    if PREVIEW_KEY not in st.session_state:
        return
    rows: list[PreviewRow] = st.session_state[PREVIEW_KEY][1]
    matched = sum(1 for row in rows if row.matched_id)
    duplicates = sum(1 for row in rows if row.is_duplicate)
    errors = sum(1 for row in rows if row.error)
    st.subheader("Önizleme")
    summary = st.columns(3)
    if matched:
        note(
            f"{matched} satır uygulamada zaten var gibi görünüyor",
            "Aynı tutarda ve yakın tarihte, elle ya da düzenli ödemeyle girilmiş bir kayıt "
            'bulundu. Çift sayılmasın diye seçilmedi; farklı bir harcamaysa "Ekle" kutusunu '
            "işaretle.",
            "warning",
        )
    edited = preview_editor(services, rows)
    new_count = sum(1 for row in edited if row.will_import)
    summary[0].metric("Eklenecek", new_count)
    summary[1].metric("Zaten kayıtlı", duplicates + matched)
    summary[2].metric("Hatalı satır", errors)
    rule_from_correction(services, rows, edited)
    save_label = f"{new_count} işlemi kaydet" if new_count else "Eşleşmeleri kaydet"
    if st.button(save_label, type="primary", disabled=not new_count and not matched):
        with ui_errors():
            result = services.importer.commit(edited)
            message = f"{result.added} işlem eklendi."
            if result.duplicates:
                message += f" {result.duplicates} mükerrer satır atlandı."
            if result.matched:
                message += f" {result.matched} satır var olan kayıtla eşleştirildi."
            if result.errors:
                message += f" {result.errors} hatalı satır eklenmedi."
            flash(message)
            if result.uncategorized:
                flash(
                    f"{result.uncategorized} işlem 'Diğer' kategorisine düştü. İşlemler "
                    "sayfasından düzeltebilir, Ayarlar'dan yeni kural ekleyebilirsin.",
                    "info",
                )
            st.session_state.pop(PREVIEW_KEY, None)
            st.rerun()


with ui_errors():
    render()
