"""İşlemler: ekleme, filtreleme, düzenleme, silme ve CSV dışa aktarma."""

from datetime import date

import streamlit as st

from parapusula.enums import PaymentMethod, TransactionKind
from parapusula.exceptions import ValidationError
from parapusula.models import Transaction
from parapusula.services.container import ServiceContainer
from parapusula.services.transaction_filter import TransactionFilter
from parapusula.utils.dates import add_months, month_key, month_start
from parapusula.utils.money import amount_input_text, format_amount, parse_amount
from ui.components import (
    category_formatter,
    confirm_action,
    kind_selector,
    note,
    page_header,
    right_aligned,
    selection_key,
    transactions_frame,
)
from ui.state import flash, get_services, show_flash, ui_errors

DATE_FORMAT = "DD.MM.YYYY"
SORT_OPTIONS = {
    "Tarih (yeniden eskiye)": (lambda tx: (tx.date, tx.created_at), True),
    "Tarih (eskiden yeniye)": (lambda tx: (tx.date, tx.created_at), False),
    "Tutar (büyükten küçüğe)": (lambda tx: tx.amount, True),
    "Tutar (küçükten büyüğe)": (lambda tx: tx.amount, False),
}


def _category_options(
    services: ServiceContainer, kind: TransactionKind, keep: str | None = None
) -> list[str]:
    options = [c.id for c in services.categories.list_categories(kind, include_archived=False)]
    if keep and keep not in options:
        options.append(keep)
    return options


def _show_budget_alert(services: ServiceContainer, tx: Transaction) -> None:
    if tx.kind is not TransactionKind.EXPENSE:
        return
    alert = services.budgets.expense_alert(tx.category_id, month_key(tx.date), tx.amount)
    if alert is not None:
        flash(alert.message, "warning")


def add_form(services: ServiceContainer) -> None:
    """Yeni işlem formu."""
    kind = kind_selector("add_kind")
    categories = services.categories.category_map()
    with st.form("add_transaction", clear_on_submit=True, border=True):
        first, second, third = st.columns(3)
        amount_text = first.text_input("Tutar (₺)", placeholder="Örn. 1.250,50")
        day = second.date_input(
            "Tarih", value=services.today(), max_value=services.today(), format=DATE_FORMAT
        )
        category_id = third.selectbox(
            "Kategori",
            _category_options(services, kind),
            format_func=category_formatter(categories),
        )
        description = st.text_input("Açıklama", max_chars=200, placeholder="Örn. Migros alışverişi")
        payment = st.selectbox(
            "Ödeme yöntemi", list(PaymentMethod), format_func=lambda method: method.label
        )
        submitted = st.form_submit_button("Kaydet", type="primary")
    if submitted:
        with ui_errors():
            tx = services.transactions.add(
                kind=kind,
                amount=parse_amount(amount_text),
                day=day,
                category_id=category_id,
                description=description,
                payment_method=payment,
            )
            flash(f"{tx.kind.label} kaydedildi: {format_amount(tx.amount)}")
            _show_budget_alert(services, tx)
            st.rerun()


def filter_panel(services: ServiceContainer) -> TransactionFilter:
    """Filtre alanları; seçimlere göre bir ``TransactionFilter`` döndürür."""
    categories = services.categories.category_map()
    today = services.today()
    with st.expander("Filtreler", expanded=False):
        first, second, third = st.columns(3)
        period = first.date_input(
            "Tarih aralığı",
            value=(month_start(add_months(month_key(today), -2)), today),
            max_value=today,
            format=DATE_FORMAT,
            key="filter_dates",
        )
        kinds = second.multiselect(
            "Tür", list(TransactionKind), format_func=lambda kind: kind.label, key="filter_kinds"
        )
        methods = third.multiselect(
            "Ödeme yöntemi",
            list(PaymentMethod),
            format_func=lambda method: method.label,
            key="filter_methods",
        )
        category_ids = st.multiselect(
            "Kategoriler",
            list(categories),
            format_func=category_formatter(categories),
            key="filter_categories",
        )
        fourth, fifth, sixth = st.columns(3)
        search = fourth.text_input("Açıklamada ara", key="filter_search")
        min_text = fifth.text_input("En az tutar (₺)", key="filter_min")
        max_text = sixth.text_input("En çok tutar (₺)", key="filter_max")
    start, end = (period[0], period[-1]) if period else (None, None)
    try:
        min_amount = parse_amount(min_text) if min_text.strip() else None
        max_amount = parse_amount(max_text) if max_text.strip() else None
    except ValidationError as exc:
        note("Tutar filtresi yok sayıldı", exc.user_message, "warning")
        min_amount = max_amount = None
    return TransactionFilter(
        start_date=start,
        end_date=end,
        kinds=frozenset(kinds),
        category_ids=frozenset(category_ids),
        payment_methods=frozenset(methods),
        min_amount=min_amount,
        max_amount=max_amount,
        search=search,
    )


def edit_panel(services: ServiceContainer, tx: Transaction) -> None:
    """Seçilen işlemi düzenleme ve silme alanı."""
    categories = services.categories.category_map()
    st.subheader("Seçilen işlem")
    if tx.recurring_rule_id:
        st.caption("Bu işlem bir düzenli işlemden otomatik oluşturuldu.")
    kind = kind_selector(f"edit_kind_{tx.id}", default=tx.kind)
    options = _category_options(services, kind, tx.category_id if kind is tx.kind else None)
    with st.form(f"edit_{tx.id}", border=True):
        first, second, third = st.columns(3)
        amount_text = first.text_input("Tutar (₺)", value=amount_input_text(tx.amount))
        day = second.date_input(
            "Tarih", value=tx.date, max_value=services.today(), format=DATE_FORMAT
        )
        category_id = third.selectbox(
            "Kategori",
            options,
            index=options.index(tx.category_id) if tx.category_id in options else 0,
            format_func=category_formatter(categories),
        )
        description = st.text_input("Açıklama", value=tx.description, max_chars=200)
        methods = list(PaymentMethod)
        payment = st.selectbox(
            "Ödeme yöntemi",
            methods,
            index=methods.index(tx.payment_method),
            format_func=lambda method: method.label,
        )
        submitted = st.form_submit_button("Değişiklikleri kaydet", type="primary")
    if submitted:
        with ui_errors():
            services.transactions.update(
                tx.id,
                kind=kind,
                amount=parse_amount(amount_text),
                day=day,
                category_id=category_id,
                description=description,
                payment_method=payment,
            )
            flash("İşlem güncellendi.")
            st.rerun()
    if confirm_action(
        f"delete_tx_{tx.id}",
        "İşlemi sil",
        f"{tx.description or tx.kind.label} ({format_amount(tx.amount)}) silinecek. Emin misin?",
    ):
        with ui_errors():
            services.transactions.delete(tx.id)
            flash("İşlem silindi.")
            st.rerun()


def transaction_list(services: ServiceContainer) -> None:
    """Filtrelenmiş işlem listesi, toplamlar, dışa aktarma ve seçim."""
    criteria = filter_panel(services)
    sort_label = st.selectbox("Sıralama", list(SORT_OPTIONS), key="tx_sort")
    key, reverse = SORT_OPTIONS[sort_label]
    transactions = sorted(
        services.transactions.list_transactions(criteria), key=key, reverse=reverse
    )
    totals = services.transactions.totals(transactions)

    first, second, third, fourth = st.columns(4)
    first.metric("İşlem sayısı", totals.count)
    second.metric("Gelir", format_amount(totals.income))
    third.metric("Gider", format_amount(totals.expense))
    fourth.metric("Net", format_amount(totals.net, signed=True))

    if not transactions:
        st.caption("Seçili filtrelere uyan işlem yok.")
        return
    st.caption("Düzenlemek ya da silmek için tablodan bir satır seç.")
    event = st.dataframe(
        transactions_frame(transactions, services.categories.category_map()),
        hide_index=True,
        column_config=right_aligned("Tutar"),
        on_select="rerun",
        selection_mode="single-row",
        key=selection_key("tx_table", [tx.id for tx in transactions]),
    )
    st.download_button(
        "Filtrelenmiş işlemleri CSV indir",
        icon=":material/download:",
        data=services.transactions.export_csv(transactions),
        file_name=f"parapusula-islemler-{date.today().isoformat()}.csv",
        mime="text/csv",
    )
    rows = event.selection.rows if event is not None else []
    if rows and rows[0] < len(transactions):
        edit_panel(services, transactions[rows[0]])


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header("İşlemler")
    show_flash()
    with st.expander("Yeni işlem", expanded=True):
        add_form(services)
    st.subheader("Kayıtlar")
    transaction_list(services)


with ui_errors():
    render()
