"""Telefon sürümünü bu bilgisayarda çalıştırır: ``python -m server``.

``telefon.bat`` dosyasına çift tıklamak bunu çalıştırır.
"""

import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser

import uvicorn

from scripts.precache import write_precache
from server.connect import (
    WINGET_COMMAND,
    Tunnel,
    add_connect_page,
    find_cloudflared,
    free_port,
    lan_address,
)

_LINE = "-" * 62


def _offer_tunnel() -> str | None:
    """Tünel programı yoksa kurulmasını kullanıcıya sorar."""
    if sys.platform != "win32" or not sys.stdin.isatty():
        return None
    print(_LINE)
    print("Uygulamayı iPhone'a kurmak ve bildirim almak için https adresi gerekir.")
    print("Cloudflare'in ücretsiz programı (cloudflared) bu adresi verir.")
    print("Windows'un kendi paket yöneticisiyle, Cloudflare'in sayfasından iner.")
    answer = input("Şimdi kurulsun mu? (E: evet, H: hayır) ").strip().lower()
    if answer not in {"e", "evet"}:
        return None
    try:
        subprocess.run(WINGET_COMMAND, check=False)
    except FileNotFoundError:
        print("Bu bilgisayarda winget yok. Aynı kablosuz ağdan bağlanabilirsin.")
        return None
    return find_cloudflared()


def main() -> None:
    """Sunucuyu, varsa tüneli başlatır ve karekod sayfasını açar."""
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    os.environ.pop("VERCEL", None)
    write_precache()

    program = find_cloudflared() or _offer_tunnel()
    # Tünel varsa sunucu yalnızca bu bilgisayara açıktır; güvenlik duvarı izni de gerekmez.
    host = "127.0.0.1" if program else "0.0.0.0"
    port = free_port(host)

    from server.main import create_app

    app = create_app()
    tunnel = Tunnel(program, port) if program else None
    if tunnel:
        print("https adresi alınıyor, yarım dakika sürebilir...")
    address = (tunnel.wait() if tunnel else "") or lan_address(port)
    if tunnel and not address.startswith("https"):
        print("https adresi alınamadı. İnternetini kontrol edip yeniden başlat.")
        address = f"http://localhost:{port}"
    add_connect_page(app, address)

    local = f"http://localhost:{port}/baglan"
    print(_LINE)
    print("ParaPusula telefon sürümü çalışıyor.")
    print(f"Telefon için adres : {address}")
    print(f"Karekod sayfası    : {local}")
    print("Bu pencereyi kapatınca uygulama da kapanır.")
    print(_LINE)

    def open_page() -> None:
        time.sleep(1.5)
        webbrowser.open(local)

    if "--sessiz" not in sys.argv:
        threading.Thread(target=open_page, daemon=True).start()
    try:
        uvicorn.run(app, host=host, port=port, log_level="warning", proxy_headers=False)
    finally:
        if tunnel:
            tunnel.close()


if __name__ == "__main__":
    main()
