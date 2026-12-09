# Schedules PRD

## Summary

The published `hera_extensions.schedules` extension provides reusable named cron values and string types that validate schedule strings when constructed. Users can supply these values to Hera schedule fields. This document records the current product contract; it does not propose additional scheduling behavior.

## Problem and evidence

Hera workflow authors need schedule values in accepted syntax and a way to reject malformed values during Python construction rather than passing them onward unchecked. The extension overview shows named values and `CronStr`/`Every` examples; its API reference defines validation and serialization behavior, and the unit tests exercise representative accepted and rejected inputs.

No user research, usage data, or evidence about the frequency or impact of invalid schedules is available in the reviewed repository sources.

## Users and use cases

- **Hera workflow author:** choose a named schedule or construct a cron schedule value for a Hera schedule field.
- **Python caller:** construct and validate a cron expression or recurring interval before using it in workflow configuration.

## Goals and non-goals

**Goals**

- Expose reusable named schedule strings and validated string-subclass constructors.
- Reject invalid schedule input at construction with `ValueError`; reject non-string input with `TypeError`.
- Preserve compatibility with Hera schedule fields and their YAML serialization.

**Non-goals**

- Schedule submission, execution, triggering, or monitoring.
- Guaranteeing that a schedule will run at a desired real-world time beyond syntax and timezone validation.
- Cron features outside the published parser contract, including `@reboot`.

## Success metrics

No baselines, targets, or product usage metrics are available. The repository provides unit tests of representative accepted and rejected values, but test coverage is not a measure of user adoption or reliability in production. Establishing user research, usage instrumentation, and metric targets remains an open product decision.

## Requirements

- **REQ-01:** The public package exposes `CronStr`, `Every`, `NEVER`, and named constants `ANNUALLY`, `YEARLY`, `MONTHLY`, `WEEKLY`, `DAILY`, `MIDNIGHT`, and `HOURLY`.
- **REQ-02:** `CronStr(value)` accepts five-field cron expressions using numeric fields, ranges, lists, and steps; month and weekday names; valid `TZ=`/`CRON_TZ=` prefixes; the documented descriptors `@yearly`, `@annually`, `@monthly`, `@weekly`, `@daily`, `@midnight`, `@hourly`; and positive `@every` intervals. It rejects unsupported descriptors such as `@reboot` and invalid syntax/timezones.
- **REQ-03:** `Every(duration)` accepts a positive Go-style duration and returns the string `@every ` followed by the supplied duration. The documented supported units are ns, us/µs, ms, s, m, and h. Zero, negative, malformed, or out-of-range durations are invalid.
- **REQ-04:** `CronStr` and `Every` remain string subclasses. `CronWorkflowTemplate` converts `CronStr` values to plain strings before YAML serialization.
- **REQ-05:** `NEVER` is the impossible cron expression `0 0 31 2 *`; the other named constants equal their corresponding documented descriptors.

## User behavior

A caller imports a named constant or constructs `CronStr("0 9 * * MON-FRI")` / `Every("1h30m")`, then passes the value to a Hera schedule field. Valid construction returns a string-compatible value. Invalid strings raise `ValueError`; passing a non-string raises `TypeError`. The extension validates syntax but does not submit or execute schedules.

## Assumptions and open decisions

- The current API and implementation define the contract; no separate user-research findings were found.
- The repository does not establish a user population, adoption baseline, reliability baseline, or success targets. Whether to collect these and what targets to use are open decisions.
- The parser is described as a Python implementation of `robfig/cron` v3's standard parser. This contract does not claim independent equivalence testing against every upstream parser case.

## Acceptance criteria

- Given a valid five-field expression, supported descriptor, or positive interval, construction returns a string-compatible value that preserves the expected schedule text.
- Given `@reboot`, an invalid field/range, an invalid timezone, or a non-positive/malformed `@every` duration, construction rejects the input with `ValueError`.
- Given a non-string schedule or duration, construction rejects it with `TypeError`.
- Given a supported named constant, its exported string value matches the documented schedule; `NEVER` equals `0 0 31 2 *`.
- Given a `CronStr` in a `CronWorkflowTemplate`, YAML serialization uses a plain string.

## References

- [Schedules overview](../extensions/schedules/index.md)
- [Schedules API reference](../extensions/schedules/api/schedules.md)
- [Schedule implementation](../../src/hera_extensions/schedules/cron.py)
- [Named schedule constants](../../src/hera_extensions/schedules/constants.py)
- [Schedule unit tests](../../tests/unit/schedules/test_schedules.py)
