"""Repository arayüzü.

Repository deseni: servisler verinin nerede saklandığını (JSON dosyası,
bellek, ileride SQLite) bilmez; yalnızca bu soyut sınıfın sunduğu
işlemleri kullanır. Somut sınıf servislerin constructor'ına verilir
(Dependency Injection); böylece testlerde bellek içi repository kullanılır.

Veri bir kez yüklenip bellekte tutulur. Servisler bellekteki ``AppData``
nesnesini değiştirir ve ardından ``save()`` çağırır. Kayıt başarısız olursa
bellek son kaydedilen hâline geri alınır; böylece kullanıcıya "kaydedilemedi"
denen bir değişiklik sonraki kayıtla birlikte sessizce yazılmaz.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from parapusula.app_data import AppData, CpiData
from parapusula.exceptions import StorageError
from parapusula.validation import validate_app_data


@dataclass(frozen=True)
class BackupInfo:
    """Otomatik yedek dosyası hakkında bilgi."""

    name: str
    created_at: datetime
    size_bytes: int


class Repository(ABC):
    """Bütün repository'lerin ortak arayüzü (Template Method ile)."""

    def __init__(self) -> None:
        self._data: AppData | None = None
        self._committed: dict[str, Any] | None = None
        self.warnings: list[str] = []

    # ------------------------------------------------------------------
    # Ortak davranış
    # ------------------------------------------------------------------
    def get_data(self) -> AppData:
        """Bellekteki veriyi verir; ilk çağrıda kaynaktan yükler."""
        if self._data is None:
            self._data = self._load()
            self._committed = self._data.to_dict()
        return self._data

    def refresh(self) -> bool:
        """Kaynak dışarıda değiştiyse veriyi yeniden yükler; yüklendiyse ``True`` döner.

        Arayüz bunu her çalıştırmanın başında çağırır. Paylaşılan bir kaynağı
        olmayan repository'lerde yapılacak bir şey yoktur.
        """
        return False

    def _rollback(self) -> None:
        """Belleği son kaydedilen hâline döndürür."""
        self._data = AppData.from_dict(self._committed) if self._committed is not None else None

    def save(self) -> None:
        """Bellekteki veriyi doğrulayıp kalıcı olarak kaydeder.

        Hata olursa bellekteki değişiklik geri alınır.

        Raises:
            ValidationError: Veri tutarsızsa (hiçbir şey yazılmaz).
            StorageError: Yazma başarısız olursa.
        """
        data = self.get_data()
        self._save_or_rollback(data)

    def _save_or_rollback(self, data: AppData) -> None:
        try:
            validate_app_data(data)
            self._write(data)
        except Exception:
            self._rollback()
            raise
        self._committed = data.to_dict()

    def replace_data(self, data: AppData) -> None:
        """Bütün veriyi yenisiyle değiştirip kaydeder (geri yükleme, demo verisi).

        Yeni veri önce doğrulanır; geçersizse mevcut veriye dokunulmaz.
        """
        self.get_data()
        validate_app_data(data)
        self._data = data
        self._save_or_rollback(data)

    def reload(self) -> AppData:
        """Bellekteki veriyi atıp kaynaktan yeniden yükler."""
        self._data = None
        return self.get_data()

    # ------------------------------------------------------------------
    # Alt sınıfların gerçekleştireceği adımlar
    # ------------------------------------------------------------------
    @abstractmethod
    def _load(self) -> AppData:
        """Veriyi kaynaktan okur."""

    @abstractmethod
    def _write(self, data: AppData) -> None:
        """Veriyi kaynağa yazar."""

    @abstractmethod
    def load_cpi(self) -> CpiData:
        """TÜFE verisini okur."""

    @abstractmethod
    def save_cpi(self, cpi: CpiData) -> None:
        """TÜFE verisini yazar."""

    # ------------------------------------------------------------------
    # Yedekleme (yedeği olmayan repository'ler için varsayılanlar)
    # ------------------------------------------------------------------
    def create_backup(self) -> BackupInfo | None:
        """Mevcut verinin yedeğini alır; desteklenmiyorsa ``None`` döner."""
        return None

    def list_backups(self) -> list[BackupInfo]:
        """Yedekleri en yeniden en eskiye sıralı verir."""
        return []

    def restore_backup(self, name: str) -> AppData:
        """Verilen yedeği geri yükler."""
        raise StorageError("Bu depolama türü yedeklemeyi desteklemiyor.")
