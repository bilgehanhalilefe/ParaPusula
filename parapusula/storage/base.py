"""Repository arayüzü.

Repository deseni: servisler verinin nerede saklandığını (JSON dosyası,
bellek, ileride SQLite) bilmez; yalnızca bu soyut sınıfın sunduğu
işlemleri kullanır. Somut sınıf servislerin constructor'ına verilir
(Dependency Injection); böylece testlerde bellek içi repository kullanılır.

Veri bir kez yüklenip bellekte tutulur. Servisler bellekteki ``AppData``
nesnesini değiştirir ve ardından ``save()`` çağırır.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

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
        self.warnings: list[str] = []

    # ------------------------------------------------------------------
    # Ortak davranış
    # ------------------------------------------------------------------
    def get_data(self) -> AppData:
        """Bellekteki veriyi verir; ilk çağrıda kaynaktan yükler."""
        if self._data is None:
            self._data = self._load()
        return self._data

    def save(self) -> None:
        """Bellekteki veriyi doğrulayıp kalıcı olarak kaydeder.

        Raises:
            ValidationError: Veri tutarsızsa (hiçbir şey yazılmaz).
            StorageError: Yazma başarısız olursa.
        """
        data = self.get_data()
        validate_app_data(data)
        self._write(data)

    def replace_data(self, data: AppData) -> None:
        """Bütün veriyi yenisiyle değiştirip kaydeder (geri yükleme, demo verisi).

        Yeni veri önce doğrulanır; geçersizse mevcut veriye dokunulmaz.
        """
        validate_app_data(data)
        self._data = data
        self._write(data)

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
