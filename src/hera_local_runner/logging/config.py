"""Project-wide logging configuration."""

import logging

from hera_local_runner.config import settings


def configure_logging(level: int | None = None) -> None:
    """Configure the root logger from settings or an explicit numeric level."""
    if level is None:
        level = getattr(logging, settings.logging.level.upper(), None)
        if not isinstance(level, int):
            raise ValueError(f"Invalid log level: {settings.logging.level}")
    logging.basicConfig(level=level, format=settings.logging.format)


__all__ = ["configure_logging"]
