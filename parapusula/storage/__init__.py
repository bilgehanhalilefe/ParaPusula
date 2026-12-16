"""Veri saklama katmanı (Repository deseni).

Servisler verinin nerede ve nasıl saklandığını bilmez; yalnızca
``Repository`` arayüzünü kullanır. Uygulama ``JsonRepository`` ile, testler
``MemoryRepository`` ile çalışır.
"""

from parapusula.storage.base import BackupInfo, Repository
from parapusula.storage.json_repository import JsonRepository
from parapusula.storage.memory_repository import MemoryRepository

__all__ = ["BackupInfo", "JsonRepository", "MemoryRepository", "Repository"]
