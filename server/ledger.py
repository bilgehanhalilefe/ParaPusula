"""Kişinin defterini veritabanından açma ve tek seferde kaydetme.

Servisler (``parapusula.services``) defterin nerede durduğunu bilmez; yalnızca
``Repository`` arayüzünü tanır. Buradaki sınıf aynı arayüzü veritabanıyla
gerçekleştirir, bu yüzden hesaplama kodu masaüstündekiyle aynıdır.

Aynı hesap iki cihazda açık olabilir. Her kayıtta defterin sürüm numarası bir
artar ve kayıt yalnızca numara hâlâ okunduğu gibiyse yapılır. Araya başka bir
kayıt girdiyse iş, yeni defterin üstünde baştan yapılır; hiçbir kayıt kaybolmaz.
"""

import json
import time
from collections.abc import Callable
from datetime import timedelta
from typing import TypeVar

from sqlalchemy import Engine, delete, insert, select, update

from parapusula.app_data import AppData, CpiData
from parapusula.services.container import ServiceContainer, build_services
from parapusula.storage.base import Repository
from parapusula.storage.serialization import parse_app_data
from parapusula.utils import clock
from server.database import ledgers, snapshots, utc_now
from server.errors import AuthError, ConflictError

ResultT = TypeVar("ResultT")
SNAPSHOT_KEEP = 10
_TRIES = 5


def dump_ledger(data: AppData) -> str:
    """Defteri boşluksuz JSON metnine çevirir."""
    return json.dumps(data.to_dict(), ensure_ascii=False, separators=(",", ":"))


class LedgerRepository(Repository):
    """Tek bir isteğin çalıştığı defter kopyası.

    ``save()`` yalnızca belleği doğrular; veritabanına yazma işi ``commit()`` ile
    isteğin sonunda bir kez yapılır. Böylece "harcama ekle + kural ekle" gibi iki
    adımlı işler de ya tamamen kaydedilir ya da hiç kaydedilmez.
    """

    def __init__(self, engine: Engine, user_id: str) -> None:
        super().__init__()
        self._engine = engine
        self._user_id = user_id
        self._version = 0
        self._original = ""
        self._cpi: str | None = None
        self._changed = False

    def _load(self) -> AppData:
        with self._engine.connect() as connection:
            row = connection.execute(
                select(ledgers).where(ledgers.c.user_id == self._user_id)
            ).first()
        if row is None:
            raise AuthError("Bu hesap silinmiş.")
        self._version, self._original, self._cpi = row.version, row.body, row.cpi
        return parse_app_data(row.body)

    def _write(self, data: AppData) -> None:
        self._changed = True

    def load_cpi(self) -> CpiData:
        """Kişinin TÜFE verisi (girilmediyse boş)."""
        self.get_data()
        return CpiData.from_dict(json.loads(self._cpi)) if self._cpi else CpiData()

    def save_cpi(self, cpi: CpiData) -> None:
        """TÜFE verisini defterle birlikte kaydedilmek üzere ayırır."""
        self.get_data()
        self._cpi = json.dumps(cpi.to_dict(), ensure_ascii=False)
        self._changed = True

    def commit(self) -> bool:
        """Değişiklik varsa defteri veritabanına yazar; yazdıysa ``True`` verir.

        Raises:
            ConflictError: Defter okunduktan sonra başka bir cihaz kayıt yaptıysa.
        """
        if not self._changed:
            return False
        now = utc_now()
        with self._engine.begin() as connection:
            result = connection.execute(
                update(ledgers)
                .where(ledgers.c.user_id == self._user_id, ledgers.c.version == self._version)
                .values(
                    body=dump_ledger(self.get_data()),
                    cpi=self._cpi,
                    version=self._version + 1,
                    updated_at=now,
                )
            )
            if result.rowcount != 1:
                raise ConflictError("Defter başka bir cihazdan değiştirildi. Tekrar dene.")
            newest = connection.scalar(
                select(snapshots.c.created_at)
                .where(snapshots.c.user_id == self._user_id)
                .order_by(snapshots.c.id.desc())
                .limit(1)
            )
            # Günde bir kez, o günün ilk değişikliğinden önceki hâl saklanır.
            if newest is None or now - newest > timedelta(days=1):
                connection.execute(
                    insert(snapshots).values(
                        user_id=self._user_id, body=self._original, created_at=now
                    )
                )
                old = (
                    select(snapshots.c.id)
                    .where(snapshots.c.user_id == self._user_id)
                    .order_by(snapshots.c.id.desc())
                    .offset(SNAPSHOT_KEEP)
                )
                stale = [row.id for row in connection.execute(old)]
                if stale:
                    connection.execute(delete(snapshots).where(snapshots.c.id.in_(stale)))
        self._version += 1
        self._changed = False
        return True


class Ledger:
    """Bir kişinin defteri üstünde iş yapma.

    Args:
        engine: Veritabanı bağlantısı.
        user_id: Defterin sahibi.
    """

    def __init__(self, engine: Engine, user_id: str) -> None:
        self._engine = engine
        self._user_id = user_id

    def run(self, action: Callable[[ServiceContainer], ResultT]) -> ResultT:
        """İşi güncel defterle yapar ve değişiklik olduysa kaydeder.

        Günü gelen düzenli ödemeler önce işlenir. Araya başka bir kayıt girerse
        iş yeni defterle baştan yapılır; bu yüzden ``action`` yalnızca kendisine
        verilen servisleri değiştirmelidir.
        """
        for attempt in range(_TRIES):
            repo = LedgerRepository(self._engine, self._user_id)
            services = build_services(repo, clock.today)
            services.recurring.generate_due()
            result = action(services)
            try:
                repo.commit()
            except ConflictError:
                if attempt == _TRIES - 1:
                    raise
                time.sleep(0.03 * (attempt + 1))
                continue
            return result
        raise ConflictError("Defter kaydedilemedi. Tekrar dene.")
