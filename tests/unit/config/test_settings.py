import pytest
from pydantic import ValidationError

from hera_local_runner.config.logging import LoggingSettings
from hera_local_runner.config.opentelemetry import OpenTelemetrySettings
from hera_local_runner.config.settings import Settings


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


def test_component_settings_use_defaults():
    settings = Settings()

    assert settings.logging.level == "INFO"
    assert settings.opentelemetry.enabled is False
    assert settings.opentelemetry.service_name == "hera-local-runner"
    assert settings.opentelemetry.traces_sample_rate == 1.0


def test_empty_environment_values_use_defaults(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "")

    assert LoggingSettings().level == "INFO"
    assert OpenTelemetrySettings().service_name == "hera-local-runner"


@pytest.mark.parametrize("sample_rate", [-0.1, 1.1])
def test_trace_sample_rate_must_be_between_zero_and_one(sample_rate):
    with pytest.raises(ValidationError):
        OpenTelemetrySettings(traces_sample_rate=sample_rate)


def test_optional_service_attributes_reject_empty_strings():
    with pytest.raises(ValidationError):
        OpenTelemetrySettings(service_namespace="")
