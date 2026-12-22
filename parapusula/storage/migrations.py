"""Şema göç (migration) zinciri.

Veri dosyasındaki ``schema_version`` alanı, dosyanın hangi yapıda yazıldığını
söyler. Uygulamanın yapısı değiştiğinde eski dosyalar bozulmasın diye her
sürümden bir sonrakine geçiren küçük bir fonksiyon yazılır ve ``MIGRATIONS``
sözlüğüne eklenir. ``migrate`` fonksiyonu bu adımları sırayla uygular:
v0 → v1 → v2 → ... → güncel sürüm.

Şimdilik yalnızca v1 vardır; v0 ise ``schema_version`` alanı olmayan ilk
prototip dosyalarını temsil eder.
"""

import copy
import logging
from collections.abc import Callable
from typing import Any

from parapusula.config import SCHEMA_VERSION
from parapusula.exceptions import NewerSchemaError, StorageError

logger = logging.getLogger(__name__)

RawData = dict[str, Any]
Migration = Callable[[RawData], RawData]


def _migrate_v0_to_v1(raw: RawData) -> RawData:
    """``schema_version`` alanı olmayan prototip dosyasını v1 yapısına getirir.

    Eksik listeler ve ayarlar boş/varsayılan değerlerle tamamlanır; mevcut
    veriye dokunulmaz.
    """
    from parapusula.defaults import default_categories

    upgraded = dict(raw)
    upgraded.setdefault("settings", {})
    if not upgraded.get("categories"):
        upgraded["categories"] = [category.to_dict() for category in default_categories()]
    for key in ("transactions", "recurring_rules", "goals", "categorization_rules"):
        upgraded.setdefault(key, [])
    upgraded.setdefault("budgets", {})
    upgraded["schema_version"] = 1
    return upgraded


MIGRATIONS: dict[int, Migration] = {0: _migrate_v0_to_v1}


def migrate(
    raw: RawData,
    target_version: int = SCHEMA_VERSION,
    migrations: dict[int, Migration] | None = None,
) -> RawData:
    """Ham JSON verisini hedef şema sürümüne kadar adım adım yükseltir.

    Args:
        raw: Dosyadan okunan ham sözlük.
        target_version: Ulaşılacak sürüm (varsayılan: uygulamanın sürümü).
        migrations: Sürüm → göç fonksiyonu sözlüğü (testlerde değiştirilebilir).

    Returns:
        Yükseltilmiş yeni sözlük (girdi değiştirilmez).

    Raises:
        StorageError: Dosya daha yeni bir sürümle yazılmışsa ya da zincirde
            eksik bir adım varsa.
    """
    chain = MIGRATIONS if migrations is None else migrations
    if not isinstance(raw, dict):
        raise StorageError("Veri dosyasının yapısı hatalı (JSON nesnesi bekleniyor).")
    data = copy.deepcopy(raw)
    version = data.get("schema_version", 0)
    if not isinstance(version, int) or version < 0:
        raise StorageError("Veri dosyasındaki şema sürümü geçersiz.")
    if version > target_version:
        raise NewerSchemaError(
            f"Veri dosyası daha yeni bir sürümle (v{version}) yazılmış; "
            "lütfen uygulamayı güncelleyin."
        )
    while version < target_version:
        step = chain.get(version)
        if step is None:
            raise StorageError(f"v{version} sürümünden yükseltme adımı bulunamadı.")
        data = step(data)
        new_version = data.get("schema_version")
        if new_version != version + 1:
            raise StorageError(f"v{version} göç adımı sürüm numarasını doğru güncellemedi.")
        logger.info("Veri şeması v%s → v%s yükseltildi.", version, new_version)
        version = new_version
    return data
