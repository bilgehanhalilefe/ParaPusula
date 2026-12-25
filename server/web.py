"""Güvenlik başlıkları, istek denetimi ve telefon arayüzünün dosyaları."""

import gzip
from collections.abc import Awaitable, Callable
from functools import lru_cache
from pathlib import Path

from fastapi import Request, Response
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from server.settings import MAX_BODY_BYTES

# Sayfa yalnızca kendi sunucusundan dosya yükler ve yalnızca ona bağlanır.
# "wasm-unsafe-eval" telefondaki yazı tanıma motorunun (WebAssembly) çalışması içindir.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'none'",
        "script-src 'self' 'wasm-unsafe-eval'",
        "style-src 'self'",
        "img-src 'self' blob: data:",
        "font-src 'self'",
        "connect-src 'self'",
        "worker-src 'self'",
        "manifest-src 'self'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=(), payment=()",
}

# Bu başlığı yalnızca uygulamanın kendisi gönderir. Başka bir site, oturumu açık
# birinin adına istek yaptırmaya çalışırsa tarayıcı bu başlığa izin vermez.
APP_HEADER = "x-parapusula"
_CHANGING = {"POST", "PUT", "DELETE", "PATCH"}

_COMPRESSED = {".js", ".mjs", ".css", ".html", ".svg", ".json", ".webmanifest", ".wasm", ".txt"}
_LONG_LIVED = ("fonts/", "models/", "vendor/")


async def guard_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Her isteğe uygulanan denetimler ve yanıtlara eklenen başlıklar."""
    is_api = request.url.path.startswith("/api/")
    if is_api and request.method in _CHANGING:
        if request.headers.get(APP_HEADER) != "1":
            return JSONResponse({"error": "İstek uygulamadan gelmiyor."}, status_code=403)
        # Uzunluğu bildirilmeyen (parçalı) gövde sınırı aşabileceği için kabul edilmez.
        length = request.headers.get("content-length", "0")
        is_chunked = "transfer-encoding" in request.headers
        if is_chunked or not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return JSONResponse({"error": "Dosya çok büyük (en fazla 4 MB)."}, status_code=413)
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if is_api:
        response.headers["Cache-Control"] = "no-store"
    return response


@lru_cache(maxsize=128)
def _compressed(path: str, _modified: float) -> bytes:
    return gzip.compress(Path(path).read_bytes(), compresslevel=6)


class AppFiles(StaticFiles):
    """Telefon arayüzünü bilgisayardan sunar (internette bunu barındırma hizmeti yapar).

    Metin ve WebAssembly dosyaları sıkıştırılır; yazı tanıma motoru böylece
    15 MB yerine yaklaşık 4 MB iner.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Dosyayı uygun önbellek başlığıyla ve gerekirse sıkıştırarak verir."""
        response = await super().get_response(path, scope)
        if response.status_code != 200:
            return response
        clean = path.replace("\\", "/")
        is_long_lived = clean.startswith(_LONG_LIVED)
        cache = "public, max-age=31536000, immutable" if is_long_lived else "no-cache"
        response.headers["Cache-Control"] = cache
        full_path, stat = self.lookup_path(path)
        accepts = dict(scope["headers"]).get(b"accept-encoding", b"")
        if stat is None or Path(full_path).suffix not in _COMPRESSED or b"gzip" not in accepts:
            return response
        headers = {
            name: value
            for name, value in response.headers.items()
            if name not in {"content-length", "accept-ranges"}
        }
        headers.update({"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
        return Response(_compressed(str(full_path), stat.st_mtime), headers=headers)
