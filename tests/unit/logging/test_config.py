import logging

import pytest

from hera_local_runner.config import settings as application_settings
from hera_local_runner.logging import logger
from hera_local_runner.logging.config import configure_logging


def test_configure_logging_uses_logging_settings(monkeypatch):
    configured = {}
    monkeypatch.setattr(application_settings.logging, "level", "DEBUG")
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: configured.update(kwargs))

    configure_logging()

    assert configured["level"] == logging.DEBUG
    assert configured["format"] == application_settings.logging.format


def test_configure_logging_uses_explicit_level(monkeypatch):
    configured = {}
    monkeypatch.setattr(application_settings.logging, "level", "invalid")
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: configured.update(kwargs))

    configure_logging(level=logging.WARNING)

    assert configured["level"] == logging.WARNING
    assert configured["format"] == application_settings.logging.format


def test_configure_logging_rejects_invalid_configured_level(monkeypatch):
    monkeypatch.setattr(application_settings.logging, "level", "INVALID")

    with pytest.raises(ValueError, match="Invalid log level: INVALID"):
        configure_logging()


def test_project_logger_emits_with_project_name(caplog):
    configure_logging()
    with caplog.at_level(logging.INFO):
        logger.info("project logger is ready")

    assert (
        "hera_local_runner",
        logging.INFO,
        "project logger is ready",
    ) in caplog.record_tuples
