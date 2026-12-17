"""Arayüz duman testleri: her sayfa demo verisiyle ve boş veriyle hatasız açılmalı.

Streamlit'in ``AppTest`` aracı sayfaları tarayıcı olmadan çalıştırır. Servisler
oturum durumuna önceden konur; böylece testler gerçek veri dosyasına dokunmaz.
"""

import logging
from datetime import date
from pathlib import Path

import pytest
from _pytest.logging import LogCaptureFixture
from streamlit.testing.v1 import AppTest

from parapusula.demo import generate_demo_data
from parapusula.demo.sample_cpi import build_sample_cpi
from parapusula.services.container import ServiceContainer, build_services
from parapusula.storage.memory_repository import MemoryRepository

APP = str(Path(__file__).resolve().parent.parent / "app.py")
TODAY = date(2026, 12, 17)
PAGES = [
    "ui/pages/panel.py",
    "ui/pages/islemler.py",
    "ui/pages/analiz.py",
    "ui/pages/ice_aktar.py",
    "ui/pages/butceler.py",
    "ui/pages/duzenli_islemler.py",
    "ui/pages/hedefler.py",
    "ui/pages/oneriler.py",
    "ui/pages/ayarlar.py",
]


def _services(with_demo: bool) -> ServiceContainer:
    data = generate_demo_data(TODAY) if with_demo else None
    repo = MemoryRepository(data, build_sample_cpi())
    return build_services(repo, clock=lambda: TODAY)


def _run(services: ServiceContainer, page: str | None = None) -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["services"] = services
    app.run()
    if page:
        app.switch_page(page)
        app.run()
    return app


UNEXPECTED = "Beklenmeyen bir hata"


def _assert_clean(app: AppTest) -> None:
    """Ham hata da, ``ui_errors`` tarafından yakalanan beklenmeyen hata da olmamalı.

    ``st.error`` uygulamada kritik uyarılar için de kullanıldığından yalnızca
    genel hata mesajı aranır.
    """
    assert not app.exception, [e.message for e in app.exception]
    unexpected = [e.value for e in app.error if UNEXPECTED in e.value]
    assert not unexpected, unexpected


def _ui_log_records(caplog: LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name.startswith("parapusula.ui")]


@pytest.fixture(autouse=True)
def _no_file_logging(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Testler projenin logs/ klasörüne yazmasın."""
    import parapusula.logging_setup as logging_setup

    original = logging_setup.setup_logging
    monkeypatch.setattr(logging_setup, "setup_logging", lambda: original(tmp_path))


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_with_demo_data(page: str, caplog: LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="parapusula.ui")
    app = _run(_services(with_demo=True), page)
    _assert_clean(app)
    assert app.title
    # Sayfa açılırken ui_errors hiçbir hata yakalamamalı (beklenen ya da beklenmeyen).
    assert not _ui_log_records(caplog)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_data(page: str, caplog: LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="parapusula.ui")
    app = _run(_services(with_demo=False), page)
    _assert_clean(app)
    assert not _ui_log_records(caplog)


def test_welcome_screen_loads_demo() -> None:
    services = _services(with_demo=False)
    app = _run(services)
    assert "nereye gidiyor" in app.title[0].value
    app.button(key="welcome_demo").click().run()
    # Demo yüklendikten sonra servisler sıfırlanır; depo artık dolu olmalı.
    assert services.repo.get_data().transactions
    _assert_clean(app)


def test_add_transaction_form() -> None:
    services = _services(with_demo=True)
    before = len(services.repo.get_data().transactions)
    app = _run(services, "ui/pages/islemler.py")
    app.text_input[0].input("125,50")
    app.button[0].click().run()
    _assert_clean(app)
    assert len(services.repo.get_data().transactions) == before + 1


def test_invalid_amount_shows_turkish_error(caplog: LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="parapusula.ui")
    services = _services(with_demo=True)
    app = _run(services, "ui/pages/islemler.py")
    app.text_input[0].input("abc")
    app.button[0].click().run()
    assert not app.exception
    assert any("geçerli bir tutar" in e.value or "Tutar" in e.value for e in app.error), [
        e.value for e in app.error
    ]
    # Yakalanan hata günlüğe de yazılır (duman testlerinin dayandığı davranış).
    assert _ui_log_records(caplog)
