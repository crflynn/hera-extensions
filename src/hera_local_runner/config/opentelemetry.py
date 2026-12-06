"""OpenTelemetry settings."""

from pydantic import Field
from pydantic_settings import BaseSettings

from ._base import settings_config


class OpenTelemetrySettings(BaseSettings):
    """OpenTelemetry settings read from ``OTEL_*`` environment variables."""

    model_config = settings_config("OTEL_")

    enabled: bool = False
    service_name: str = "hera-local-runner"
    service_namespace: str | None = Field(default=None, min_length=1)
    service_version: str | None = Field(default=None, min_length=1)
    service_instance_id: str | None = Field(default=None, min_length=1)
    deployment_environment_name: str | None = Field(default=None, min_length=1)
    exporter_otlp_endpoint: str = "http://localhost:4318/v1/traces"
    exporter_otlp_logs_endpoint: str = "http://localhost:4318/v1/logs"
    exporter_otlp_metrics_endpoint: str = "http://localhost:4318/v1/metrics"
    traces_sample_rate: float = Field(default=1.0, ge=0.0, le=1.0)
