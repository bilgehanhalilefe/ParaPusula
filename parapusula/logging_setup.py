"""Günlük (log) kaydı ayarları.

Kayıtlar ``logs/app.log`` dosyasına ``RotatingFileHandler`` ile yazılır: dosya
belirli bir boyuta ulaşınca yenisine geçilir, eski dosyalardan yalnızca birkaçı
saklanır. Böylece günlük dosyası sınırsız büyümez.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from parapusula.config import LOG_BACKUP_COUNT, LOG_DIR, LOG_FILE_NAME, LOG_MAX_BYTES

_HANDLER_NAME = "parapusula_file_handler"


def setup_logging(log_dir: Path = LOG_DIR, level: int = logging.INFO) -> Path:
    """Uygulama günlüğünü yapılandırır.

    Fonksiyon birden çok kez çağrılsa da (Streamlit her etkileşimde betiği
    yeniden çalıştırır) aynı dosyaya ikinci bir handler eklemez.

    Args:
        log_dir: Günlük dosyasının yazılacağı klasör.
        level: Kayıt düzeyi.

    Returns:
        Günlük dosyasının yolu.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / LOG_FILE_NAME
    logger = logging.getLogger("parapusula")
    logger.setLevel(level)

    for handler in logger.handlers:
        if handler.get_name() == _HANDLER_NAME:
            return log_path

    handler = RotatingFileHandler(
        log_path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8"
    )
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    )
    logger.addHandler(handler)
    return log_path
