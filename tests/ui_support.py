"""Arayüz testleri için ortak yardımcılar (AppTest kurulumu ve temizlik kontrolleri)."""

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
    "ui/pages/kisma_plani.py",
    "ui/pages/ayarlar.py",
]


def make_services(with_demo: bool) -> ServiceContainer:
    data = generate_demo_data(TODAY) if with_demo else None
    repo = MemoryRepository(data, build_sample_cpi())
    return build_services(repo, clock=lambda: TODAY)


def run_app(services: ServiceContainer, page: str | None = None) -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["services"] = services
    app.run()
    if page:
        app.switch_page(page)
        app.run()
    return app


UNEXPECTED = "Beklenmeyen bir hata"


def assert_clean(app: AppTest) -> None:
    """Ham hata da, ``ui_errors`` tarafından yakalanan beklenmeyen hata da olmamalı.

    ``st.error`` uygulamada kritik uyarılar için de kullanıldığından yalnızca
    genel hata mesajı aranır.
    """
    assert not app.exception, [e.message for e in app.exception]
    unexpected = [e.value for e in app.error if UNEXPECTED in e.value]
    assert not unexpected, unexpected


def ui_log_records(caplog: LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name.startswith("parapusula.ui")]


def redirect_file_logging(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Testler projenin logs/ klasörüne yazmasın; günlük geçici klasöre gider."""
    import parapusula.logging_setup as logging_setup

    original = logging_setup.setup_logging
    monkeypatch.setattr(logging_setup, "setup_logging", lambda: original(tmp_path))
