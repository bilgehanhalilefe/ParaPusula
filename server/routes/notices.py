"""Bildirimler: liste, tercihler, cihaz kaydı ve günlük denetim."""

import hmac
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import select, update

from parapusula.exceptions import ValidationError
from parapusula.services.notices import Notice, NoticeKind
from parapusula.validation import new_id
from server.context import ServicesDep, UserDep, origin_of
from server.database import notices, utc_now
from server.errors import AuthError
from server.jobs import is_time_to_notify, run_daily_check
from server.push import has_valid_keys, is_known_carrier
from server.schemas import DeviceBody, DeviceRemoval, KindsBody

router = APIRouter()
LIST_LIMIT = 60


@router.get("/notices")
def get_notices(user: UserDep, services: ServicesDep) -> dict[str, Any]:
    """Son bildirimler, yeniden eskiye."""
    query = (
        select(notices)
        .where(notices.c.user_id == user.id)
        .order_by(notices.c.id.desc())
        .limit(LIST_LIMIT)
    )
    with services.engine.connect() as connection:
        rows = connection.execute(query).all()
    return {
        "items": [
            {
                "id": row.id,
                "kind": row.kind,
                "title": row.title,
                "body": row.body,
                "target": row.target,
                "created_at": f"{row.created_at.isoformat(timespec='seconds')}Z",
                "is_read": row.read_at is not None,
            }
            for row in rows
        ]
    }


@router.post("/notices/read")
def mark_read(user: UserDep, services: ServicesDep) -> dict[str, bool]:
    """Bütün bildirimleri okundu sayar."""
    with services.engine.begin() as connection:
        connection.execute(
            update(notices)
            .where(notices.c.user_id == user.id, notices.c.read_at.is_(None))
            .values(read_at=utc_now())
        )
    return {"ok": True}


@router.put("/notices/kinds")
def set_kinds(body: KindsBody, user: UserDep, services: ServicesDep) -> dict[str, Any]:
    """Hangi bildirimlerin geleceğini kaydeder."""
    services.accounts.set_kinds(user, body.kinds)
    return {"kinds": sorted(set(body.kinds))}


@router.post("/devices", status_code=201)
def add_device(
    body: DeviceBody, request: Request, user: UserDep, services: ServicesDep
) -> dict[str, bool]:
    """Telefonu bildirim alacak cihaz olarak kaydeder."""
    if not is_known_carrier(body.endpoint):
        raise ValidationError("Bu tarayıcının bildirim hizmeti desteklenmiyor.")
    if not has_valid_keys(body.keys.p256dh, body.keys.auth):
        raise ValidationError("Bildirim kaydı geçersiz. Bildirimleri kapatıp yeniden aç.")
    services.push.add_device(user, body, origin_of(request))
    return {"ok": True}


@router.post("/devices/remove")
def remove_device(body: DeviceRemoval, user: UserDep, services: ServicesDep) -> dict[str, bool]:
    """Telefonun kaydını siler."""
    services.push.remove_device(user.id, body.endpoint)
    return {"ok": True}


@router.post("/devices/test")
def send_test(user: UserDep, services: ServicesDep) -> dict[str, int]:
    """Bildirimin gerçekten ulaştığını görmek için deneme bildirimi yollar."""
    services.accounts.guard(f"deneme:{user.id}", 10, 10)
    notice = Notice(
        key=f"test:{new_id()}",
        kind=NoticeKind.BUDGET,
        title="Bildirimler çalışıyor",
        body="Limit uyarıları ve yaklaşan ödemeler buraya gelecek.",
        target="bildirimler",
    )
    return {"sent": services.push.send(user.id, [notice])}


@router.get("/cron")
def daily_check(request: Request, services: ServicesDep) -> dict[str, int]:
    """Günlük denetim. Barındırma hizmeti her sabah çağırır.

    Dışarıdan çağrılsa da zararı yoktur: her hesap günde bir kez denetlenir, sabah
    9'dan önce bildirim gönderilmez ve yanıt kişisel bilgi içermez. ``CRON_SECRET``
    tanımlıysa yine de istenir.
    """
    secret = services.settings.cron_secret
    given = request.headers.get("authorization", "")
    if secret and not hmac.compare_digest(given, f"Bearer {secret}"):
        raise AuthError("Bu adres yalnızca zamanlayıcı içindir.")
    return {"checked": run_daily_check(services) if is_time_to_notify() else 0}
