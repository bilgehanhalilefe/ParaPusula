"""Sunucu ayarları. Hepsi ortam değişkeninden gelir; hiçbiri zorunlu değildir."""

import os
from dataclasses import dataclass
from pathlib import Path

from parapusula.config import DATA_DIR, PROJECT_ROOT

PUBLIC_DIR = PROJECT_ROOT / "public"
LOCAL_DATABASE = DATA_DIR / "mobil.db"

# Tek bir isteğin en büyük gövdesi. Fotoğraf sunucuya gelmez; en büyük istek yedek dosyasıdır.
MAX_BODY_BYTES = 4_000_000


@dataclass(frozen=True)
class Settings:
    """Çalışma ayarları.

    Attributes:
        database_url: SQLAlchemy bağlantı adresi.
        is_hosted: Uygulama internette bir barındırma hizmetinde mi çalışıyor.
        cron_secret: Tanımlıysa günlük denetimi yalnızca bu parolayı bilen çalıştırabilir.
    """

    database_url: str | None
    is_hosted: bool = False
    cron_secret: str | None = None


def _database_url(raw: str) -> str:
    """Barındırma hizmetlerinin verdiği adresi SQLAlchemy'nin beklediği yazıma çevirir."""
    for prefix in ("postgresql://", "postgres://"):
        if raw.startswith(prefix):
            return "postgresql+psycopg://" + raw[len(prefix) :]
    return raw


def load_settings() -> Settings:
    """Ayarları ortam değişkenlerinden okur.

    Bilgisayarda veritabanı adresi verilmezse ``data/mobil.db`` dosyası kullanılır.
    Barındırma hizmetinde dosyalar kalıcı değildir; orada adres verilmemişse
    ``database_url`` boş kalır ve uygulama bunu açıkça söyler.
    """
    is_hosted = bool(os.environ.get("VERCEL"))
    raw = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if raw:
        url: str | None = _database_url(raw)
    elif is_hosted:
        url = None
    else:
        LOCAL_DATABASE.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{Path(LOCAL_DATABASE).as_posix()}"
    return Settings(
        database_url=url, is_hosted=is_hosted, cron_secret=os.environ.get("CRON_SECRET") or None
    )
