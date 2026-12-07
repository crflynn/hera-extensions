"""Project-wide logging helpers and settings."""

import logging as _logging

from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict


class LoggingSettings(BaseSettings):
    """Logging settings read from ``LOG_*`` environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        env_prefix="LOG_",
        extra="ignore",
    )

    level: str = "INFO"
    format: str = "%(asctime)s %(levelname)s %(name)s: %(message)s"


settings = LoggingSettings()
logger = _logging.getLogger("hera_extensions")


def configure_logging(level: int | None = None) -> None:
    """Configure the root logger from settings or an explicit numeric level."""
    if level is None:
        level = getattr(_logging, settings.level.upper(), None)
        if not isinstance(level, int):
            raise ValueError(f"Invalid log level: {settings.level}")
    _logging.basicConfig(level=level, format=settings.format)


__all__ = ["LoggingSettings", "configure_logging", "logger", "settings"]
