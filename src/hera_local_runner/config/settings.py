"""Centralized settings for application components."""

from pydantic import BaseModel
from pydantic import Field

from .logging import LoggingSettings
from .opentelemetry import OpenTelemetrySettings


class Settings(BaseModel):
    """Typed settings grouped by component."""

    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    opentelemetry: OpenTelemetrySettings = Field(default_factory=OpenTelemetrySettings)


settings = Settings()

__all__ = ["Settings", "settings"]
