"""logging_setup testleri."""

import logging
from pathlib import Path

from parapusula.logging_setup import setup_logging


def test_setup_logging_is_idempotent(tmp_path: Path) -> None:
    logger = logging.getLogger("parapusula")
    before = list(logger.handlers)
    try:
        for handler in before:
            logger.removeHandler(handler)
        path = setup_logging(tmp_path)
        setup_logging(tmp_path)
        assert path == tmp_path / "app.log"
        assert len(logger.handlers) == 1
        logging.getLogger("parapusula.test").info("Türkçe günlük satırı")
        logger.handlers[0].flush()
        assert "Türkçe günlük satırı" in path.read_text(encoding="utf-8")
    finally:
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)
        for handler in before:
            logger.addHandler(handler)
