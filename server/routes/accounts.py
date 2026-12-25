"""Hesap açma, giriş ve çıkış."""

from typing import Any

from fastapi import APIRouter, Request, Response

from parapusula.app_data import AppData
from parapusula.defaults import default_app_data, suggested_categorization_rules
from parapusula.demo.generator import generate_demo_data
from parapusula.services.notices import NoticeKind
from server.accounts import SESSION_DAYS, User
from server.context import (
    SESSION_COOKIE,
    AddressDep,
    Services,
    ServicesDep,
    UserDep,
    is_https,
)
from server.schemas import Credentials, NewAccount, PasswordChange, PasswordOnly, Recovery

router = APIRouter()


def _new_ledger() -> AppData:
    """Yeni hesabın defteri: varsayılan kategoriler ve yaygın mağazaların kuralları."""
    data = default_app_data()
    data.categorization_rules = suggested_categorization_rules()
    return data


def _profile(user: User, services: Services) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "is_demo": user.is_demo,
        "push_key": services.push.public_key,
        "unread": services.push.unread_count(user.id),
        "kinds": [
            {
                "id": kind.value,
                "label": kind.label,
                "explanation": kind.explanation,
                "enabled": kind in user.kinds,
            }
            for kind in NoticeKind
        ],
    }


def _sign_in(request: Request, response: Response, services: Services, user: User) -> str:
    token = services.accounts.open_session(user)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=is_https(request),
        samesite="lax",
        path="/",
    )
    return token


@router.get("/session")
def current_session(user: UserDep, services: ServicesDep) -> dict[str, Any]:
    """Oturum açık mı, kim açık."""
    return _profile(user, services)


@router.post("/session")
def login(
    body: Credentials,
    request: Request,
    response: Response,
    services: ServicesDep,
    address: AddressDep,
) -> dict[str, Any]:
    """Giriş yapar."""
    user = services.accounts.login(body.username, body.password, address)
    _sign_in(request, response, services, user)
    return _profile(user, services)


@router.delete("/session")
def logout(request: Request, response: Response, services: ServicesDep) -> dict[str, bool]:
    """Bu cihazdaki oturumu kapatır."""
    services.accounts.close_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.post("/accounts", status_code=201)
def create_account(
    body: NewAccount,
    request: Request,
    response: Response,
    services: ServicesDep,
    address: AddressDep,
) -> dict[str, Any]:
    """Hesap açar ve giriş yapar. Kurtarma kodu yalnızca bu yanıtta görünür."""
    services.accounts.guard(f"kayit:{address}", 60, 60)
    data = generate_demo_data() if body.with_sample else _new_ledger()
    user, code = services.accounts.create(body.username, body.password, data)
    _sign_in(request, response, services, user)
    return {**_profile(user, services), "recovery_code": code}


@router.post("/accounts/demo", status_code=201)
def create_demo(
    request: Request, response: Response, services: ServicesDep, address: AddressDep
) -> dict[str, Any]:
    """Örnek verili, bir gün sonra silinen hesap açar."""
    services.accounts.guard(f"ornek:{address}", 60, 60)
    user = services.accounts.create_demo(generate_demo_data())
    _sign_in(request, response, services, user)
    return _profile(user, services)


@router.post("/accounts/recovery")
def recover(
    body: Recovery,
    request: Request,
    response: Response,
    services: ServicesDep,
    address: AddressDep,
) -> dict[str, Any]:
    """Parolasını unutanın kurtarma koduyla yeni parola belirlemesi."""
    services.accounts.guard(f"kurtarma-adres:{address}", 30, 60)
    user, code = services.accounts.recover(body.username, body.code, body.password)
    _sign_in(request, response, services, user)
    return {**_profile(user, services), "recovery_code": code}


@router.put("/account/password")
def change_password(
    body: PasswordChange, request: Request, user: UserDep, services: ServicesDep
) -> dict[str, bool]:
    """Parolayı değiştirir."""
    token = request.cookies.get(SESSION_COOKIE, "")
    services.accounts.change_password(user, body.current, body.password, token)
    return {"ok": True}


@router.post("/account/recovery-code")
def renew_code(body: PasswordOnly, user: UserDep, services: ServicesDep) -> dict[str, str]:
    """Yeni kurtarma kodu verir."""
    return {"recovery_code": services.accounts.renew_recovery_code(user, body.password)}


@router.post("/account/delete")
def delete_account(
    body: PasswordOnly, response: Response, user: UserDep, services: ServicesDep
) -> dict[str, bool]:
    """Hesabı bütün verisiyle siler."""
    services.accounts.delete(user, body.password)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}
