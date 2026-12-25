"""Sunucunun giriş noktası: ``uvicorn server.main:app``."""

import logging
import mimetypes
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException

from parapusula.exceptions import NotFoundError, ParaPusulaError, StorageError
from parapusula.utils import clock
from server.accounts import Accounts
from server.context import Services
from server.database import open_database
from server.errors import AuthError, ConflictError, SetupError, TooManyAttemptsError
from server.jobs import DailyLoop
from server.push import PushService
from server.routes import router
from server.settings import PUBLIC_DIR, Settings, load_settings
from server.web import AppFiles, guard_requests

logger = logging.getLogger(__name__)

# Windows'ta bu uzantıların türü kayıt defterinden okunur ve yanlış olabilir.
for suffix, media_type in {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".webmanifest": "application/manifest+json",
    ".onnx": "application/octet-stream",
    ".woff2": "font/woff2",
}.items():
    mimetypes.add_type(media_type, suffix)

_STATUS: tuple[tuple[type[ParaPusulaError], int], ...] = (
    (AuthError, 401),
    (NotFoundError, 404),
    (ConflictError, 409),
    (TooManyAttemptsError, 429),
    (SetupError, 503),
    (StorageError, 500),
    (ParaPusulaError, 400),
)


class _Connector:
    """Veritabanına ilk istekte bağlanır; uygulama böylece hızlı açılır."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._services: Services | None = None
        self._lock = threading.Lock()

    def __call__(self) -> Services | None:
        if self._services is None and self._settings.database_url:
            with self._lock:
                if self._services is None:
                    engine = open_database(self._settings.database_url)
                    self._services = Services(
                        settings=self._settings,
                        accounts=Accounts(engine),
                        push=PushService(engine),
                        engine=engine,
                    )
        return self._services


def _handle_known(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ParaPusulaError)
    status = next(code for kind, code in _STATUS if isinstance(exc, kind))
    if status == 500:
        logger.error("Veri hatası: %s", exc)
    return JSONResponse({"error": exc.user_message}, status_code=status)


def _handle_invalid(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = sorted({str(error["loc"][-1]) for error in exc.errors()})
    logger.info("Geçersiz istek: %s", fields)
    message = "Girilen bilgi eksik ya da hatalı."
    return JSONResponse({"error": message, "fields": fields}, status_code=422)


def _handle_missing(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    message = "Aranan sayfa bulunamadı." if exc.status_code == 404 else "İstek yapılamadı."
    return JSONResponse({"error": message}, status_code=exc.status_code)


def _handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
    logger.error("Beklenmeyen hata", exc_info=exc)
    return JSONResponse(
        {"error": "Sunucuda beklenmeyen bir hata oldu. Birazdan tekrar dene."}, status_code=500
    )


def create_app(settings: Settings | None = None, *, daily_loop: bool | None = None) -> FastAPI:
    """Uygulamayı kurar.

    Args:
        settings: Verilmezse ortam değişkenlerinden okunur.
        daily_loop: Günlük denetim arka planda çalışsın mı. Varsayılan olarak
            yalnızca bilgisayarda çalışır; internette zamanlayıcı çağırır.
    """
    settings = settings or load_settings()
    clock.use_turkey_time()
    connect = _Connector(settings)
    with_loop = not settings.is_hosted if daily_loop is None else daily_loop

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        services = connect() if with_loop else None
        loop = DailyLoop(services) if services else None
        if loop:
            loop.start()
        yield
        if loop:
            loop.stop()

    app = FastAPI(
        title="ParaPusula", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.state.settings = settings
    app.state.connect = connect
    app.middleware("http")(guard_requests)
    app.add_exception_handler(ParaPusulaError, _handle_known)
    app.add_exception_handler(RequestValidationError, _handle_invalid)
    app.add_exception_handler(HTTPException, _handle_missing)
    app.add_exception_handler(Exception, _handle_unexpected)
    app.include_router(router)

    @app.get("/api/health")
    def health() -> dict[str, bool]:
        """Sunucu ayakta mı, veritabanı bağlı mı."""
        return {"ok": True, "database": connect() is not None}

    if settings.is_hosted:

        @app.get("/")
        def index() -> RedirectResponse:
            """Barındırma hizmeti ana sayfayı kendisi vermezse yedek yol.

            ``public/`` internette sunucunun içinde değildir, ayrı sunulur; bu yüzden
            dosya buradan okunmaz, adresine yönlendirilir.
            """
            return RedirectResponse("/index.html")

    else:
        app.mount("/", AppFiles(directory=PUBLIC_DIR, html=True, check_dir=False))
    return app


app = create_app()
