"""Hedefler: birikim hedefleri, katkılar ve ilerleme."""

from datetime import timedelta

import streamlit as st

from parapusula.models import Goal
from parapusula.services.container import ServiceContainer
from parapusula.services.goal_service import GoalProgress, GoalStatus
from parapusula.utils.dates import format_date, format_month, month_key
from parapusula.utils.money import amount_input_text, format_amount, format_percent, parse_amount
from ui.components import confirm_action, note, page_header
from ui.state import flash, get_services, show_flash, ui_errors

DATE_FORMAT = "DD.MM.YYYY"
STATUS_TONES = {
    GoalStatus.COMPLETED: "positive",
    GoalStatus.ON_TRACK: "info",
    GoalStatus.BEHIND: "warning",
}


def new_goal_form(services: ServiceContainer) -> None:
    """Yeni hedef formu."""
    today = services.today()
    with st.form("new_goal", clear_on_submit=True, border=True):
        first, second, third = st.columns(3)
        name = first.text_input("Hedef adı", placeholder="Örn. Yeni laptop")
        amount_text = second.text_input("Hedef tutar (₺)", placeholder="Örn. 45.000")
        target = third.date_input(
            "Hedef tarih",
            value=today + timedelta(days=180),
            min_value=today,
            format=DATE_FORMAT,
        )
        submitted = st.form_submit_button("Hedefi ekle", type="primary")
    if submitted:
        with ui_errors():
            services.goals.add(name, parse_amount(amount_text), target)
            flash(f"'{name}' hedefi eklendi.")
            st.rerun()


def _summary_text(progress: GoalProgress) -> str:
    goal = progress.goal
    if progress.status is GoalStatus.COMPLETED:
        return f"{format_amount(goal.target_amount)} biriktirildi, hedef tamam."
    if progress.is_overdue:
        return (
            f"Hedef tarihi geçti, {format_amount(progress.remaining)} eksik kaldı. "
            "Düzenle bölümünden yeni bir tarih belirleyebilirsin."
        )
    lines = [
        f"Kalan {format_amount(progress.remaining)}.",
        f"Hedefe {progress.months_left} ay var; yetişmek için ayda "
        f"{format_amount(progress.required_monthly)} ayırman gerekiyor.",
        f"Son üç ayda ayda ortalama {format_amount(progress.recent_monthly_rate)} ayırdın.",
    ]
    if progress.estimated_completion:
        lines.append(
            f"Bu hızla {format_month(month_key(progress.estimated_completion))} civarında biter."
        )
    elif progress.recent_monthly_rate:
        lines.append("Bu hızla bitmesi 100 yıldan uzun sürer.")
    else:
        lines.append("Son üç ayda katkı olmadığı için bitiş tarihi tahmin edilemiyor.")
    return " ".join(lines)


def contribution_history(services: ServiceContainer, goal: Goal) -> None:
    """Geçmiş katkılar ve yanlış girilen katkıyı silme."""
    items = goal.contributions

    def label(position: int) -> str:
        return f"{format_date(items[position].date)}, {format_amount(items[position].amount)}"

    position = st.selectbox(
        f"Geçmiş katkılar ({len(items)})",
        list(reversed(range(len(items)))),
        format_func=label,
        key=f"contribution_pick_{goal.id}",
    )
    if confirm_action(
        f"delete_contribution_{goal.id}",
        "Seçili katkıyı sil",
        f"{label(position)} tutarındaki katkı silinecek. Emin misin?",
    ):
        with ui_errors():
            services.goals.remove_contribution(goal.id, position)
            st.session_state.pop(f"contribution_pick_{goal.id}", None)
            flash("Katkı silindi.")
            st.rerun()


def goal_card(services: ServiceContainer, progress: GoalProgress) -> None:
    """Tek bir hedefin kartı: ilerleme, katkı ekleme, düzenleme, silme."""
    goal = progress.goal
    today = services.today()
    with st.container(border=True):
        st.subheader(goal.name)
        st.caption(
            f"Hedef: {format_amount(goal.target_amount)}, "
            f"tarih: {format_date(goal.target_date)}, durum: {progress.status.label}"
        )
        st.progress(
            float(progress.ratio),
            text=f"{format_amount(progress.saved)} / {format_amount(goal.target_amount)} "
            f"({format_percent(progress.ratio)})",
        )
        note(progress.status.label, _summary_text(progress), STATUS_TONES[progress.status])

        with st.expander("Katkı ekle"):
            with st.form(f"contribution_{goal.id}", clear_on_submit=True, border=False):
                first, second = st.columns(2)
                amount_text = first.text_input("Tutar (₺)")
                day = second.date_input("Tarih", value=today, max_value=today, format=DATE_FORMAT)
                submitted = st.form_submit_button("Katkıyı kaydet", type="primary")
            if submitted:
                with ui_errors():
                    services.goals.add_contribution(goal.id, parse_amount(amount_text), day)
                    flash(f"'{goal.name}' hedefine katkı eklendi.")
                    st.rerun()
            if goal.contributions:
                contribution_history(services, goal)

        with st.expander("Düzenle ya da sil"):
            with st.form(f"edit_goal_{goal.id}", border=False):
                first, second, third = st.columns(3)
                name = first.text_input("Hedef adı", value=goal.name)
                amount_text = second.text_input(
                    "Hedef tutar (₺)", value=amount_input_text(goal.target_amount)
                )
                target = third.date_input("Hedef tarih", value=goal.target_date, format=DATE_FORMAT)
                saved = st.form_submit_button("Değişiklikleri kaydet")
            if saved:
                with ui_errors():
                    services.goals.update(goal.id, name, parse_amount(amount_text), target)
                    flash("Hedef güncellendi.")
                    st.rerun()
            if confirm_action(
                f"delete_goal_{goal.id}",
                "Hedefi sil",
                f"'{goal.name}' hedefi ve bütün katkı kayıtları silinecek. Emin misin?",
            ):
                with ui_errors():
                    services.goals.delete(goal.id)
                    flash("Hedef silindi.")
                    st.rerun()


def render() -> None:
    """Sayfayı çizer."""
    services = get_services()
    page_header(
        "Hedefler",
        lead=(
            "Biriktirdiğin para hesabında kalır; katkılar yalnızca hangi hedefe "
            "ayrıldığını gösterir."
        ),
    )
    show_flash()
    with st.expander("Yeni hedef", expanded=not services.goals.list_goals()):
        new_goal_form(services)
    progresses = services.goals.all_progress()
    if not progresses:
        st.caption("Henüz hedef yok. Örneğin yeni bir laptop için birikim hedefi koyabilirsin.")
        return
    columns = st.columns(2, gap="large")
    for index, progress in enumerate(progresses):
        with columns[index % 2]:
            goal_card(services, progress)
    st.caption(
        "Katkılar birikim kaydıdır; işlem listesine gider olarak eklenmez. "
        "Gereken aylık tutar = kalan tutar / kalan ay."
    )


with ui_errors():
    render()
