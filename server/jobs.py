"""Günlük denetim: herkesin defterine bakıp gereken bildirimleri gönderme."""

import logging
import threading
import time
from typing import TYPE_CHECKING

from sqlalchemy import or_, select, update

from parapusula.exceptions import ParaPusulaError
from parapusula.services.notices import current_notices
from parapusula.utils import clock
from server.accounts import to_user
from server.database import users
from server.ledger import Ledger

if TYPE_CHECKING:
    from server.context import Services

logger = logging.getLogger(__name__)

FIRST_HOUR = 9  # Bildirimler sabah 9'dan önce gönderilmez.
_TIME_BUDGET_SECONDS = 45
_FIRST_WAIT_SECONDS = 5
_LOOP_SECONDS = 300


def is_time_to_notify() -> bool:
    """Günün bildirimlerini gönderme saati geldi mi."""
    return clock.now().hour >= FIRST_HOUR


def run_daily_check(services: "Services", *, budget: float = _TIME_BUDGET_SECONDS) -> int:
    """Bugün henüz bakılmamış hesapları denetler; bakılan hesap sayısını verir.

    Süre dolarsa kalan hesaplar bir sonraki çağrıya bırakılır. Bir hesaptaki
    hata diğerlerini durdurmaz.
    """
    engine = services.engine
    today = clock.today()
    started = time.monotonic()
    services.accounts.remove_old_demos()
    waiting = select(users).where(or_(users.c.checked_on.is_(None), users.c.checked_on < today))
    with engine.connect() as connection:
        rows = connection.execute(waiting.order_by(users.c.checked_on)).all()
    checked = 0
    for row in rows:
        if time.monotonic() - started > budget:
            break
        user = to_user(row)
        # Önce işaretlenir: aynı anda çalışan ikinci bir denetim aynı hesaba girmez.
        with engine.begin() as connection:
            claimed = connection.execute(
                update(users)
                .where(
                    users.c.id == user.id,
                    or_(users.c.checked_on.is_(None), users.c.checked_on < today),
                )
                .values(checked_on=today)
            )
        if claimed.rowcount != 1:
            continue
        try:
            found = Ledger(engine, user.id).run(
                lambda container, kinds=user.kinds: current_notices(container, set(kinds))
            )
            services.push.deliver(user.id, found)
        except ParaPusulaError:
            logger.exception("Günlük denetim bir hesapta yapılamadı")
        checked += 1
    return checked


class DailyLoop:
    """Bilgisayarda çalışırken günlük denetimi arka planda yapan iş parçacığı.

    Args:
        services: Sunucu servisleri.
    """

    def __init__(self, services: "Services") -> None:
        self._services = services
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._work, name="gunluk-denetim", daemon=True)

    def start(self) -> None:
        """Denetimi başlatır."""
        self._thread.start()

    def stop(self) -> None:
        """Denetimi durdurur."""
        self._stop.set()

    def tick(self) -> int:
        """Saati geldiyse denetimi yapar; bakılan hesap sayısını verir."""
        if not is_time_to_notify():
            return 0
        try:
            return run_daily_check(self._services)
        except Exception:
            # Veritabanı bir an meşgul olabilir; beş dakika sonra yeniden denenir.
            logger.exception("Günlük denetim tamamlanamadı")
            return 0

    def _work(self) -> None:
        wait = _FIRST_WAIT_SECONDS
        while not self._stop.wait(wait):
            self.tick()
            wait = _LOOP_SECONDS
