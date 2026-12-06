import logging

from hera_local_runner.config import settings as application_settings
from hera_local_runner.config.settings import Settings
from hera_local_runner.logging.config import configure_logging


def test_component_settings_load_environment(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("LOG_FORMAT", "%(levelname)s: %(message)s")
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "test-service")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector:4318/v1/traces")

    settings = Settings()

    assert settings.logging.level == "DEBUG"
    assert settings.logging.format == "%(levelname)s: %(message)s"
    assert settings.opentelemetry.enabled is True
    assert settings.opentelemetry.service_name == "test-service"
    assert settings.opentelemetry.exporter_otlp_endpoint == "http://collector:4318/v1/traces"


def test_configure_logging_uses_logging_settings(monkeypatch):
    configured = {}
    monkeypatch.setattr(application_settings.logging, "level", "DEBUG")
    monkeypatch.setattr(logging, "basicConfig", lambda **kwargs: configured.update(kwargs))

    configure_logging()

    assert configured["level"] == logging.DEBUG
    assert configured["format"] == application_settings.logging.format
