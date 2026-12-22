"""JSON dosyası tabanlı repository.

Güvenlik önlemleri:

* **Atomik yazma:** Veri önce aynı klasördeki geçici bir dosyaya yazılır,
  ``flush`` + ``os.fsync`` ile diske indirilir, sonra ``os.replace`` ile tek
  adımda asıl dosyanın yerine konur. Program yazarken çökse bile asıl dosya
  ya eski hâliyle ya da yeni hâliyle kalır; yarım yazılmış dosya oluşmaz.
* **Yedekleme:** Her kayıttan önce mevcut dosya ``data/backups/`` altına zaman
  damgalı olarak kopyalanır; en son 10 yedek tutulur.
* **Kurtarma:** Dosya bozuksa ya da doğrulamadan geçmiyorsa en son geçerli
  yedek yüklenir ve kullanıcı uyarılır. Bozuk dosya silinmez, ayrı bir adla
  saklanır: veri asla sessizce silinmez.
* **Birden çok sekme:** Her tarayıcı sekmesinin kendi repository'si vardır.
  Dosyanın imzası (değişme zamanı, boyut) izlenir: ``refresh`` başka sekmede
  yapılan değişiklikleri yükler, ``_write`` ise dosya bu arada değiştiyse
  üzerine yazmayı reddeder. Hiçbir sekme ötekinin kaydını silemez.
* **Kodlama:** Dosyalar her zaman ``encoding="utf-8"`` ile okunur ve yazılır.
"""

import json
import logging
import os
import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from parapusula.app_data import AppData, CpiData
from parapusula.config import (
    BACKUP_KEEP_COUNT,
    CPI_FILE,
    DATA_FILE,
    SAMPLE_CPI_FILE,
)
from parapusula.defaults import default_app_data
from parapusula.exceptions import NewerSchemaError, ParaPusulaError, StorageError, ValidationError
from parapusula.storage.base import BackupInfo, Repository
from parapusula.storage.serialization import dump_json, parse_app_data, serialize_app_data

logger = logging.getLogger(__name__)

_BACKUP_PREFIX = "parapusula-"
_TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S-%f"
# Streamlit'te her oturum aynı süreçte ayrı bir iş parçacığıdır; "değişti mi
# diye bak, sonra yaz" adımları araya başka bir oturum girmeden çalışmalıdır.
_FILE_LOCK = threading.RLock()

CONFLICT_MESSAGE = (
    "Veri başka bir sekmede değiştirildi, bu yüzden son işlemin kaydedilmedi. "
    "Sayfa güncel veriyle yenilendi; işlemi tekrar yapabilirsin."
)

FileSignature = tuple[int, int, int]


def atomic_write_text(path: Path, text: str) -> None:
    """Metni dosyaya atomik olarak yazar.

    Raises:
        StorageError: Yazma başarısız olursa (asıl dosya değişmeden kalır).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)  # noqa: PTH105 - atomik değiştirme açıkça os.replace ile
    except OSError as exc:
        temp_path.unlink(missing_ok=True)
        logger.exception("Dosya yazılamadı: %s", path)
        raise StorageError(f"Veri kaydedilemedi: {exc.strerror or exc}") from exc
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise StorageError(f"'{path.name}' dosyası okunamadı.") from exc


class JsonRepository(Repository):
    """Veriyi ``data/parapusula.json`` dosyasında saklayan repository.

    Args:
        data_file: Ana veri dosyası.
        cpi_file: TÜFE dosyası.
        backup_dir: Yedek klasörü (varsayılan: veri klasörü altında ``backups``).
        keep_backups: Tutulacak yedek sayısı.
        sample_cpi_file: TÜFE dosyası yoksa kullanılacak örnek dosya.
    """

    def __init__(
        self,
        data_file: Path = DATA_FILE,
        cpi_file: Path | None = None,
        backup_dir: Path | None = None,
        keep_backups: int = BACKUP_KEEP_COUNT,
        sample_cpi_file: Path = SAMPLE_CPI_FILE,
    ) -> None:
        super().__init__()
        self.data_file = Path(data_file)
        self.cpi_file = Path(cpi_file) if cpi_file else self.data_file.parent / CPI_FILE.name
        self.backup_dir = Path(backup_dir) if backup_dir else self.data_file.parent / "backups"
        self.keep_backups = keep_backups
        self.sample_cpi_file = Path(sample_cpi_file)
        self.recovered_from_backup = False
        self._signature: FileSignature | None = None

    # ------------------------------------------------------------------
    # Başka oturumlarla eşgüdüm
    # ------------------------------------------------------------------
    def _file_signature(self) -> FileSignature | None:
        try:
            info = self.data_file.stat()
        except FileNotFoundError:
            return None
        return (info.st_mtime_ns, info.st_size, info.st_ino)

    def refresh(self) -> bool:
        """Dosya başka bir oturumda değiştiyse yeniden yükler."""
        with _FILE_LOCK:
            if self._data is None or self._file_signature() == self._signature:
                return False
            self.reload()
        logger.info("Veri başka bir oturumda değişmiş, yeniden yüklendi.")
        return True

    # ------------------------------------------------------------------
    # Yükleme ve kurtarma
    # ------------------------------------------------------------------
    def _load(self) -> AppData:
        with _FILE_LOCK:
            data = self._load_file()
            self._signature = self._file_signature()
            return data

    def _load_file(self) -> AppData:
        if not self.data_file.exists():
            logger.info("Veri dosyası yok, varsayılanlarla oluşturuluyor: %s", self.data_file)
            data = default_app_data()
            self._write_file(data)
            return data
        try:
            return parse_app_data(_read_text(self.data_file))
        except ParaPusulaError as exc:
            logger.error("Veri dosyası okunamadı: %s", exc.user_message)
            if isinstance(exc, NewerSchemaError) or isinstance(exc.__cause__, OSError):
                # Yeni sürüm dosyası, kilit ya da erişim sorunu: içerik bozuk değildir,
                # yedekle ezilmemeli.
                raise
            return self._recover(exc)

    def _recover(self, error: ParaPusulaError) -> AppData:
        """Bozuk dosyayı saklar ve en son geçerli yedeği yükler."""
        corrupt_copy = self._preserve_corrupt_file()
        for backup in self.list_backups():
            try:
                data = parse_app_data(_read_text(self.backup_dir / backup.name))
            except ParaPusulaError:
                logger.warning("Yedek de geçersiz, atlanıyor: %s", backup.name)
                continue
            self._write_file(data)
            self.recovered_from_backup = True
            self.warnings.append(
                f"Veri dosyası okunamadı ({error.user_message}). En son geçerli yedek "
                f"({backup.created_at:%d.%m.%Y %H:%M}) yüklendi. Bozuk dosya "
                f"'{corrupt_copy.name}' adıyla saklandı."
            )
            logger.warning("Veri yedekten kurtarıldı: %s", backup.name)
            return data

        data = default_app_data()
        self._write_file(data)
        self.warnings.append(
            f"Veri dosyası okunamadı ({error.user_message}) ve geçerli bir yedek bulunamadı. "
            f"Boş veriyle başlandı; bozuk dosya '{corrupt_copy.name}' adıyla saklandı."
        )
        return data

    def _preserve_corrupt_file(self) -> Path:
        stamp = datetime.now().strftime(_TIMESTAMP_FORMAT)
        target = self.data_file.with_name(f"{self.data_file.stem}.bozuk-{stamp}.json")
        shutil.copy2(self.data_file, target)
        return target

    # ------------------------------------------------------------------
    # Yazma
    # ------------------------------------------------------------------
    def _write(self, data: AppData) -> None:
        with _FILE_LOCK:
            if self._signature is not None and self._file_signature() != self._signature:
                self._committed = None  # geri alma, dosyadaki güncel veriyi yüklesin
                raise StorageError(CONFLICT_MESSAGE)
            if self.data_file.exists():
                self.create_backup()
            self._write_file(data)
            self._signature = self._file_signature()

    def _write_file(self, data: AppData) -> None:
        atomic_write_text(self.data_file, serialize_app_data(data))
        logger.info("Veri kaydedildi (%d işlem).", len(data.transactions))

    # ------------------------------------------------------------------
    # Yedekler
    # ------------------------------------------------------------------
    def create_backup(self) -> BackupInfo | None:
        """Mevcut veri dosyasının zaman damgalı bir kopyasını alır ve eskileri temizler."""
        if not self.data_file.exists():
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now()
        target = self.backup_dir / f"{_BACKUP_PREFIX}{stamp.strftime(_TIMESTAMP_FORMAT)}.json"
        counter = 1
        while target.exists():
            target = target.with_name(f"{target.stem}-{counter}.json")
            counter += 1
        try:
            shutil.copy2(self.data_file, target)
        except OSError as exc:
            raise StorageError("Yedek alınamadı.") from exc
        self._rotate_backups()
        return BackupInfo(name=target.name, created_at=stamp, size_bytes=target.stat().st_size)

    def _rotate_backups(self) -> None:
        for old in self.list_backups()[self.keep_backups :]:
            (self.backup_dir / old.name).unlink(missing_ok=True)

    def list_backups(self) -> list[BackupInfo]:
        """Yedekleri en yeniden en eskiye sıralı verir."""
        if not self.backup_dir.exists():
            return []
        backups: list[BackupInfo] = []
        for path in self.backup_dir.glob(f"{_BACKUP_PREFIX}*.json"):
            stamp_text = path.stem[len(_BACKUP_PREFIX) :][: len("YYYYmmdd-HHMMSS-ffffff")]
            try:
                created = datetime.strptime(stamp_text, _TIMESTAMP_FORMAT)
            except ValueError:
                continue
            backups.append(BackupInfo(path.name, created, path.stat().st_size))
        return sorted(backups, key=lambda item: item.name, reverse=True)

    def restore_backup(self, name: str) -> AppData:
        """Seçilen yedeği doğrulayıp geri yükler; mevcut veri önce yedeklenir.

        Raises:
            StorageError: Yedek bulunamazsa ya da okunamazsa.
        """
        if Path(name).name != name or not name.startswith(_BACKUP_PREFIX):
            raise StorageError("Geçersiz yedek adı.")
        path = self.backup_dir / name
        if not path.exists():
            raise StorageError("Yedek dosyası bulunamadı.")
        data = parse_app_data(_read_text(path))
        self.replace_data(data)
        return data

    # ------------------------------------------------------------------
    # TÜFE
    # ------------------------------------------------------------------
    def load_cpi(self) -> CpiData:
        """TÜFE verisini okur; dosya yoksa örnek veriyi döndürür."""
        if self.cpi_file.exists():
            try:
                return CpiData.from_dict(json.loads(_read_text(self.cpi_file)))
            except (ValueError, ParaPusulaError) as exc:
                message = exc.user_message if isinstance(exc, ParaPusulaError) else str(exc)
                logger.error("TÜFE dosyası okunamadı: %s", message)
                self.warnings.append(
                    "TÜFE dosyası okunamadı; örnek TÜFE verisi kullanılıyor. "
                    "Ayarlar sayfasından verileri yeniden girebilirsiniz."
                )
        return self.load_sample_cpi()

    def load_sample_cpi(self) -> CpiData:
        """``sample_data/tufe_ornek.json`` dosyasındaki yapay örnek veriyi okur."""
        if not self.sample_cpi_file.exists():
            return CpiData(source="Örnek (yapay)", is_sample=True, values={})
        try:
            cpi = CpiData.from_dict(json.loads(_read_text(self.sample_cpi_file)))
        except (ValueError, ValidationError, StorageError):
            return CpiData(source="Örnek (yapay)", is_sample=True, values={})
        cpi.is_sample = True
        return cpi

    def save_cpi(self, cpi: CpiData) -> None:
        """TÜFE verisini atomik olarak yazar."""
        atomic_write_text(self.cpi_file, dump_json(cpi.to_dict()))
