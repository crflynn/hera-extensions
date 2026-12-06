"""Application logging settings."""

from pydantic_settings import BaseSettings

from ._base import settings_config


class LoggingSettings(BaseSettings):
    """Logging settings read from ``LOG_*`` environment variables."""

    model_config = settings_config("LOG_")

    level: str = "INFO"
    format: str = "%(asctime)s %(levelname)s %(name)s: %(message)s"
