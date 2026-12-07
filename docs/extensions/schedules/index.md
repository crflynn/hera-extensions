# Schedules

`hera_extensions.schedules` provides reusable cron schedule constants and validated string types.

```python
from hera_extensions.schedules import CronStr, Every, NEVER

weekday_morning = CronStr("0 9 * * MON-FRI")
repeat_hourly = Every("1h")
manual_only = NEVER
```

Use these values in Hera schedule fields.

The [Schedules API reference](api/schedules.md) documents the accepted syntax and validation rules.
