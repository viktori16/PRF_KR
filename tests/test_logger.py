import logging

from prf.logger import setup_logging


def test_setup_logging_creates_file(tmp_path):
    logger = logging.getLogger("prf")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    configured = setup_logging(tmp_path)
    configured.info("тест")
    for handler in configured.handlers:
        handler.flush()
    assert (tmp_path / "app.log").exists()
    assert "тест" in (tmp_path / "app.log").read_text(encoding="utf-8")
    for handler in list(configured.handlers):
        handler.close()
        configured.removeHandler(handler)
