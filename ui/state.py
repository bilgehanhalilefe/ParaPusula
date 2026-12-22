"""Oturum durumu: servislerin kurulması, bildirim mesajları ve hata yakalama.

Repository ve servisler her tarayıcı oturumu için bir kez kurulur ve
``st.session_state`` içinde tutulur. Streamlit her etkileşimde sayfa betiğini
baştan çalıştırır; servisleri her seferinde yeniden kurmak hem yavaş olur hem
de dosyayı gereksiz yere tekrar okur.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

import streamlit as st

from parapusula.config import DATA_FILE, is_public_demo
from parapusula.demo import generate_demo_data
from parapusula.demo.sample_cpi import build_sample_cpi
from parapusula.exceptions import ParaPusulaError
from parapusula.services.container import ServiceContainer, build_services
from parapusula.storage.base import Repository
from parapusula.storage.json_repository import JsonRepository
from parapusula.storage.memory_repository import MemoryRepository
from ui.components import note

logger = logging.getLogger("parapusula.ui")

_SERVICES_KEY = "services"
_GENERATED_KEY = "recurring_generated_on"
_FLASH_KEY = "flash_messages"
_FLASH_KINDS = ("success", "info", "warning", "error")
# Bildirim türü → (not kartı tonu, etiket). Hatalar st.error ile gösterilir.
_FLASH_TONES = {
    "success": ("positive", "Kaydedildi"),
    "info": ("info", "Bilgi"),
    "warning": ("warning", "Uyarı"),
}


def build_repository() -> Repository:
    """Oturumun repository'si: yerelde JSON dosyası, herkese açık denemede bellek.

    Herkese açık deneme modunda bütün ziyaretçiler tek bir dosyayı paylaşsaydı
    biri "Tüm veriyi sıfırla"ya bastığında herkesin verisi giderdi. Bu yüzden
    her oturum, Ayşe'nin demo verisiyle dolu ayrı bir bellek içi kopya alır.
    """
    if is_public_demo():
        return MemoryRepository(generate_demo_data(), build_sample_cpi())
    return JsonRepository(data_file=DATA_FILE)


def services_ready() -> bool:
    """Servisler kurulabildi mi (veri dosyası açılamadıysa ``False``)."""
    return _SERVICES_KEY in st.session_state


def get_services() -> ServiceContainer:
    """Oturumun servislerini verir; ilk çağrıda kurar.

    Her çağrıda başka sekmede yapılmış değişiklikler yüklenir ve gün değiştiyse
    vadesi gelen düzenli işlemler üretilir (uygulama gece açık kalmış olabilir).
    """
    if _SERVICES_KEY not in st.session_state:
        repo = build_repository()
        repo.get_data()
        st.session_state[_SERVICES_KEY] = build_services(repo)
    elif st.session_state[_SERVICES_KEY].repo.refresh():
        # Başka bir sekmede kayıt yapılmış: servis önbellekleri de yenilensin.
        reset_services()
    services: ServiceContainer = st.session_state[_SERVICES_KEY]
    if st.session_state.get(_GENERATED_KEY) != services.today():
        st.session_state[_GENERATED_KEY] = services.today()
        _generate_due(services)
    return services


def _generate_due(services: ServiceContainer) -> None:
    """Vadesi gelen düzenli işlemleri üretir; hata uygulamanın açılmasını engellemez."""
    try:
        created = services.recurring.generate_due()
    except ParaPusulaError as exc:
        services.repo.warnings.append(f"Düzenli işlemler oluşturulamadı: {exc.user_message}")
        return
    if created:
        flash(f"Vadesi gelen {len(created)} düzenli işlem otomatik oluşturuldu.", "info")


def reset_services() -> None:
    """Veri toptan değiştiğinde (demo, geri yükleme, sıfırlama) servisleri yeniden kurar.

    Aynı repository korunur; yalnızca servislerin önbellekleri (ör. TÜFE)
    temizlenir ve geri yüklenen eski verideki vadesi gelmiş ödemeler üretilir.
    """
    current: ServiceContainer | None = st.session_state.get(_SERVICES_KEY)
    if current is None:
        return
    st.session_state[_SERVICES_KEY] = build_services(current.repo, current.clock)
    st.session_state.pop(_GENERATED_KEY, None)


def flash(message: str, kind: str = "success") -> None:
    """Sayfa yeniden çizildikten sonra gösterilecek bir mesaj ekler."""
    if kind not in _FLASH_KINDS:
        kind = "info"
    st.session_state.setdefault(_FLASH_KEY, []).append((kind, message))


def show_flash() -> None:
    """Bekleyen mesajları not kartı olarak gösterir ve listeyi temizler."""
    for kind, message in st.session_state.pop(_FLASH_KEY, []):
        if kind == "error":
            st.error(message)
        else:
            tone, tag = _FLASH_TONES[kind]
            note(message, tone=tone, tag=tag)


@contextmanager
def ui_errors() -> Iterator[None]:
    """Hataları yakalayıp kullanıcıya Türkçe ve anlaşılır biçimde gösterir.

    Beklenen hatalar (``ParaPusulaError``) mesajlarıyla gösterilir. Beklenmeyen
    hatalar günlüğe tam ayrıntısıyla yazılır; kullanıcıya asla ham traceback
    gösterilmez. ``st.rerun`` ve ``st.stop`` ``BaseException`` türündedir ve
    burada yakalanmaz.
    """
    try:
        yield
    except ParaPusulaError as exc:
        logger.warning("Kullanıcıya gösterilen hata: %s", exc.user_message)
        st.error(exc.user_message)
    except Exception:
        logger.exception("Arayüzde beklenmeyen hata")
        st.error(
            "Beklenmeyen bir hata oluştu. Verilerin güvende; ayrıntılar logs/app.log "
            "dosyasına yazıldı. Sayfayı yenileyip tekrar deneyebilirsin."
        )
