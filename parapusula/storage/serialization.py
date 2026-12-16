"""Uygulama verisini JSON metnine çeviren ve JSON metninden okuyan ortak fonksiyonlar.

Hem ``JsonRepository`` hem de Ayarlar sayfasındaki "JSON indir / geri yükle"
özelliği bu fonksiyonları kullanır; böylece doğrulama tek yerde yapılır.
"""

import json
from typing import Any

from parapusula.app_data import AppData
from parapusula.exceptions import StorageError
from parapusula.storage.migrations import migrate
from parapusula.validation import validate_app_data


def dump_json(payload: dict[str, Any]) -> str:
    """Sözlüğü okunaklı ve Türkçe karakterleri koruyan JSON metnine çevirir."""
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def serialize_app_data(data: AppData) -> str:
    """Uygulama verisini JSON metnine çevirir."""
    return dump_json(data.to_dict())


def parse_app_data(text: str) -> AppData:
    """JSON metnini okuyup göç zincirinden geçirir, modele çevirir ve doğrular.

    Raises:
        StorageError: JSON sözdizimi bozuksa ya da şema sürümü uyumsuzsa.
        ValidationError: Veri doğrulamadan geçmezse.
    """
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StorageError(
            f"JSON dosyası okunamadı (satır {exc.lineno}, sütun {exc.colno})."
        ) from exc
    data = AppData.from_dict(migrate(raw))
    validate_app_data(data)
    return data
