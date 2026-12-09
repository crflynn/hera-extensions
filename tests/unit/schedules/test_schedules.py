import pytest

from hera_extensions.schedules import ANNUALLY
from hera_extensions.schedules import DAILY
from hera_extensions.schedules import HOURLY
from hera_extensions.schedules import MIDNIGHT
from hera_extensions.schedules import MONTHLY
from hera_extensions.schedules import NEVER
from hera_extensions.schedules import WEEKLY
from hera_extensions.schedules import YEARLY
from hera_extensions.schedules import CronStr
from hera_extensions.schedules import Every


def test_named_schedule_values():
    assert (
        ANNUALLY,
        DAILY,
        HOURLY,
        MIDNIGHT,
        MONTHLY,
        NEVER,
        WEEKLY,
        YEARLY,
    ) == (
        "@annually",
        "@daily",
        "@hourly",
        "@midnight",
        "@monthly",
        "0 0 31 2 *",
        "@weekly",
        "@yearly",
    )


def test_every_builds_a_string_descriptor():
    schedule = Every("1h30m")

    assert isinstance(schedule, str)
    assert schedule == "@every 1h30m"


@pytest.mark.parametrize(
    "duration",
    [
        "+30s",
        ".000001ms",
        "0.99999999999999999999ns",
        "9223372036854775807.5ns",
        "9223372036854775806ns0.9ns1.9ns",
        "2562047h47m16.8547758079s",
    ],
)
def test_every_accepts_positive_go_duration(duration):
    assert Every(duration) == f"@every {duration}"


@pytest.mark.parametrize(
    "duration",
    [
        "",
        "0s",
        "0.5ns",
        "0.6ns0.6ns",
        "-1m",
        "5d",
        "1hour",
        "1h ",
        ".s",
        "9223372036854775807ns1ns",
        "2562047h47m16.854775808s",
    ],
)
def test_every_rejects_invalid_duration(duration):
    with pytest.raises(ValueError, match="positive Go-style duration"):
        Every(duration)


@pytest.mark.parametrize(
    "schedule",
    [
        "*/5 * * * *",
        "0 9 * * MON-FRI",
        "0 0 1 JAN *",
        "TZ=UTC 0 0 * * *",
        "0 0 31 2 *",
        "@annually",
        "@daily",
        "@hourly",
        "@midnight",
        "@monthly",
        "@weekly",
        "@yearly",
        "@every 1h30m",
        "@every 9223372036854775807.5ns",
    ],
)
def test_cron_str_accepts_standard_cron_schedules(schedule):
    cron_str = CronStr(schedule)

    assert isinstance(cron_str, str)
    assert cron_str == schedule


@pytest.mark.parametrize(
    "schedule",
    [
        "@reboot",
        "@every 0s",
        "@every 0.6ns0.6ns",
        "0 0 31 2 * *",
        "60 * * * *",
        "0 0 * * 7",
        "1-5-7 * * * *",
        "*/0 * * * *",
        "TZ=Not/AZone 0 0 * * *",
    ],
)
def test_cron_str_rejects_invalid_schedules(schedule):
    with pytest.raises(ValueError):
        CronStr(schedule)
