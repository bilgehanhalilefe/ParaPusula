"""Veritabanı tabloları ve bağlantı.

Bilgisayarda SQLite, internette PostgreSQL kullanılır. SQLAlchemy ikisine de
aynı kodla bağlanır.

Kişinin bütün defteri (işlemler, limitler, hedefler) ``ledgers`` tablosunda tek
bir JSON belgesidir. Hesaplamalar zaten her seferinde defterin tamamını
okuduğu için belgeyi satırlara bölmek hız kazandırmaz; tek belge ise her kaydı
"ya hep ya hiç" yapar ve masaüstü sürümünün yedek dosyasıyla aynı biçimdedir.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)

metadata = MetaData()


def _owner(**options: Any) -> Column[str]:
    """Hesap silinince onunla birlikte silinen satırların sahibi."""
    return Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **options)


users = Table(
    "users",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("username", String(40), nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("recovery_hash", String(64)),
    Column("is_demo", Boolean, nullable=False, default=False),
    Column("notice_kinds", Text, nullable=False),
    Column("checked_on", Date),
    Column("created_at", DateTime, nullable=False),
)

sessions = Table(
    "sessions",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    _owner(index=True),
    Column("created_at", DateTime, nullable=False),
    Column("seen_at", DateTime, nullable=False),
    Column("expires_at", DateTime, nullable=False),
)

ledgers = Table(
    "ledgers",
    metadata,
    _owner(primary_key=True),
    Column("version", Integer, nullable=False),
    Column("body", Text, nullable=False),
    Column("cpi", Text),
    Column("updated_at", DateTime, nullable=False),
)

snapshots = Table(
    "snapshots",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _owner(index=True),
    Column("body", Text, nullable=False),
    Column("created_at", DateTime, nullable=False),
)

devices = Table(
    "devices",
    metadata,
    Column("id", String(36), primary_key=True),
    _owner(index=True),
    Column("endpoint", Text, nullable=False, unique=True),
    Column("p256dh", String(200), nullable=False),
    Column("auth", String(100), nullable=False),
    Column("origin", String(300), nullable=False),
    Column("label", String(60), nullable=False),
    Column("created_at", DateTime, nullable=False),
)

notices = Table(
    "notices",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _owner(),
    Column("key", String(200), nullable=False),
    Column("kind", String(20), nullable=False),
    Column("title", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("target", String(60), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("read_at", DateTime),
    UniqueConstraint("user_id", "key"),
)

attempts = Table(
    "attempts",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("bucket", String(120), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Index("attempts_bucket_time", "bucket", "created_at"),
)

# Sunucunun kendi değerleri: bildirim imza anahtarı, son günlük denetim zamanı.
app_values = Table(
    "app_values",
    metadata,
    Column("name", String(60), primary_key=True),
    Column("value", Text, nullable=False),
)


def utc_now() -> datetime:
    """Veritabanına yazılan an (UTC, saat dilimi bilgisi olmadan)."""
    return datetime.now(UTC).replace(tzinfo=None)


def open_database(url: str) -> Engine:
    """Veritabanına bağlanır ve eksik tabloları oluşturur."""
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})

        @event.listens_for(engine, "connect")
        def _configure(connection: Any, _record: Any) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
    else:
        engine = create_engine(
            url,
            pool_size=3,
            max_overflow=2,
            pool_pre_ping=True,
            pool_recycle=240,
            # Bağlantı havuzu (PgBouncer) arkasında hazır deyimler sorun çıkarabilir.
            connect_args={"prepare_threshold": None, "connect_timeout": 10},
        )
    metadata.create_all(engine)
    return engine
