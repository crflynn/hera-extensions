# Schedules API

`CronStr` uses this extension's Python implementation of [`robfig/cron` v3's standard parser](https://github.com/robfig/cron/blob/v3.0.1/parser.go), which Argo uses for cron schedules.
It validates five-field expressions with numeric fields, ranges, lists, steps, month and weekday names, and `TZ=` or `CRON_TZ=` prefixes.

The supported descriptors are `@yearly`, `@annually`, `@monthly`, `@weekly`, `@daily`, `@midnight`, and `@hourly`.
`@reboot` is not supported.

`Every` builds an `@every` descriptor from a positive Go-style duration.
For example, `Every("1h30m")` returns the string `@every 1h30m`.
Each component becomes a whole number of nanoseconds before the components are added.
The validator rejects a duration that converts to zero or exceeds Go's signed duration limit.

`NEVER` is the impossible schedule `0 0 31 2 *`.

```python
from hera_extensions.schedules import CronStr, Every, NEVER

schedules = [CronStr("0 9 * * MON-FRI"), Every("1h30m"), NEVER]
```

Invalid inputs raise `ValueError`; non-string values raise `TypeError`.
`CronStr` values remain string subclasses; `CronWorkflowTemplate` converts them to plain strings before YAML serialization.

::: hera_extensions.schedules.constants
::: hera_extensions.schedules.cron
