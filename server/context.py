"""İsteklerin ortak parçaları: oturum sahibi, defteri ve istek yapan adres."""

import ipaddress
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine

from server.accounts import Accounts, User
from server.errors import SetupError
from server.ledger import Ledger
from server.push import PushService
from server.settings import Settings

SESSION_COOKIE = "pp_oturum"


@dataclass(frozen=True)
class Services:
    """Uygulama açılırken bir kez kurulan sunucu servisleri."""

    settings: Settings
    accounts: Accounts
    push: PushService
    engine: Engine


def get_services(request: Request) -> Services:
    """Sunucu servislerini verir; veritabanı yoksa açık bir hata üretir."""
    services = request.app.state.connect()
    if services is None:
        raise SetupError(
            "Sunucuya henüz veritabanı bağlanmamış. Kurulum adımlarındaki veritabanı "
            "bölümünü tamamlayıp uygulamayı yeniden yayınla."
        )
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def get_user(request: Request, services: ServicesDep) -> User:
    """Oturumun sahibini verir."""
    return services.accounts.user_for(request.cookies.get(SESSION_COOKIE))


UserDep = Annotated[User, Depends(get_user)]


def get_ledger(user: UserDep, services: ServicesDep) -> Ledger:
    """Oturum sahibinin defterini verir."""
    return Ledger(services.engine, user.id)


LedgerDep = Annotated[Ledger, Depends(get_ledger)]


def client_address(request: Request) -> str:
    """İsteği yapanın adresi; yalnızca deneme sınırı için kullanılır.

    Araya giren sunucunun yazdığı başlığa ancak istek gerçekten oradan geldiyse
    (barındırma hizmeti ya da bu bilgisayardaki tünel) güvenilir.
    """
    peer = request.client.host if request.client else ""
    try:
        is_local = ipaddress.ip_address(peer).is_loopback
    except ValueError:
        is_local = False
    if request.app.state.settings.is_hosted or is_local:
        forwarded = request.headers.get("cf-connecting-ip") or request.headers.get(
            "x-forwarded-for", ""
        )
        first = forwarded.split(",")[0].strip()
        if first:
            return first[:60]
    return peer or "bilinmiyor"


AddressDep = Annotated[str, Depends(client_address)]


def is_https(request: Request) -> bool:
    """İstek telefona https ile mi ulaştı (tünel ve barındırma arkasında da)."""
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
    return (forwarded or request.url.scheme) == "https"


def origin_of(request: Request) -> str:
    """Uygulamanın telefondaki adresi: "https://parapusula.vercel.app"."""
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "localhost")
    return f"{'https' if is_https(request) else 'http'}://{host}"
