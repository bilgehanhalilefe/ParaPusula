"""Bilgisayarda çalışan sunucuya telefondan bağlanma.

Telefonun uygulamayı kurabilmesi ve bildirim alabilmesi için adresin ``https``
olması gerekir. Cloudflare'in ücretsiz tünel programı (cloudflared) bilgisayardaki
sunucuya geçici bir https adresi verir. Program yoksa aynı kablosuz ağdaki
telefonlar düz ``http`` adresiyle bağlanabilir; o zaman bildirim ve internetsiz
kullanım çalışmaz.
"""

import os
import re
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import segno
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

_TUNNEL_ADDRESS = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
_TUNNEL_READY = "Registered tunnel connection"
_TUNNEL_WAIT_SECONDS = 40
_READY_WAIT_SECONDS = 15
_SETTLE_SECONDS = 3
WINGET_COMMAND = [
    "winget",
    "install",
    "--id",
    "Cloudflare.cloudflared",
    "-e",
    "--accept-source-agreements",
    "--accept-package-agreements",
]

_PAGE = """<!doctype html>
<html lang="tr">
<meta charset="utf-8">
<title>ParaPusula: telefondan aç</title>
<link rel="icon" href="/img/icon-32.png">
<link rel="stylesheet" href="/css/connect.css">
<main>
  <img class="logo" src="/img/logo.svg" alt="ParaPusula" width="217" height="32">
  <h1>Telefonunun kamerasını karekoda tut</h1>
  <img class="qr" src="/baglan.svg" alt="Adresi açan karekod" width="320" height="320">
  <p class="address">{address}</p>
  <p>{note}</p>
  <p><a href="/">Bu bilgisayarda aç</a></p>
</main>
</html>"""

_TUNNEL_NOTE = (
    "Sayfa açılmazsa yarım dakika bekleyip karekodu yeniden okut. "
    "Bu adres yalnızca siyah pencere açıkken çalışır ve her açılışta değişir. "
    "Kalıcı adres için docs/yayinlama.md dosyasındaki adımları izle."
)
_LAN_NOTE = (
    "Telefon bu bilgisayarla aynı kablosuz ağda olmalı. Bu bağlantıda bildirim ve "
    "internetsiz kullanım çalışmaz; ikisi için telefon.bat sorduğunda tüneli kur."
)


def find_cloudflared() -> str | None:
    """Tünel programının yerini bulur."""
    found = shutil.which("cloudflared")
    if found:
        return found
    folders = [
        Path(os.environ.get(name, "")) / "cloudflared"
        for name in ("ProgramFiles(x86)", "ProgramFiles")
        if os.environ.get(name)
    ]
    if os.environ.get("LOCALAPPDATA"):
        folders.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links")
    return next(
        (str(path) for folder in folders if (path := folder / "cloudflared.exe").exists()), None
    )


def lan_address(port: int) -> str:
    """Bilgisayarın yerel ağdaki adresi."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # Paket gönderilmez; yalnızca çıkış kartı öğrenilir.
            host = probe.getsockname()[0]
        except OSError:
            host = "127.0.0.1"
    return f"http://{host}:{port}"


def free_port(host: str, wanted: int = 8000) -> int:
    """İstenen kapı doluysa sonraki boş kapıyı verir."""
    for port in range(wanted, wanted + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((host, port))
            except OSError:
                continue
            return port
    raise SystemExit("Boş bir bağlantı kapısı bulunamadı. Açık programları kapatıp yeniden dene.")


class Tunnel:
    """Çalışan cloudflared süreci.

    Args:
        program: cloudflared'in yeri.
        port: Yerel sunucunun kapısı.
    """

    def __init__(self, program: str, port: int) -> None:
        self._process = subprocess.Popen(
            [program, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.address = ""
        self._is_ready = False
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        assert self._process.stderr is not None
        # Program çalıştıkça yazar; okunmazsa boru dolar ve tünel durur.
        for line in self._process.stderr:
            match = _TUNNEL_ADDRESS.search(line)
            if match and not self.address:
                self.address = match.group(0)
            if _TUNNEL_READY in line:
                self._is_ready = True

    def _wait_for(self, condition: Callable[[], bool], seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while not condition() and self._process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.2)
        return condition()

    def wait(self) -> str:
        """Adres çalışır hâle gelene kadar bekler; adres verilmezse boş metin döner.

        Adres, bağlantı kurulmadan birkaç saniye önce yazılır. O sırada açılmaya
        çalışılırsa telefon "sunucu bulunamadı" der ve bunu bir süre unutmaz.
        """
        if not self._wait_for(lambda: bool(self.address), _TUNNEL_WAIT_SECONDS):
            return ""
        if self._wait_for(lambda: self._is_ready, _READY_WAIT_SECONDS):
            time.sleep(_SETTLE_SECONDS)
        return self.address

    def close(self) -> None:
        """Tüneli kapatır."""
        self._process.terminate()


def add_connect_page(app: FastAPI, address: str) -> None:
    """Bilgisayarın tarayıcısında açılan karekod sayfasını ekler."""
    note = _TUNNEL_NOTE if address.startswith("https") else _LAN_NOTE
    code = segno.make(address, error="m").svg_inline(
        scale=8, border=2, dark="#17203a", light="#fff"
    )

    router = APIRouter()

    def from_this_computer(request: Request) -> bool:
        return request.headers.get("host", "").split(":")[0] in {"localhost", "127.0.0.1"}

    @router.get("/baglan")
    def page(request: Request) -> Response:
        if not from_this_computer(request):
            return JSONResponse({"error": "Aranan sayfa bulunamadı."}, status_code=404)
        return HTMLResponse(_PAGE.format(address=address, note=note))

    @router.get("/baglan.svg")
    def image(request: Request) -> Response:
        if not from_this_computer(request):
            return JSONResponse({"error": "Aranan sayfa bulunamadı."}, status_code=404)
        svg = code.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
        return Response(svg, media_type="image/svg+xml")

    # Arayüz dosyaları "/" altındaki her adresi karşılar; bu iki adres onlardan önce gelmeli.
    app.router.routes[0:0] = router.routes
