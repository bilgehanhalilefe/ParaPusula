"""Bellek içi repository: testler ve herkese açık deneme modu için.

Gerçek dosyaya dokunmaz. Kaydedilen veri JSON sözlüğü olarak saklanır;
böylece testler "kaydedildikten sonra ne yazıldı" sorusunu da sınayabilir.
Herkese açık deneme modunda her ziyaretçi kendi örneğini alır; veri yalnızca
o tarayıcı oturumu boyunca yaşar.
"""

import copy
from typing import Any

from parapusula.app_data import AppData, CpiData
from parapusula.defaults import default_app_data
from parapusula.storage.base import Repository


class MemoryRepository(Repository):
    """Veriyi yalnızca bellekte tutan repository.

    Args:
        data: Başlangıç verisi; verilmezse varsayılan kategorilerle boş veri.
        cpi: Başlangıç TÜFE verisi.
    """

    def __init__(self, data: AppData | None = None, cpi: CpiData | None = None) -> None:
        super().__init__()
        self._initial = data
        self._cpi = cpi or CpiData(source="Test", is_sample=False, values={})
        self.saved_snapshot: dict[str, Any] | None = None
        self.save_count = 0

    def _load(self) -> AppData:
        return self._initial if self._initial is not None else default_app_data()

    def _write(self, data: AppData) -> None:
        self.saved_snapshot = copy.deepcopy(data.to_dict())
        self.save_count += 1

    def load_cpi(self) -> CpiData:
        """Bellekteki TÜFE verisini verir."""
        return self._cpi

    def save_cpi(self, cpi: CpiData) -> None:
        """TÜFE verisini bellekte saklar."""
        self._cpi = cpi
