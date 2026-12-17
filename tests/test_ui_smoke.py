"""Arayüz duman testleri: her sayfa demo verisiyle ve boş veriyle hatasız açılmalı.

Streamlit'in ``AppTest`` aracı sayfaları tarayıcı olmadan çalıştırır. Servisler
oturum durumuna önceden konur; böylece testler gerçek veri dosyasına dokunmaz.
"""

import logging
from pathlib import Path

import pytest
from _pytest.logging import LogCaptureFixture

from tests.ui_support import (
    PAGES,
    assert_clean,
    make_services,
    redirect_file_logging,
    run_app,
    ui_log_records,
)


@pytest.fixture(autouse=True)
def _no_file_logging(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    redirect_file_logging(monkeypatch, tmp_path)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_with_demo_data(page: str, caplog: LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="parapusula.ui")
    app = run_app(make_services(with_demo=True), page)
    assert_clean(app)
    assert app.title
    # Sayfa açılırken ui_errors hiçbir hata yakalamamalı (beklenen ya da beklenmeyen).
    assert not ui_log_records(caplog)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_data(page: str, caplog: LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="parapusula.ui")
    app = run_app(make_services(with_demo=False), page)
    assert_clean(app)
    assert not ui_log_records(caplog)


def test_welcome_screen_loads_demo() -> None:
    services = make_services(with_demo=False)
    app = run_app(services)
    assert "nereye gidiyor" in app.title[0].value
    app.button(key="welcome_demo").click().run()
    # Demo yüklendikten sonra servisler sıfırlanır; depo artık dolu olmalı.
    assert services.repo.get_data().transactions
    assert_clean(app)


def test_add_transaction_form() -> None:
    services = make_services(with_demo=True)
    before = len(services.repo.get_data().transactions)
    app = run_app(services, "ui/pages/islemler.py")
    app.text_input[0].input("125,50")
    app.button[0].click().run()
    assert_clean(app)
    assert len(services.repo.get_data().transactions) == before + 1


def test_invalid_amount_shows_turkish_error(caplog: LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="parapusula.ui")
    services = make_services(with_demo=True)
    app = run_app(services, "ui/pages/islemler.py")
    app.text_input[0].input("abc")
    app.button[0].click().run()
    assert not app.exception
    assert any("geçerli bir tutar" in e.value or "Tutar" in e.value for e in app.error), [
        e.value for e in app.error
    ]
    # Yakalanan hata günlüğe de yazılır (duman testlerinin dayandığı davranış).
    assert ui_log_records(caplog)
