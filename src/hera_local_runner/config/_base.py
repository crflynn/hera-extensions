"""Shared environment-file behavior for component settings."""

from pydantic_settings import SettingsConfigDict


def settings_config(env_prefix: str) -> SettingsConfigDict:
    """Build settings config using the project-root dotenv convention."""
    return SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        env_prefix=env_prefix,
        extra="ignore",
    )
