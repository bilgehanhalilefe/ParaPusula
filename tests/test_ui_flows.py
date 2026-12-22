"""Arayüz akış testleri: düğmelere basıp formları doldurarak uçtan uca senaryolar.

Duman testleri sayfaların açıldığını gösterir; buradaki testler ise kullanıcının
yaptığı işlemlerin (onaylı silme, demo yükleme, iki aşamalı sıfırlama, form
gönderme) veriye doğru yansıdığını kontrol eder.
"""

from datetime import timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from streamlit.testing.v1.element_tree import Button, TextInput

from parapusula.config import PUBLIC_DEMO_ENV, PUBLIC_DEMO_NOTICE
from parapusula.enums import TransactionKind
from parapusula.exceptions import StorageError
from parapusula.services.container import ServiceContainer, build_services
from parapusula.storage.json_repository import JsonRepository
from parapusula.storage.memory_repository import MemoryRepository
from parapusula.utils.dates import month_key
from tests.ui_support import (
    APP,
    TODAY,
    assert_clean,
    make_services,
    redirect_file_logging,
    run_app,
)
from ui.components import selection_key
from ui.state import build_repository


@pytest.fixture(autouse=True)
def _no_file_logging(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    redirect_file_logging(monkeypatch, tmp_path)


def _button(app: AppTest, label: str, form: str | None = None) -> Button:
    """Etikete (ve istenirse forma) göre düğmeyi bulur."""
    matches = [b for b in app.button if b.label == label and (form is None or b.form_id == form)]
    assert matches, f"'{label}' düğmesi bulunamadı"
    return matches[0]


def _text_input(app: AppTest, label: str, form: str) -> TextInput:
    matches = [w for w in app.text_input if w.label == label and w.form_id == form]
    assert matches, f"'{label}' alanı bulunamadı"
    return matches[0]


def test_copy_previous_month_budget() -> None:
    services = make_services(with_demo=True)
    current = month_key(TODAY)
    assert current not in services.repo.get_data().budgets  # demo bütçesi devralınıyor
    app = run_app(services, "ui/pages/butceler.py")
    _button(app, "Geçen ayın bütçesini kopyala").click().run()
    assert_clean(app)
    assert current in services.repo.get_data().budgets


def test_generate_due_recurring_button_is_idempotent() -> None:
    services = make_services(with_demo=True)
    app = run_app(services, "ui/pages/duzenli_islemler.py")
    before = len(services.repo.get_data().transactions)
    _button(app, "Vadesi gelenleri şimdi oluştur").click().run()
    assert_clean(app)
    # Açılışta vadesi gelenler zaten oluşturulduğu için ikinci kez hiçbir şey eklenmez.
    assert len(services.repo.get_data().transactions) == before


def test_add_goal_and_contribution() -> None:
    services = make_services(with_demo=True)
    app = run_app(services, "ui/pages/hedefler.py")
    _text_input(app, "Hedef adı", "new_goal").input("Yaz tatili")
    _text_input(app, "Hedef tutar (₺)", "new_goal").input("12.500")
    _button(app, "Hedefi ekle").click().run()
    assert_clean(app)
    goal = next(g for g in services.repo.get_data().goals if g.name == "Yaz tatili")
    assert goal.target_amount == 1_250_000

    _text_input(app, "Tutar (₺)", f"contribution_{goal.id}").input("750,50")
    _button(app, "Katkıyı kaydet", f"contribution_{goal.id}").click().run()
    assert_clean(app)
    assert services.goals.get(goal.id).saved_amount == 75_050


def test_delete_goal_asks_for_confirmation() -> None:
    services = make_services(with_demo=True)
    goal = services.repo.get_data().goals[0]
    app = run_app(services, "ui/pages/hedefler.py")

    app.button(key=f"delete_goal_{goal.id}_ask").click().run()
    assert any(g.id == goal.id for g in services.repo.get_data().goals)  # henüz silinmedi
    app.button(key=f"delete_goal_{goal.id}_no").click().run()  # vazgeç
    assert any(g.id == goal.id for g in services.repo.get_data().goals)

    app.button(key=f"delete_goal_{goal.id}_ask").click().run()
    app.button(key=f"delete_goal_{goal.id}_yes").click().run()
    assert_clean(app)
    assert all(g.id != goal.id for g in services.repo.get_data().goals)


def test_settings_demo_load_requires_confirmation() -> None:
    services = make_services(with_demo=False)
    app = run_app(services, "ui/pages/ayarlar.py")
    app.button(key="load_demo_ask").click().run()
    assert not services.repo.get_data().transactions  # onay olmadan yüklenmez
    app.button(key="load_demo_yes").click().run()
    assert_clean(app)
    assert services.repo.get_data().transactions
    assert services.repo.load_cpi().is_sample


def test_reset_needs_checkbox_and_confirmation() -> None:
    services = make_services(with_demo=True)
    app = run_app(services, "ui/pages/ayarlar.py")
    keys = {b.key for b in app.button}
    assert "reset_data_ask" not in keys  # kutu işaretlenmeden düğme görünmez

    app.checkbox(key="reset_understood").check().run()
    app.button(key="reset_data_ask").click().run()
    assert services.repo.get_data().transactions  # ikinci onay bekleniyor
    app.button(key="reset_data_yes").click().run()
    assert_clean(app)
    data = services.repo.get_data()
    assert not data.transactions
    assert data.categories  # varsayılan kategoriler geri gelir


def test_add_category_with_icon_and_color() -> None:
    services = make_services(with_demo=False)
    app = run_app(services, "ui/pages/ayarlar.py")
    _text_input(app, "Ad", "new_category").input("Spor salonu")
    _text_input(app, "Simge", "new_category").input("S")
    _button(app, "Ekle", "new_category").click().run()
    assert_clean(app)
    category = next(c for c in services.repo.get_data().categories if c.name == "Spor salonu")
    assert category.icon == "S"
    assert category.color.startswith("#")


def test_warning_ratio_setting() -> None:
    services = make_services(with_demo=True)
    app = run_app(services, "ui/pages/ayarlar.py")
    app.slider[0].set_value(70)
    _button(app, "Kaydet", "general_settings").click().run()
    assert_clean(app)
    assert services.budgets.warning_ratio * 100 == 70


def test_local_mode_uses_json_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PUBLIC_DEMO_ENV, raising=False)
    assert isinstance(build_repository(), JsonRepository)


def test_public_demo_gives_each_visitor_separate_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """Herkese açık denemede bir ziyaretçinin sıfırlaması ötekini etkilememeli."""
    monkeypatch.setenv(PUBLIC_DEMO_ENV, "1")
    first = AppTest.from_file(APP, default_timeout=60)
    first.run()
    second = AppTest.from_file(APP, default_timeout=60)
    second.run()
    first_repo = first.session_state["services"].repo
    second_repo = second.session_state["services"].repo
    assert isinstance(first_repo, MemoryRepository)
    assert first_repo is not second_repo
    assert first_repo.get_data().transactions  # demo verisi hazır gelir
    assert any(PUBLIC_DEMO_NOTICE in caption.value for caption in first.sidebar.caption)
    assert_clean(first)

    first.switch_page("ui/pages/ayarlar.py")
    first.run()
    first.checkbox(key="reset_understood").check().run()
    first.button(key="reset_data_ask").click().run()
    first.button(key="reset_data_yes").click().run()
    assert_clean(first)
    assert not first_repo.get_data().transactions
    assert second_repo.get_data().transactions


def test_apply_suggested_limits() -> None:
    services = make_services(with_demo=True)
    current = month_key(TODAY)
    app = run_app(services, "ui/pages/butceler.py")
    app.button(key=f"apply_suggestion_{current}").click().run()
    assert_clean(app)
    limits = services.repo.get_data().budgets[current]
    assert limits["kira_yurt"] == 500_000  # düzenli ödeme kısılmaz
    assert limits["market"] % 5_000 == 0


def test_cut_plan_updates_savings() -> None:
    services = make_services(with_demo=True)
    app = run_app(services, "ui/pages/kisma_plani.py")
    assert app.metric[0].value == "0,00 ₺"
    app.slider(key="cut_yemek_kafe").set_value(20).run()
    assert_clean(app)
    assert app.metric[0].value != "0,00 ₺"


def test_dashboard_shows_daily_allowance() -> None:
    services = make_services(with_demo=True)
    app = run_app(services)
    assert_clean(app)
    assert any("pp-today-figure" in block.value for block in app.markdown)


def _run_part(services: ServiceContainer, page: str, call: str) -> AppTest:
    """Sayfanın tek bir bölümünü çalıştırır (AppTest tabloda satır seçemediği için)."""
    source = Path(APP).parent.joinpath("ui", "pages", page).read_text(encoding="utf-8")
    definitions = source.rsplit("\nwith ui_errors():\n    render()", 1)[0]
    script = f"{definitions}\n\nservices = get_services()\n{call}\n"
    app = AppTest.from_string(script, default_timeout=60)
    app.session_state["services"] = services
    return app.run()


def test_editing_income_keeps_its_kind() -> None:
    services = make_services(with_demo=True)
    tx = next(
        t for t in services.transactions.list_transactions() if t.kind is TransactionKind.INCOME
    )
    app = _run_part(
        services, "islemler.py", f"edit_panel(services, services.transactions.get({tx.id!r}))"
    )
    _button(app, "Değişiklikleri kaydet").click().run()
    assert_clean(app)
    saved = services.transactions.get(tx.id)
    assert (saved.kind, saved.category_id) == (tx.kind, tx.category_id)


def test_editing_income_rule_keeps_its_kind() -> None:
    services = make_services(with_demo=True)
    rule = next(r for r in services.recurring.list_rules() if r.kind is TransactionKind.INCOME)
    app = _run_part(
        services,
        "duzenli_islemler.py",
        f"rule_form(services, services.recurring.get({rule.id!r}))",
    )
    _button(app, "Kaydet").click().run()
    assert_clean(app)
    saved = services.recurring.get(rule.id)
    assert (saved.kind, saved.category_id) == (rule.kind, rule.category_id)


def test_archived_category_is_not_offered_for_new_transactions() -> None:
    services = make_services(with_demo=True)
    services.categories.set_archived("giyim", True)
    app = run_app(services, "ui/pages/islemler.py")
    assert not any("Giyim" in option for option in app.selectbox[0].options)


def test_due_payments_are_generated_when_the_day_changes() -> None:
    today = [TODAY]
    services = build_services(make_services(with_demo=True).repo, clock=lambda: today[0])
    app = run_app(services)
    before = len(services.repo.get_data().transactions)
    today[0] = TODAY + timedelta(days=5)  # uygulama açık kaldı; 20'sindeki ödeme geldi
    app.run()
    assert_clean(app)
    assert len(services.repo.get_data().transactions) > before


def test_unopenable_data_shows_one_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> JsonRepository:
        raise StorageError("Dosya açılamadı.")

    monkeypatch.setattr("ui.state.build_repository", broken)
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert [error.value for error in app.error] == ["Dosya açılamadı."]


def test_selection_key_changes_with_rows() -> None:
    assert selection_key("t", ["a", "b"]) == selection_key("t", ["a", "b"])
    assert selection_key("t", ["a", "b"]) != selection_key("t", ["b"])
