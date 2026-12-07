from hera_extensions.logging import LoggingSettings


def test_logging_settings_load_environment(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("LOG_FORMAT", "%(levelname)s: %(message)s")

    settings = LoggingSettings()

    assert settings.level == "DEBUG"
    assert settings.format == "%(levelname)s: %(message)s"


def test_logging_settings_use_defaults():
    settings = LoggingSettings()

    assert settings.level == "INFO"
    assert settings.format == "%(asctime)s %(levelname)s %(name)s: %(message)s"


def test_empty_environment_values_use_defaults(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "")

    assert LoggingSettings().level == "INFO"
