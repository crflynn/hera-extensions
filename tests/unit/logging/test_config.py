import logging

import pytest

from hera_extensions.logging import configure_logging
from hera_extensions.logging import logger
from hera_extensions.logging import settings


def test_configure_logging_uses_logging_settings(monkeypatch):
    configured = {}
    monkeypatch.setattr(settings, "level", "DEBUG")
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: configured.update(kwargs))

    configure_logging()

    assert configured["level"] == logging.DEBUG
    assert configured["format"] == settings.format


def test_configure_logging_uses_explicit_level(monkeypatch):
    configured = {}
    monkeypatch.setattr(settings, "level", "invalid")
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: configured.update(kwargs))

    configure_logging(level=logging.WARNING)

    assert configured["level"] == logging.WARNING
    assert configured["format"] == settings.format


def test_configure_logging_rejects_invalid_configured_level(monkeypatch):
    monkeypatch.setattr(settings, "level", "INVALID")

    with pytest.raises(ValueError, match="Invalid log level: INVALID"):
        configure_logging()


def test_package_logger_emits_with_package_name(caplog):
    configure_logging()
    with caplog.at_level(logging.INFO):
        logger.info("project logger is ready")

    assert (
        "hera_extensions",
        logging.INFO,
        "project logger is ready",
    ) in caplog.record_tuples
