"""Düzenli işlemler: kira, abonelik, burs gibi tekrarlayan gelir ve giderler."""

import pandas as pd
import streamlit as st

from parapusula.enums import Frequency, PaymentMethod, TransactionKind
from parapusula.models import RecurringRule
from parapusula.services.container import ServiceContainer
from parapusula.services.schedule import monthly_equivalent
from parapusula.utils.dates import TURKISH_WEEKDAYS, format_date
from parapusula.utils.money import (
    amount_input_text,
    format_amount,
    format_percent,
    parse_amount,
    round_to_kurus,
)
from ui.components import (
    category_formatter,
    confirm_action,
    kind_selector,
    page_header,
    right_aligned,
    selection_key,
)
from ui.state import flash, get_services, show_flash, ui_errors

DATE_FORMAT = "DD.MM.YYYY"


def _day_text(rule: RecurringRule) -> str:
    if rule.frequency is Frequency.WEEKLY:
        return f"Her {TURKISH_WEEKDAYS[rule.day - 1]}"
    if rule.frequency is Frequency.YEARLY:
        return f"Her yıl {rule.day}.{rule.start_date.month:02d}"
    return f"Her ayın {rule.day}. günü"


def rule_form(services: ServiceContainer, rule: RecurringRule | None = None) -> None:
    """Yeni kural ya da var olan kuralı düzenleme formu."""
    suffix = rule.id if rule else "new"
    kind = kind_selector(
        f"rule_kind_{suffix}", default=rule.kind if rule else TransactionKind.EXPENSE
    )
    categories = services.categories.category_map()
    options = [c.id for c in services.categories.list_categories(kind, include_archived=False)]
    if rule and rule.kind is kind and rule.category_id not in options:
        options.append(rule.category_id)
    frequencies = list(Frequency)
    frequency = st.radio(
        "Sıklık",
        frequencies,
        index=frequencies.index(rule.frequency) if rule else 0,
        format_func=lambda item: item.label,
        horizontal=True,
        key=f"rule_freq_{suffix}",
    )
    with st.form(f"rule_form_{suffix}", border=True):
        name = st.text_input("Ad", value=rule.name if rule else "", placeholder="Örn. Yurt ücreti")
        first, second, third = st.columns(3)
        amount_text = first.text_input(
            "Tutar (₺)", value=amount_input_text(rule.amount) if rule else ""
        )
        category_id = second.selectbox(
            "Kategori",
            options,
            index=options.index(rule.category_id) if rule and rule.category_id in options else 0,
            format_func=category_formatter(categories),
        )
        if frequency is Frequency.WEEKLY:
            day = third.selectbox(
                "Gün",
                list(range(1, 8)),
                index=(rule.day - 1) if rule and rule.day <= 7 else 0,
                format_func=lambda d: TURKISH_WEEKDAYS[d - 1],
            )
        else:
            day = third.number_input(
                "Ayın günü", min_value=1, max_value=31, value=rule.day if rule else 1, step=1
            )
        fourth, fifth, sixth = st.columns(3)
        start = fourth.date_input(
            "Başlangıç", value=rule.start_date if rule else services.today(), format=DATE_FORMAT
        )
        end = fifth.date_input(
            "Bitiş (isteğe bağlı)", value=rule.end_date if rule else None, format=DATE_FORMAT
        )
        methods = list(PaymentMethod)
        payment = sixth.selectbox(
            "Ödeme yöntemi",
            methods,
            index=methods.index(rule.payment_method) if rule else 0,
            format_func=lambda method: method.label,
        )
        active = st.checkbox("Aktif", value=rule.active if rule else True)
        st.caption(
            "31 gibi günler kısa aylarda ayın son gününe kayar. Yıllık kurallarda ay, "
            "başlangıç tarihinin ayıdır."
        )
        submitted = st.form_submit_button("Kaydet", type="primary")
    if not submitted:
        return
    with ui_errors():
        values = {
            "name": name,
            "kind": kind,
            "amount": parse_amount(amount_text),
            "category_id": category_id,
            "frequency": frequency,
            "day": int(day),
            "start_date": start,
            "end_date": end,
            "payment_method": payment,
            "active": active,
        }
        if rule:
            services.recurring.update(rule.id, **values)
            flash("Düzenli işlem güncellendi.")
        else:
            services.recurring.add(**values)
            flash("Düzenli işlem eklendi.")
        created = services.recurring.generate_due()
        if created:
            flash(f"Vadesi gelmiş {len(created)} işlem oluşturuldu.", "info")
        st.rerun()


def rules_table(services: ServiceContainer, rules: list[RecurringRule]) -> pd.DataFrame:
    """Kuralları gösterim tablosuna çevirir."""
    label = category_formatter(services.categories.category_map())
    return pd.DataFrame(
        {
            "Ad": [r.name for r in rules],
            "Tür": [r.kind.label for r in rules],
            "Tutar": [format_amount(r.amount) for r in rules],
            "Aylık karşılık": [format_amount(round_to_kurus(monthly_equivalent(r))) for r in rules],
            "Sıklık": [r.frequency.label for r in rules],
            "Zaman": [_day_text(r) for r in rules],
            "Kategori": [label(r.category_id) for r in rules],
            "Durum": ["Aktif" if r.active else "Durduruldu" for r in rules],
            "Bitiş": [format_date(r.end_date) if r.end_date else "—" for r in rules],
        }
    )


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header(
        "Düzenli ödemeler",
        lead=(
            "Kira, abonelik, burs gibi her ay tekrar eden kalemleri bir kez "
            "tanımla; zamanı gelince kendiliğinden eklenir."
        ),
    )
    show_flash()
    load = services.recurring.fixed_cost_load()
    first, second = st.columns(2)
    first.metric("Aylık sabit gider", format_amount(load.monthly_total))
    second.metric(
        "Sabit gider / ortalama gelir",
        format_percent(load.ratio) if load.ratio is not None else "gelir yok",
        help="Gelirinin ne kadarının daha ay başında sabit giderlere ayrıldığını gösterir.",
    )
    with st.expander("Yeni düzenli ödeme ya da gelir", expanded=False):
        rule_form(services)

    rules = services.recurring.list_rules()
    if not rules:
        st.caption("Henüz düzenli işlem yok. Kira, burs ya da abonelikleri ekleyebilirsin.")
        return
    st.subheader("Kurallar")
    event = st.dataframe(
        rules_table(services, rules),
        hide_index=True,
        column_config=right_aligned("Tutar", "Aylık karşılık"),
        on_select="rerun",
        selection_mode="single-row",
        key=selection_key("rules_table", [rule.id for rule in rules]),
    )
    st.caption(
        "Vadesi gelen işlemler uygulama açıldığında otomatik oluşturulur. "
        "Düzenlemek ya da silmek için bir satır seç."
    )
    if st.button("Vadesi gelenleri şimdi oluştur"):
        with ui_errors():
            created = services.recurring.generate_due()
            flash(f"{len(created)} işlem oluşturuldu." if created else "Vadesi gelen işlem yok.")
            st.rerun()
    rows = event.selection.rows if event is not None else []
    if rows and rows[0] < len(rules):
        rule = rules[rows[0]]
        st.subheader(rule.name)
        rule_form(services, rule)
        if confirm_action(
            f"delete_rule_{rule.id}",
            "Kuralı sil",
            f"'{rule.name}' silinecek. Daha önce oluşturulan işlemler silinmez, yalnızca "
            "kuralla bağlantıları kalkar. Emin misin?",
        ):
            with ui_errors():
                services.recurring.delete(rule.id)
                flash("Düzenli işlem silindi.")
                st.rerun()


with ui_errors():
    render()
