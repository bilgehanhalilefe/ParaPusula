"""Telefon arayüzünün dosyaları ve yayın ayarları birbiriyle tutarlı mı."""

import json
import re
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.precache import build_precache, write_precache
from server import connect
from server.connect import Tunnel, add_connect_page, free_port, lan_address
from server.settings import PUBLIC_DIR
from server.web import SECURITY_HEADERS
from tests.server_support import make_app

ROOT = Path(__file__).resolve().parent.parent
OWN_FILES = [
    path
    for path in PUBLIC_DIR.rglob("*")
    if path.suffix in {".js", ".css", ".html", ".webmanifest"} and "vendor" not in path.parts
]


def read(path):
    return path.read_text(encoding="utf-8")


def test_precache_list_is_current():
    write_precache()
    listing = read(PUBLIC_DIR / "precache.js")
    assert listing == build_precache()
    files = json.loads(listing[listing.index("{") : listing.rindex("}") + 1])["files"]
    assert "/" in files
    assert "/js/main.js" in files
    assert "/js/ocr/worker.js" in files
    assert not any(name.startswith("/models/") or name.endswith(".wasm") for name in files)
    for name in files:
        assert (PUBLIC_DIR / (name.lstrip("/") or "index.html")).is_file(), name


def test_app_never_talks_to_another_site():
    """Fotoğrafın ve kayıtların başka bir yere gitmediğinin güvencesi."""
    for path in OWN_FILES:
        addresses = re.findall(r"https?://[^\s\"'`)<]+", read(path))
        assert addresses == [], path.name


def test_every_icon_used_exists():
    symbols = set(re.findall(r'<symbol id="([^"]+)"', read(PUBLIC_DIR / "img" / "icons.svg")))
    used = set()
    for path in OWN_FILES:
        text = read(path)
        used |= set(re.findall(r"icon\('([a-z-]+)'", text))
        used |= set(re.findall(r"icon: '([a-z-]+)'", text))
        used |= {f"{name}-on" for name in re.findall(r"tab\('[a-z]+', '[^']+', '([a-z]+)'", text)}
    assert len(used) > 30
    assert used <= symbols


def test_every_module_import_exists():
    for path in OWN_FILES:
        for target in re.findall(r"from '(\.[^']+)'", read(path)):
            assert (path.parent / target).resolve().is_file(), f"{path.name}: {target}"


def test_every_address_the_app_calls_exists(tmp_path):
    """Arayüzdeki '/api' adresleri ile sunucudaki adresler eşleşmeli."""
    known = [
        re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", path.removeprefix("/api/")) + "$")
        for path in make_app(tmp_path).openapi()["paths"]
    ]
    pattern = re.compile(
        r"""(?:change|request|send)\([^'"`)]*'(?:GET|POST|PUT|DELETE)',\s*['"`]([^'"`]+)"""
        r"""|(?<![.\w])(?:read|get|file)\(\s*['"`]([^'"`]+)"""
    )
    called = set()
    for path in OWN_FILES:
        for first, second in pattern.findall(read(path)):
            called.add(re.sub(r"\$\{[^}]+\}", "x", (first or second).split("?")[0]))
    assert len(called) > 15
    for address in called:
        assert any(item.match(address) for item in known), address


def test_manifest_is_installable():
    manifest = json.loads(read(PUBLIC_DIR / "manifest.webmanifest"))
    assert manifest["display"] == "standalone"
    assert {icon["sizes"] for icon in manifest["icons"]} >= {"192x192", "512x512"}
    assert any(icon["purpose"] == "maskable" for icon in manifest["icons"])
    for item in [*manifest["icons"], *manifest["screenshots"]]:
        assert (PUBLIC_DIR / item["src"].lstrip("/")).is_file(), item["src"]


def test_page_has_what_iphone_needs():
    page = read(PUBLIC_DIR / "index.html")
    assert 'rel="apple-touch-icon"' in page
    assert "viewport-fit=cover" in page
    images = re.findall(r'apple-touch-startup-image" href="([^"]+)"', page)
    assert len(images) >= 10
    for image in images:
        assert (PUBLIC_DIR / image.lstrip("/")).is_file(), image
    # Güvenlik kuralı satır içi koda ve stile izin vermez.
    assert not re.search(r"<script(?![^>]*src=)|<style| style=| on[a-z]+=", page)


def test_model_files_match_the_declared_sizes():
    text = read(PUBLIC_DIR / "js" / "ocr" / "files.js")
    entries = re.findall(r"url: '([^']+)', size: (\d+)", text)
    assert len(entries) == 4
    for url, size in entries:
        path = PUBLIC_DIR / url.lstrip("/")
        if path.suffix != ".txt":  # Metin dosyasının boyu satır sonlarına göre değişebilir.
            assert path.stat().st_size == int(size), url


# ----------------------------------------------------------------------
# Yayın ayarları
# ----------------------------------------------------------------------
def test_hosted_files_get_the_same_security_headers():
    config = json.loads(read(ROOT / "vercel.json"))
    everywhere = next(item for item in config["headers"] if item["source"] == "/(.*)")
    assert {item["key"]: item["value"] for item in everywhere["headers"]} == SECURITY_HEADERS


def test_shared_packages_have_the_same_version_in_both_lists():
    project = tomllib.loads(read(ROOT / "pyproject.toml"))["project"]["dependencies"]

    def versions(lines):
        found = {}
        for line in lines:
            match = re.match(r"([A-Za-z0-9_-]+)(?:\[[a-z]+\])?==([\d.]+)", line.strip())
            if match:
                found.setdefault(match.group(1).lower(), set()).add(match.group(2))
        return found

    hosted = versions(project)
    local = versions(read(ROOT / "requirements.txt").splitlines())
    shared = hosted.keys() & local.keys()
    assert shared >= {"fastapi", "sqlalchemy", "pandas", "numpy", "reportlab"}
    assert {name: hosted[name] for name in shared} == {name: local[name] for name in shared}
    assert hosted.keys() - shared == {"psycopg"}


# ----------------------------------------------------------------------
# Bilgisayardan sunulan dosyalar ve karekod sayfası
# ----------------------------------------------------------------------
@pytest.fixture
def client(tmp_path):
    app = make_app(tmp_path)
    add_connect_page(app, "https://ornek-adres.trycloudflare.com")
    return TestClient(app, base_url="http://localhost")


def test_files_are_served_with_the_right_type_and_cache(client):
    page = client.get("/")
    assert page.headers["cache-control"] == "no-cache"
    assert "default-src 'none'" in page.headers["content-security-policy"]
    engine = client.get("/vendor/ort/ort-wasm-simd-threaded.wasm")
    assert engine.headers["content-type"] == "application/wasm"
    assert "immutable" in engine.headers["cache-control"]
    assert engine.headers["content-encoding"] == "gzip"
    assert len(engine.content) == 14848852
    assert client.get("/js/main.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/yok.js").status_code == 404


def test_connect_page_is_only_for_this_computer(client):
    page = client.get("/baglan")
    assert "ornek-adres.trycloudflare.com" in page.text
    assert client.get("/baglan.svg").text.startswith("<svg xmlns")
    outside = {"Host": "ornek-adres.trycloudflare.com"}
    assert client.get("/baglan", headers=outside).status_code == 404
    assert client.get("/baglan.svg", headers=outside).status_code == 404


def test_local_address_helpers():
    port = free_port("127.0.0.1")
    assert 8000 <= port < 8020
    assert lan_address(port).startswith("http://")


# ----------------------------------------------------------------------
# Tünel
# ----------------------------------------------------------------------
class FakeProgram:
    """cloudflared yerine geçer: verilen satırları yazar."""

    def __init__(self, lines, is_running=True):
        self.stderr = iter(lines)
        self.is_running = is_running

    def poll(self):
        return None if self.is_running else 1


ADDRESS_LINE = "INF |  https://mavi-defter-ornek.trycloudflare.com  |\n"


@pytest.mark.parametrize(
    ("lines", "is_running", "address"),
    [
        (
            [ADDRESS_LINE, "INF Registered tunnel connection connIndex=0\n"],
            True,
            "https://mavi-defter-ornek.trycloudflare.com",
        ),
        ([ADDRESS_LINE], True, "https://mavi-defter-ornek.trycloudflare.com"),
        (["ERR failed to request quick Tunnel\n"], False, ""),
    ],
)
def test_tunnel_gives_the_address_when_it_is_usable(monkeypatch, lines, is_running, address):
    monkeypatch.setattr(connect, "_READY_WAIT_SECONDS", 0.5)
    monkeypatch.setattr(connect, "_SETTLE_SECONDS", 0)
    monkeypatch.setattr(
        connect.subprocess, "Popen", lambda *_args, **_options: FakeProgram(lines, is_running)
    )
    assert Tunnel("cloudflared", 8000).wait() == address
