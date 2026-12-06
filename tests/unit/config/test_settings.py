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
