"""Hesaplar, oturumlar ve deneme sınırı."""

import json
import re
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import Engine, Row, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from parapusula.app_data import AppData
from parapusula.exceptions import ValidationError
from parapusula.services.notices import NoticeKind, default_kinds
from parapusula.utils.text import normalize_for_match
from parapusula.validation import new_id
from server.database import attempts, ledgers, sessions, users, utc_now
from server.errors import AuthError, TooManyAttemptsError
from server.ledger import dump_ledger
from server.passwords import (
    check_strength,
    hash_password,
    hash_recovery_code,
    hash_token,
    new_recovery_code,
    verify_password,
)

SESSION_DAYS = 180
DEMO_HOURS = 24
_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")
_WRONG = "Kullanıcı adı ya da parola yanlış."


@dataclass(frozen=True)
class User:
    """Oturum açmış kişi."""

    id: str
    username: str
    is_demo: bool
    kinds: frozenset[NoticeKind]


def to_user(row: Row[Any]) -> User:
    """Veritabanı satırını kişiye çevirir."""
    known = {kind.value for kind in NoticeKind}
    kinds = frozenset(NoticeKind(name) for name in json.loads(row.notice_kinds) if name in known)
    return User(id=row.id, username=row.username, is_demo=row.is_demo, kinds=kinds)


def clean_username(raw: str) -> str:
    """Kullanıcı adını tek biçime getirir: "Halil İ." ve "halil i." aynı kişidir.

    Raises:
        ValidationError: Ad kurallara uymuyorsa.
    """
    name = normalize_for_match(raw).replace(" ", "")
    if not _USERNAME.match(name):
        raise ValidationError(
            "Kullanıcı adı 3-30 karakter olmalı. Harf, rakam, nokta, tire ve alt çizgi "
            "kullanılabilir."
        )
    return name


class Accounts:
    """Hesap ve oturum işlemleri.

    Args:
        engine: Veritabanı bağlantısı.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    # ------------------------------------------------------------------
    # Deneme sınırı
    # ------------------------------------------------------------------
    def guard(self, bucket: str, limit: int, minutes: int, *, count: bool = True) -> None:
        """Bir işin belli sürede en çok ``limit`` kez yapılmasına izin verir.

        Raises:
            TooManyAttemptsError: Sınır aşıldıysa.
        """
        now = utc_now()
        since = now - timedelta(minutes=minutes)
        with self._engine.begin() as connection:
            used = connection.scalar(
                select(func.count())
                .select_from(attempts)
                .where(attempts.c.bucket == bucket, attempts.c.created_at > since)
            )
            if used is not None and used >= limit:
                raise TooManyAttemptsError(
                    f"Kısa sürede çok fazla deneme yapıldı. {minutes} dakika sonra tekrar dene."
                )
            if count:
                connection.execute(insert(attempts).values(bucket=bucket, created_at=now))
                connection.execute(
                    delete(attempts).where(attempts.c.created_at < now - timedelta(days=1))
                )

    def _record(self, bucket: str) -> None:
        with self._engine.begin() as connection:
            connection.execute(insert(attempts).values(bucket=bucket, created_at=utc_now()))

    # ------------------------------------------------------------------
    # Hesap
    # ------------------------------------------------------------------
    def create(self, username: str, password: str, data: AppData) -> tuple[User, str]:
        """Hesap açar; kişiyi ve bir kez gösterilecek kurtarma kodunu verir.

        Raises:
            ValidationError: Ad ya da parola uygun değilse, ad alınmışsa.
        """
        name = clean_username(username)
        check_strength(password, name)
        code = new_recovery_code()
        user = self._insert(name, hash_password(password), hash_recovery_code(code), False, data)
        return user, code

    def create_demo(self, data: AppData) -> User:
        """Bir gün sonra silinecek, parolasız örnek hesap açar."""
        self.remove_old_demos()
        name = f"ornek-{secrets.token_hex(4)}"
        return self._insert(name, hash_password(secrets.token_urlsafe(24)), None, True, data)

    def _insert(
        self, name: str, password_hash: str, recovery_hash: str | None, is_demo: bool, data: AppData
    ) -> User:
        user_id, now = new_id(), utc_now()
        try:
            with self._engine.begin() as connection:
                connection.execute(
                    insert(users).values(
                        id=user_id,
                        username=name,
                        password_hash=password_hash,
                        recovery_hash=recovery_hash,
                        is_demo=is_demo,
                        notice_kinds=json.dumps(sorted(default_kinds())),
                        created_at=now,
                    )
                )
                connection.execute(
                    insert(ledgers).values(
                        user_id=user_id, version=1, body=dump_ledger(data), updated_at=now
                    )
                )
        except IntegrityError as exc:
            raise ValidationError("Bu kullanıcı adı alınmış. Başka bir ad dene.") from exc
        return User(id=user_id, username=name, is_demo=is_demo, kinds=frozenset(default_kinds()))

    def remove_old_demos(self) -> None:
        """Süresi dolan örnek hesapları siler."""
        limit = utc_now() - timedelta(hours=DEMO_HOURS)
        with self._engine.begin() as connection:
            connection.execute(
                delete(users).where(users.c.is_demo.is_(True), users.c.created_at < limit)
            )

    def _check_password(self, user_id: str, password: str) -> None:
        bucket = f"parola:{user_id}"
        self.guard(bucket, 8, 15, count=False)
        with self._engine.connect() as connection:
            stored = connection.scalar(select(users.c.password_hash).where(users.c.id == user_id))
        if not verify_password(password, stored):
            self._record(bucket)
            raise ValidationError("Şimdiki parola yanlış.")

    def change_password(self, user: User, current: str, new: str, keep_token: str) -> None:
        """Parolayı değiştirir ve diğer cihazlardaki oturumları kapatır."""
        self._check_password(user.id, current)
        check_strength(new, user.username)
        with self._engine.begin() as connection:
            connection.execute(
                update(users).where(users.c.id == user.id).values(password_hash=hash_password(new))
            )
            connection.execute(
                delete(sessions).where(
                    sessions.c.user_id == user.id, sessions.c.token_hash != hash_token(keep_token)
                )
            )

    def renew_recovery_code(self, user: User, password: str) -> str:
        """Yeni kurtarma kodu üretir; eskisi geçersiz olur."""
        self._check_password(user.id, password)
        code = new_recovery_code()
        with self._engine.begin() as connection:
            connection.execute(
                update(users)
                .where(users.c.id == user.id)
                .values(recovery_hash=hash_recovery_code(code))
            )
        return code

    def recover(self, username: str, code: str, new_password: str) -> tuple[User, str]:
        """Kurtarma koduyla parolayı yeniler; kod tek kullanımlıktır, yenisi verilir."""
        name = normalize_for_match(username).replace(" ", "")[:40]
        self.guard(f"kurtarma:{name}", 8, 60)
        with self._engine.connect() as connection:
            row = connection.execute(select(users).where(users.c.username == name)).first()
        expected = (row.recovery_hash if row else None) or ""
        if not secrets.compare_digest(expected, hash_recovery_code(code)) or row is None:
            raise ValidationError("Kullanıcı adı ya da kurtarma kodu yanlış.")
        check_strength(new_password, name)
        fresh = new_recovery_code()
        with self._engine.begin() as connection:
            connection.execute(
                update(users)
                .where(users.c.id == row.id)
                .values(
                    password_hash=hash_password(new_password),
                    recovery_hash=hash_recovery_code(fresh),
                )
            )
            connection.execute(delete(sessions).where(sessions.c.user_id == row.id))
        return to_user(row), fresh

    def delete(self, user: User, password: str) -> None:
        """Hesabı ve ona ait her şeyi siler (örnek hesapta parola istenmez)."""
        if not user.is_demo:
            self._check_password(user.id, password)
        with self._engine.begin() as connection:
            connection.execute(delete(users).where(users.c.id == user.id))

    def set_kinds(self, user: User, kinds: Iterable[NoticeKind]) -> None:
        """Hangi bildirimlerin açık olduğunu kaydeder."""
        with self._engine.begin() as connection:
            connection.execute(
                update(users)
                .where(users.c.id == user.id)
                .values(notice_kinds=json.dumps(sorted(set(kinds))))
            )

    # ------------------------------------------------------------------
    # Oturum
    # ------------------------------------------------------------------
    def login(self, username: str, password: str, address: str) -> User:
        """Kullanıcı adı ve parolayı denetler.

        Raises:
            AuthError: Bilgiler yanlışsa (hangisinin yanlış olduğu söylenmez).
            TooManyAttemptsError: Çok fazla yanlış deneme yapıldıysa.
        """
        name = normalize_for_match(username).replace(" ", "")[:40]
        # Sıkı sınır "bu adresten bu hesaba" içindir; yoksa bir yabancı yanlış parola
        # deneyerek hesabın gerçek sahibini dışarıda bırakabilirdi.
        limits = {
            f"giris:{name}:{address}": 8,
            f"giris-ad:{name}": 60,
            f"giris-adres:{address}": 60,
        }
        for bucket, limit in limits.items():
            self.guard(bucket, limit, 15, count=False)
        with self._engine.connect() as connection:
            row = connection.execute(select(users).where(users.c.username == name)).first()
        if not verify_password(password, row.password_hash if row else None) or row is None:
            for bucket in limits:
                self._record(bucket)
            raise AuthError(_WRONG)
        return to_user(row)

    def open_session(self, user: User) -> str:
        """Yeni oturum açar; telefona verilecek gizli değeri döndürür."""
        token, now = secrets.token_urlsafe(32), utc_now()
        with self._engine.begin() as connection:
            connection.execute(delete(sessions).where(sessions.c.expires_at < now))
            connection.execute(
                insert(sessions).values(
                    token_hash=hash_token(token),
                    user_id=user.id,
                    created_at=now,
                    seen_at=now,
                    expires_at=now + timedelta(days=SESSION_DAYS),
                )
            )
        return token

    def user_for(self, token: str | None) -> User:
        """Oturumun sahibini bulur; kullanıldıkça süresini uzatır.

        Raises:
            AuthError: Oturum yoksa ya da süresi dolduysa.
        """
        if not token:
            raise AuthError("Devam etmek için giriş yap.")
        digest, now = hash_token(token), utc_now()
        with self._engine.connect() as connection:
            row = connection.execute(
                select(users, sessions.c.seen_at)
                .join(sessions, sessions.c.user_id == users.c.id)
                .where(sessions.c.token_hash == digest, sessions.c.expires_at > now)
            ).first()
        if row is None:
            raise AuthError("Oturumun kapanmış. Yeniden giriş yap.")
        if now - row.seen_at > timedelta(days=1):
            with self._engine.begin() as connection:
                connection.execute(
                    update(sessions)
                    .where(sessions.c.token_hash == digest)
                    .values(seen_at=now, expires_at=now + timedelta(days=SESSION_DAYS))
                )
        return to_user(row)

    def close_session(self, token: str | None) -> None:
        """Oturumu kapatır."""
        if token:
            with self._engine.begin() as connection:
                connection.execute(
                    delete(sessions).where(sessions.c.token_hash == hash_token(token))
                )
