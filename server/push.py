"""Anlık bildirimler (Web Push).

Akış: Telefon izin verince tarayıcısı bir adres ve şifreleme anahtarı üretir ve
sunucuya kaydettirir. Bildirim gönderilecekken metin o anahtarla şifrelenir ve
adrese yollanır. Apple ya da Google yalnızca taşıyıcıdır; içeriği okuyamaz.

Sunucunun kimliği (VAPID) bir anahtar çiftidir. İlk çalışmada üretilip
veritabanında saklanır; kurulumda elle bir şey girmek gerekmez.
"""

import base64
import json
import logging
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid02
from pywebpush import WebPushException, webpush
from requests import RequestException
from sqlalchemy import Engine, delete, func, insert, select
from sqlalchemy.exc import IntegrityError

from parapusula.services.notices import Notice
from parapusula.validation import new_id
from server.accounts import User
from server.database import app_values, devices, notices, utc_now
from server.schemas import DeviceBody

logger = logging.getLogger(__name__)

_KEY_NAME = "vapid_private_key"
_TIMEOUT_SECONDS = 8
_TIME_TO_LIVE = 24 * 60 * 60  # Telefon kapalıysa bildirim en çok bir gün bekletilir.
MAX_DEVICES = 10
# Bildirim adresi telefondan gelir. Sunucu yalnızca bilinen taşıyıcılara istek
# gönderir; yoksa kötü niyetli biri sunucuyu kendi ağındaki adreslere yönlendirebilirdi.
_CARRIERS = (
    ".push.apple.com",
    "fcm.googleapis.com",
    ".push.services.mozilla.com",
    ".notify.windows.com",
)


def is_known_carrier(endpoint: str) -> bool:
    """Bildirim adresinin bilinen bir taşıyıcıya ait olup olmadığı."""
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    allowed = any(host == name.lstrip(".") or host.endswith(name) for name in _CARRIERS)
    return parts.scheme == "https" and parts.port in (None, 443) and allowed


def _contact(origin: str) -> str:
    """Taşıyıcıya verilen iletişim adresi; Apple geçerli bir https adresi ister."""
    return origin if origin.startswith("https://") else "mailto:parapusula@localhost"


def has_valid_keys(p256dh: str, auth: str) -> bool:
    """Telefonun şifreleme anahtarları kullanılabilir mi (P-256 noktası ve 16 baytlık sır)."""
    try:
        point = base64.urlsafe_b64decode(p256dh + "=" * (-len(p256dh) % 4))
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
        return len(base64.urlsafe_b64decode(auth + "=" * (-len(auth) % 4))) == 16
    except (ValueError, TypeError):
        return False


@dataclass(frozen=True)
class _Device:
    id: str
    endpoint: str
    p256dh: str
    auth: str
    origin: str


class PushService:
    """Cihaz kaydı ve bildirim gönderimi.

    Args:
        engine: Veritabanı bağlantısı.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._key: Vapid02 | None = None

    # ------------------------------------------------------------------
    # İmza anahtarı
    # ------------------------------------------------------------------
    def _vapid(self) -> Vapid02:
        if self._key is None:
            self._key = Vapid02.from_pem(self._stored_key().encode("ascii"))
        return self._key

    def _stored_key(self) -> str:
        query = select(app_values.c.value).where(app_values.c.name == _KEY_NAME)
        with self._engine.connect() as connection:
            stored = connection.scalar(query)
        if stored:
            return str(stored)
        key = Vapid02()
        key.generate_keys()
        try:
            with self._engine.begin() as connection:
                pem = key.private_pem().decode("ascii")
                connection.execute(insert(app_values).values(name=_KEY_NAME, value=pem))
        except IntegrityError:
            pass  # Aynı anda açılan başka bir kopya anahtarı yazmış; onunki geçerlidir.
        with self._engine.connect() as connection:
            return str(connection.scalar(query))

    @property
    def public_key(self) -> str:
        """Telefonun kaydolurken kullandığı açık anahtar (base64url)."""
        key = self._vapid().public_key
        assert isinstance(key, ec.EllipticCurvePublicKey)
        raw = key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    # ------------------------------------------------------------------
    # Cihazlar
    # ------------------------------------------------------------------
    def add_device(self, user: User, device: DeviceBody, origin: str) -> None:
        """Cihazı kaydeder; aynı cihaz başka hesaptaysa bu hesaba geçer."""
        with self._engine.begin() as connection:
            connection.execute(delete(devices).where(devices.c.endpoint == device.endpoint))
            connection.execute(
                insert(devices).values(
                    id=new_id(),
                    user_id=user.id,
                    endpoint=device.endpoint,
                    p256dh=device.keys.p256dh,
                    auth=device.keys.auth,
                    origin=origin,
                    label=device.label,
                    created_at=utc_now(),
                )
            )
            newest = (
                select(devices.c.id)
                .where(devices.c.user_id == user.id)
                .order_by(devices.c.created_at.desc())
                .offset(MAX_DEVICES)
            )
            extra = [row.id for row in connection.execute(newest)]
            if extra:
                connection.execute(delete(devices).where(devices.c.id.in_(extra)))

    def remove_device(self, user_id: str, endpoint: str) -> None:
        """Cihazın kaydını siler."""
        with self._engine.begin() as connection:
            connection.execute(
                delete(devices).where(devices.c.endpoint == endpoint, devices.c.user_id == user_id)
            )

    def _devices(self, user_id: str) -> list[_Device]:
        query = select(devices).where(devices.c.user_id == user_id)
        with self._engine.connect() as connection:
            return [
                _Device(row.id, row.endpoint, row.p256dh, row.auth, row.origin)
                for row in connection.execute(query)
            ]

    # ------------------------------------------------------------------
    # Gönderim
    # ------------------------------------------------------------------
    def deliver(self, user_id: str, found: Iterable[Notice]) -> list[Notice]:
        """Daha önce söylenmemiş bildirimleri kaydeder ve kişinin cihazlarına gönderir."""
        fresh = [notice for notice in found if self._record(user_id, notice)]
        if fresh:
            self.send(user_id, fresh)
        return fresh

    def _record(self, user_id: str, notice: Notice) -> bool:
        known = select(notices.c.id).where(
            notices.c.user_id == user_id, notices.c.key == notice.key
        )
        try:
            with self._engine.begin() as connection:
                if connection.scalar(known) is not None:
                    return False
                connection.execute(
                    insert(notices).values(
                        user_id=user_id,
                        key=notice.key,
                        kind=notice.kind.value,
                        title=notice.title,
                        body=notice.body,
                        target=notice.target,
                        created_at=utc_now(),
                    )
                )
        except IntegrityError:
            return False  # Aynı anda çalışan başka bir denetim kaydetmiş.
        return True

    def unread_count(self, user_id: str) -> int:
        """Okunmamış bildirim sayısı."""
        query = (
            select(func.count())
            .select_from(notices)
            .where(notices.c.user_id == user_id, notices.c.read_at.is_(None))
        )
        with self._engine.connect() as connection:
            return int(connection.scalar(query) or 0)

    def send(self, user_id: str, found: list[Notice]) -> int:
        """Bildirimleri kişinin bütün cihazlarına gönderir; ulaşan gönderim sayısını verir."""
        targets = self._devices(user_id)
        if not targets or not found:
            return 0
        unread = self.unread_count(user_id)
        jobs = [(device, notice) for notice in found for device in targets]
        with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
            results = pool.map(lambda job: self._send_one(job[0], job[1], unread), jobs)
            return sum(results)

    def _send_one(self, device: _Device, notice: Notice, unread: int) -> bool:
        payload = {
            # Apple'ın bildirimsel biçimi. iOS 18.4 ve üstü bunu kendisi gösterir;
            # diğer tarayıcılarda aynı metni sw.js okur.
            "web_push": 8030,
            "notification": {
                "title": notice.title,
                "body": notice.body,
                "navigate": f"{device.origin}/#/{notice.target}",
                "lang": "tr",
                "dir": "ltr",
                "tag": notice.key,
                "silent": False,
                "app_badge": str(unread),
            },
        }
        try:
            webpush(
                subscription_info={
                    "endpoint": device.endpoint,
                    "keys": {"p256dh": device.p256dh, "auth": device.auth},
                },
                data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=self._vapid(),
                vapid_claims={"sub": _contact(device.origin)},
                ttl=_TIME_TO_LIVE,
                timeout=_TIMEOUT_SECONDS,
            )
        except WebPushException as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status in {404, 410}:
                # Kullanıcı izni kaldırmış ya da uygulamayı silmiş.
                with self._engine.begin() as connection:
                    connection.execute(delete(devices).where(devices.c.id == device.id))
            else:
                logger.warning("Bildirim gönderilemedi (%s)", status)
            return False
        except (RequestException, ValueError):
            logger.warning("Bildirim taşıyıcısına ulaşılamadı")
            return False
        return True
