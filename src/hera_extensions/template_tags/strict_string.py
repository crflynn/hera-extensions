"""Strings that reject rendering with unfilled format fields."""

from __future__ import annotations

from string import Formatter


def _check_unformatted(value: str) -> None:
    if any(field_name is not None for _, field_name, _, _ in Formatter().parse(value)):
        raise ValueError(f"Unformatted template string rendered directly: {str.__repr__(value)}")


class StrictTemplate(str):
    """A string that rejects rendering while format fields remain."""

    def __str__(self) -> str:
        _check_unformatted(self)
        return str.__str__(self)

    def __format__(self, format_spec: str) -> str:
        _check_unformatted(self)
        return str.__format__(self, format_spec)

    def format(self, *args: object, **kwargs: object) -> StrictTemplate:
        if not any(field_name is not None for _, field_name, _, _ in Formatter().parse(self)):
            return StrictTemplate(str.__str__(self))
        return StrictTemplate(str.format(self, *args, **kwargs))


__all__ = ["StrictTemplate"]
