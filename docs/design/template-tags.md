# TemplateTag PRD

## Summary

`hera_extensions.template_tags.TemplateTag` is a catalog of documented Argo Workflows variable tags, exposed as string-compatible constants. Callers can use fixed tags directly or format parameterized tags with their own identifiers. Formatting errors and unresolved fields are surfaced rather than silently emitting incomplete tags.

## Problem and evidence

Workflow authors need to insert Argo's variable-tag strings into Hera fields without repeatedly transcribing brace-heavy syntax. The catalog groups documented variables by context and exposes fields such as workflow values, step/task outputs, loop items, metrics, and HTTP request/response values. The API and unit tests demonstrate direct string use, formatting, and strict failures; they do not provide evidence about adoption, user pain frequency, or measured outcomes.

References: [TemplateTag overview](../extensions/template-tags/index.md), [API](../extensions/template-tags/api/template-tags.md), [implementation](../../src/hera_extensions/template_tags/enum.py), [strict-string implementation](../../src/hera_extensions/template_tags/strict_string.py), [unit tests](../../tests/unit/test_template_tags.py).

## Users and use cases

- Hera workflow authors selecting a documented Argo variable and inserting it into a string-valued field.
- Authors composing a tag with a workflow-provided name, step/task name, item field, or timestamp format string using `.format(...)`.
- Authors reviewing available tags by context instead of hand-writing raw tag syntax.

## Goals and non-goals

**Goals**

- Provide a discoverable catalog of documented variable tags, including context-specific entries.
- Preserve convenient string compatibility for fixed tags and support explicit formatting of parameterized tags.
- Fail clearly when required format fields are absent or remain unresolved at rendering time.

**Non-goals**

- Validate Argo identifiers, whether a tag is valid in a particular field/template context, or whether the deployed Argo version supports it.
- Parse/evaluate expression tags or validate workflow definitions and Argo interpolation behavior.
- Guarantee interpolation for forms Argo does not support; the overview notes simple tags may fail when whitespace appears inside braces.

## Success metrics

The repository establishes behavior through unit tests, but defines no adoption baseline, target, or product-level outcome metric. Those remain unspecified; this PRD does not introduce numerical targets.

## Requirements

- **REQ-01 — Catalog:** Expose documented Argo variable tags as named, string-compatible `TemplateTag` values, grouped and described by their documented context in the overview.
- **REQ-02 — Direct use:** Fixed tags can be used as strings. Rendering a parameterized tag before formatting raises `ValueError`.
- **REQ-03 — Formatting:** Parameterized tags accept Python `.format(...)` fields (`name`, `stepname`, `taskname`, `fieldname`, or `strftimechar` as applicable) and produce a renderable strict string. Calling `.format()` without a required field raises `KeyError`.
- **REQ-04 — Unresolved fields:** Any remaining format field causes `ValueError` when the strict value is converted to string or formatted for output; formatting a fixed tag without arguments remains valid.
- **REQ-05 — Caller responsibility:** The caller supplies identifiers and format strings and is responsible for tag validity and field/context/version compatibility. The catalog does not validate those concerns.

## User behavior and failure cases

A caller selects a catalog member and either uses a fixed tag or supplies the appropriate formatting key, for example `TemplateTag.STEP_OUTPUT_RESULT.format(stepname="fetch")`. The result is a string-compatible value such as `{{steps.fetch.outputs.result}}`. An omitted required formatting value raises `KeyError`; attempting to render a still-parameterized value raises `ValueError`. Successful formatting only constructs the tag string; Argo's later resolution is outside this extension's contract.

## Assumptions and open decisions

- The catalog follows the documented Argo variable reference linked by the overview; documentation may evolve independently of this package.
- The overview identifies `{{node.taskName}}` as available in Argo v4.2 and later. The package does not perform version detection or gate this member, so users must account for their deployed Argo version. No broader version-compatibility matrix or policy is established.
- No product-level metrics or success targets are present in repository evidence.

## Acceptance criteria

1. A fixed tag can be used as a string and renders to its documented brace-delimited value.
1. A parameterized tag formats with its documented key and renders the expected complete tag.
1. Calling `.format()` without a required key raises `KeyError`.
1. Rendering an unformatted parameterized tag, or a strict string with unresolved fields, raises `ValueError`.
1. Formatting a fixed tag with no arguments remains renderable.
1. The documentation makes clear that tag validity, context suitability, and Argo-version compatibility are caller concerns; it does not imply validation or expression-tag support.
