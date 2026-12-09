"""Python implementation of robfig/cron schedule validation."""

from __future__ import annotations

import re
from zoneinfo import ZoneInfo
from zoneinfo import ZoneInfoNotFoundError

from hera_extensions.schedules.constants import ANNUALLY
from hera_extensions.schedules.constants import DAILY
from hera_extensions.schedules.constants import HOURLY
from hera_extensions.schedules.constants import MIDNIGHT
from hera_extensions.schedules.constants import MONTHLY
from hera_extensions.schedules.constants import WEEKLY
from hera_extensions.schedules.constants import YEARLY

_DURATION_PART = re.compile(r"([0-9]*)(?:\.([0-9]*))?(ns|us|µs|ms|s|m|h)")
_DURATION_UNITS_NS = {
    "ns": 1,
    "us": 1_000,
    "µs": 1_000,
    "ms": 1_000_000,
    "s": 1_000_000_000,
    "m": 60_000_000_000,
    "h": 3_600_000_000_000,
}
_MAX_DURATION_NS = 2**63 - 1
_MAX_DURATION_DIGITS = len(str(_MAX_DURATION_NS))


def _fraction_ns(digits: str, unit: int) -> int:
    # Go's time.ParseDuration bounds the fraction numerator, then scales it in float64.
    numerator = 0
    scale = 1.0
    for digit in digits:
        next_numerator = numerator * 10 + ord(digit) - ord("0")
        if next_numerator > _MAX_DURATION_NS + 1:
            break
        numerator = next_numerator
        scale *= 10
    return int(numerator * (unit / scale))


class Every(str):
    """An Argo cron interval descriptor built from a positive duration."""

    def __new__(cls, duration: str) -> Every:
        if not isinstance(duration, str):
            raise TypeError("duration must be a string")

        position = int(duration.startswith("+"))
        total_ns = 0
        while match := _DURATION_PART.match(duration, position):
            whole, fraction, suffix = match.groups()
            if not whole and not fraction:
                break
            whole = whole.lstrip("0")
            if len(whole) > _MAX_DURATION_DIGITS:
                break
            unit = _DURATION_UNITS_NS[suffix]
            total_ns += int(whole or "0") * unit
            if fraction:
                total_ns += _fraction_ns(fraction, unit)
            if total_ns > _MAX_DURATION_NS:
                break
            position = match.end()

        if position != len(duration) or total_ns == 0:
            raise ValueError("duration must be a positive Go-style duration")

        return super().__new__(cls, f"@every {duration}")

    def __copy__(self) -> Every:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> Every:
        memo[id(self)] = self
        return self


class CronStr(str):
    """A cron schedule string validated by the Python robfig/cron parser implementation."""

    def __new__(cls, schedule: str) -> CronStr:
        if not isinstance(schedule, str):
            raise TypeError("schedule must be a string")

        _validate_cron_schedule(schedule)
        return super().__new__(cls, schedule)

    def __copy__(self) -> CronStr:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> CronStr:
        memo[id(self)] = self
        return self


_MONTH_NAMES = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_WEEKDAY_NAMES = {
    "sun": 0,
    "mon": 1,
    "tue": 2,
    "wed": 3,
    "thu": 4,
    "fri": 5,
    "sat": 6,
}
_CRON_FIELDS = (
    (0, 59, {}),
    (0, 23, {}),
    (1, 31, {}),
    (1, 12, _MONTH_NAMES),
    (0, 6, _WEEKDAY_NAMES),
)
_CRON_DESCRIPTORS = {
    ANNUALLY,
    DAILY,
    HOURLY,
    MIDNIGHT,
    MONTHLY,
    WEEKLY,
    YEARLY,
}


def _validate_cron_schedule(schedule: str) -> None:
    if schedule.startswith("TZ=") or schedule.startswith("CRON_TZ="):
        timezone, separator, schedule = schedule.partition(" ")
        if not separator:
            raise ValueError("cron timezone prefix must be followed by a schedule")
        timezone_name = timezone.split("=", 1)[1]
        try:
            if timezone_name != "Local":
                ZoneInfo(timezone_name)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError(f"invalid cron timezone: {timezone_name}") from error
        schedule = schedule.strip()

    if schedule in _CRON_DESCRIPTORS:
        return
    if schedule.startswith("@every "):
        Every(schedule.removeprefix("@every "))
        return

    fields = schedule.split()
    if len(fields) != len(_CRON_FIELDS):
        raise ValueError("cron schedule must contain five fields")
    for field, (minimum, maximum, names) in zip(fields, _CRON_FIELDS, strict=True):
        _validate_cron_field(field, minimum, maximum, names)


def _validate_cron_field(field: str, minimum: int, maximum: int, names: dict[str, int]) -> None:
    for item in field.split(","):
        if not item:
            raise ValueError("cron field contains an empty item")

        range_and_step = item.split("/")
        if len(range_and_step) > 2:
            raise ValueError(f"invalid cron field item: {item}")
        base = range_and_step[0]
        endpoints = base.split("-")
        if len(endpoints) > 2:
            raise ValueError(f"invalid cron range: {base}")

        if endpoints[0] in {"*", "?"}:
            if len(endpoints) != 1:
                raise ValueError(f"invalid cron range: {base}")
            start, end = minimum, maximum
        else:
            start = _parse_cron_number(endpoints[0], names)
            if len(endpoints) == 2:
                end = _parse_cron_number(endpoints[1], names)
            else:
                end = maximum if len(range_and_step) == 2 else start

        if len(range_and_step) == 2:
            step = _parse_cron_number(range_and_step[1], {})
            if step == 0:
                raise ValueError("cron step must be greater than zero")

        if start < minimum or end > maximum or start > end:
            raise ValueError(f"cron field item is outside the range {minimum}-{maximum}: {item}")


def _parse_cron_number(value: str, names: dict[str, int]) -> int:
    name = names.get(value.lower())
    if name is not None:
        return name
    if not re.fullmatch(r"\+?[0-9]+", value):
        raise ValueError(f"invalid cron field value: {value}")
    number = int(value)
    if number > 2**63 - 1:
        raise ValueError(f"invalid cron field value: {value}")
    return number


__all__ = ["CronStr", "Every"]
