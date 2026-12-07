# Hera Extensions: local runner PRD

## Status

Phase 0 (the local-runner contract and execution-model spike) is complete; see [Phase 0 closeout](phase-0.md#phase-0-closeout).
Phase 1 implementation is complete based on the [acceptance audit](phase-1.md#phase-1-implementation-closeout), with representative Hera upstream examples now exercised by the integration suite.
The runner supports narrow Phase 2 subsets: DAG Script tasks can compare an earlier task's `outputs.result`, a declared workflow parameter, or a declared DAG input parameter with a literal using `==` or `!=`; `when` conditions on static DAG fan-outs can compare `{{item}}` or `{{item.<field>}}` with a literal using `==` or `!=`; DAG `depends` can express `.Succeeded`/`.Failed`/`.Skipped`/`.Omitted`/`.Errored` conditions joined with `&&`/`||`, parentheses, and `!` before one status term; DAG fan-outs support `.Succeeded` when no item fails or errors, `.AnySucceeded` when at least one item succeeds, `.AllFailed` when every item fails, `.Failed` when at least one item fails and no item errors, and `.Errored` when any item errors; skipped and omitted items do not prevent aggregate `.Succeeded`; static DAG `withItems` and `withParam` can expand non-empty static lists or literal JSON arrays of supported values, with dependent `.Succeeded` conditions using Argo task-group phase; static DAG `withSequence` can expand non-empty ranges with non-negative integer bounds, optional `%d` or `%X` formatting, and a 10,000-item cap; Steps can expand static `withItems` lists that mix supported scalar values and objects with supported scalar fields, mapping object fields to script arguments, literal-JSON Steps `withParam` arrays, and static `withSequence` ranges with non-negative integer bounds, optional `%d` or `%X` formatting, and a 10,000-item cap.
Broader Phase 2 capabilities remain proposals, not commitments.
Actual user-workflow validation remains deferred because no user-owned examples are available; upstream examples do not establish user adoption.
This PRD remains a discovery draft for package-name availability and ownership, user-workflow validation, and success targets.

## Summary

Create a Python package that executes a documented subset of Hera workflows on a developer's machine. It should let users test workflow logic and task wiring without submitting a workflow to Argo or starting Kubernetes. The package must state which workflow features it supports, reject unsupported features clearly, and avoid implying that local results prove Argo equivalence.

The proposed product is a local execution engine, not a local Argo Workflows installation. The project should prioritize a small, reliable subset and expand by explicit feature phases.

## Problem and evidence

Hera primarily constructs and submits workflow specifications for execution by Argo. Argo workflows cover more than Python function calls: they include containerized templates, DAG and Steps control flow, parameter and artifact passing, retries, expressions, fan-out, resource operations, suspension, and cluster integration.

Hera previously had experimental decorator support for running some DAG and Steps functions as Python locally. Hera's current stable documentation marks this decorator feature as historical and unsupported. Documented limitations included incomplete handling of Argo expressions and loops. In November 2025, Hera issue #1492 was closed with the maintainer's comment that using the upstream Argo engine outside Kubernetes was the preferred direction. This leaves a product gap for a supported Python-package experience that runs a useful Hera workflow subset locally.

Evidence:

- [Hera README](https://github.com/argoproj-labs/hera): Hera is a Python SDK for constructing and submitting workflows to Argo; its documented setup requires an Argo server.
- [Hera retired decorator guide](https://hera.readthedocs.io/en/stable/user-guides/retired/decorators/): prior local-run behavior and limitations; feature marked no longer supported.
- [Hera issue #992](https://github.com/argoproj-labs/hera/issues/992): request for a local runner and an example of a user-written DAG executor.
- [Hera issue #1492](https://github.com/argoproj-labs/hera/issues/1492): request for stronger local runtime semantics and project direction at closure.
- [Argo core concepts](https://argo-workflows.readthedocs.io/en/latest/workflow-concepts/): workflow/template model and major template types.
- [Argo field reference](https://argo-workflows.readthedocs.io/en/latest/fields/): broad workflow and template configuration surface.

The Hera compatibility range is `>=7.2.0,<8`; CI checks its lower and upper dependency-resolution boundaries. This is a Hera compatibility policy, not an Argo-version conformance test.

## Users and use cases

- **Hera workflow author:** run a workflow locally to validate task logic, arguments, dependency order, and expected outputs before cluster submission.
- **Application developer:** debug a failed or partially completed supported workflow without waiting for a Kubernetes environment.
- **CI maintainer:** run deterministic workflow checks in CI without provisioning a cluster, while keeping Argo integration tests separate.

Primary journey: author a workflow with Hera, invoke the Python API, provide workflow inputs, observe task execution and outputs, and receive an explicit result or a precise unsupported-feature error.

## Goals and non-goals

### Goals

- Run supported Hera workflows without an Argo server, Kubernetes API, or cluster.
- Support both sequential and dependency-driven orchestration within a declared feature subset.
- Make task inputs, outputs, artifacts, statuses, and failures observable to the caller.
- Make unsupported features and semantic differences explicit before execution where feasible.
- Keep local execution opt-in and prevent accidental workflow submission or cluster mutation.
- Define tests for the declared Hera range and each supported feature. Review changes to documented Argo behavior, but do not claim compatibility with a specific Argo release.

### Non-goals

- Implement the Argo controller, Kubernetes scheduler, workflow API, UI, or persistence layer.
- Provide a CLI in the initial release; the Python API is the supported interface.
- Claim full equivalence with Argo or validate Kubernetes deployment behavior.
- Silently emulate cluster-only operations such as creating Kubernetes resources, using cluster RBAC, or relying on Kubernetes scheduling.
- Replace Hera's existing submission and monitoring APIs.
- Automatically change the workflow definition to make an unsupported workflow appear runnable.

## Success metrics

No baselines or numeric targets have been provided. Validate these measures before setting targets:

- Number and share of target workflows that run locally without edits beyond the local-run invocation.
- Share of supported-feature examples whose local outputs and task outcomes match the documented expected results.
- Rate of unsupported-feature cases reported as explicit errors rather than partial or misleading success.
- Time to run a representative local workflow compared with the team's current cluster-based development loop.

## Requirements

### Core requirements

- **REQ-01 (must):** A caller can invoke a local workflow run with workflow inputs and receive a terminal workflow result.
- **REQ-02 (must):** Running locally does not submit a Workflow, create Kubernetes resources, or call an Argo server unless the user explicitly selects a separately documented integration.
- **REQ-03 (must):** The runner executes only features listed as supported for the installed runner/Hera version. It reports unsupported constructs with the workflow/template location and a useful reason; it must not silently skip them.
- **REQ-04 (must):** The runner exposes workflow and task/template status, outputs, and errors in a documented result/API.
- **REQ-05 (must):** The runner preserves declared task dependencies and the sequential/parallel structure of supported DAG and Steps templates.
- **REQ-06 (must):** A failed task cannot be reported as successful. Workflow-level success/failure reflects the configured behavior of supported tasks and failure policies.
- **REQ-07 (must):** The runner has bounded concurrency and cancellation behavior. The defaults and user controls must be documented.
- **REQ-08 (must):** The runner identifies differences between local execution and Argo execution, including host/container environment differences and unsupported Kubernetes semantics.
- **REQ-09 (should):** Users can select a working directory and inspect or retain task files. Argo artifact handoff is Phase 3.

### Proposed feature phases

The phases are an implementation proposal, not delivery commitments. Each phase expands the declared Hera-compatible feature subset; a feature is not supported until its semantics and acceptance tests are defined. This does not imply Argo-version equivalence.

| Phase | Capability | Candidate scope | Exit condition |
|---|---|---|---|
| 0. Contract and spike | Compatibility and execution model | Select Hera versions and accepted input form (Hera object/spec and/or source entrypoint); identify the Script constructors/source forms that can execute without Argo; prove template validation and local execution without cluster access; publish the first feature matrix and unsupported-feature behavior. | A minimal end-to-end example runs locally; unsupported constructs fail before task execution; the input and Script execution contract is documented. |
| 1. Python task workflows | Basic Hera workflow control flow | DAG and Steps orchestration; only Python Script templates using the Phase 0-validated source/constructor path; entrypoint, scalar parameters, task dependencies, results, task/workflow status, deterministic failure propagation, and bounded scheduling of independent tasks. Parallelism means independent DAG tasks or a declared parallel Steps group; it excludes Argo `withItems`/`withParam` fan-out. | Linear, independent-parallel, and diamond examples pass without an Argo/Kubernetes service; concurrency remains within its configured bound; unsupported script forms and loop constructs fail clearly. |
| 2. Common control semantics | Runtime behavior | `when`/expression forms and `depends` behavior beyond the supported equality/status subsets; `withItems` beyond static string-list Steps fan-out; `withParam` behavior beyond literal arrays and bounded DAG `withParam` from prior task JSON-array results; timeouts, cancellation, workflow.status propagation, and other exit-handler behavior require explicit supported syntax and semantics. | Acceptance fixtures cover success, skip, failure, retry, timeout, cancellation, and loop fan-out; unsupported expression/operator forms fail clearly. |
| 3. Local data and containers | Process and artifact execution | Parameter typing/serialization; files and artifact handoff in a managed local workspace; container/script execution through an explicitly selected local OCI runtime; environment, working directory, mount, output, and cleanup rules. | A user can run a multi-task workflow with local artifacts and containerized tasks; cleanup and retention behavior is verified on success and failure. |
| 4. Extended templates and adapters | Additional Argo/Hera features | Evaluate HTTP, Data, ContainerSet, and other Hera-supported template types one by one. Add local adapters only where their semantics are meaningful and safe. Any external side effect or cluster interaction requires an explicit adapter and opt-in. | Each added template has a feature-specific contract and tests; remaining unsupported features are listed rather than implied to work. |
Phase 1 intentionally starts with Python-backed tasks, not every Argo container template. Its parallel scheduling covers independent DAG tasks and explicit parallel Steps groups, not loop-based fan-out. Running Python on the host differs from running it in the declared image. Phase 3 addresses container execution but still cannot reproduce Kubernetes networking, volumes, identity, scheduling, or policy by default.

### Initial compatibility boundaries

| Argo/Hera feature area | Initial treatment | Notes |
|---|---|---|
| Workflow entrypoint, DAG, Steps | Phase 1 core | Respect dependencies and group ordering; parallel execution of independent tasks must have bounded concurrency. Static Steps `withItems` lists that mix supported scalar values or objects with supported scalar fields, including object-field mapping, literal-JSON `withParam` arrays, and `withSequence` ranges capped at 10,000 items with supported integer formatting, plus non-empty static DAG `withItems` lists, non-empty literal-JSON DAG `withParam` arrays, bounded dynamic DAG `withParam` references to prior task `outputs.result` JSON arrays of at most 10,000 supported values, static DAG `withSequence` ranges of supported values with dependent `.Succeeded` conditions using Argo task-group phase, dynamic DAG `withSequence` ranges with one `count`, `start`, or `end` field from a prior task result, bounded dynamic Steps `withParam` references to prior step `outputs.result` JSON arrays of at most 10,000 supported values, and bounded dynamic Steps `withSequence` ranges with one `count`, `start`, or `end` field from a prior step result are supported Phase 2 subsets; DAG fan-out `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` dependencies are also supported; other Argo loop constructs remain Phase 2. |
| Script templates | Phase 1, constrained | Only source/constructor forms validated in Phase 0. Image, package, environment, and filesystem differences must be visible; other forms are rejected. |
| Container templates | Phase 3 candidate | Require a supported OCI runtime or explicit command execution policy; do not silently run declared image commands on the host. |
| Parameters and results | Phase 1 basic; fuller serialization later | Define type conversion, missing/default values, output capture and Argo variable interpolation limits. |
| `when`, `depends`, expressions, loops | Phase 2, except for the supported subsets | The runner supports DAG task-result, DAG-input, or declared workflow-parameter `when` comparisons using `==` or `!=`, plus Steps `when` comparisons on a prior step result, Steps input, declared workflow parameter, or fan-out item using `==` or `!=`; a non-matching Step is skipped and does not prevent later groups from running; entrypoint DAG and Steps `when` conditions may compare `{{workflow.status}}` with `Running`, while onExit DAG and Steps may compare it with `Succeeded`, `Failed`, or `Error`; DAG and Steps `when` conditions may compare a prior task/step's `.status` with a literal phase using `==` or `!=`, and graph task arguments may interpolate prior task/step status; boolean DAG `continueOn.failed`/`.error` and Steps `continueOn.failed`/`.error` allow dependent tasks/steps to proceed after matching failures/errors while preserving each result phase; DAG fan-out `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` group dependencies use Argo task-group phase semantics, while `.Skipped` and `.Omitted` group conditions are accepted but never match; `.Succeeded`/`.Failed`/`.Skipped`/`.Omitted`/`.Errored` `depends` terms with `!` on one status term, `&&`, `||`, and parentheses; static DAG `withItems` and literal-JSON `withParam` fan-outs over supported values with dependent `.Succeeded` group conditions; bounded dynamic DAG `withParam` over prior task JSON-array results or declared workflow parameters or DAG inputs containing JSON arrays of at most 10,000 supported values, and dynamic DAG `withSequence` bounds with one or two dynamic fields (`count`, `start`, or `end`) from prior task results, declared workflow parameters, or DAG inputs, optionally with a dynamic format from any of those sources, valid `count`/`end` combinations, supported integer formatting, or static bounds with a format from a declared workflow parameter, ancestor task result, or DAG input using supported integer formatting, and at most 10,000 items; bounded dynamic Steps `withParam` over prior step JSON-array results, declared Steps inputs, or declared workflow parameters containing JSON arrays of at most 10,000 supported items and `withSequence` bounds with one or two dynamic fields (`count`, `start`, or `end`) from any combination of prior step results, declared workflow parameters, or declared Steps inputs with valid `count`/`end` combinations, optionally with a dynamic format from any of those sources, or static bounds with a format from a prior step result, declared workflow parameter, or declared Steps input using supported integer formatting; static DAG `withSequence` ranges with non-negative integer bounds, supported integer formatting, and at most 10,000 items; static Steps `withItems` lists that mix supported scalar values and objects with supported scalar fields, including field mapping, literal-JSON Steps `withParam` arrays, and static Steps `withSequence` ranges with supported integer formatting and at most 10,000 items; direct expression tags containing one supported variable reference in inline Script sources and DAG/Steps task arguments, including prior task/step `.status` references in graph task arguments. Other forms are rejected; Argo expression behavior must not be approximated with Python truthiness. |
| String comparisons in expression tags | Phase 2 supported subset | Compare a workflow or input parameter to one quoted string literal with `==` or `!=`, using dot or quoted bracket notation for the parameter. In DAG/Steps `when` conditions the whole expression controls task selection; in inline Script sources and DAG/Steps task arguments it substitutes `true` or `false`. Comparisons do not coerce operands. Escaped literals and other operators are unsupported. |
| Artifacts and volumes | Phase 3 candidate | Local file mapping does not reproduce artifact repositories or Kubernetes volume semantics. |
| Retries, timeouts, exit handlers | Phase 2 | Support script-template `retryStrategy.limit` explicitly set to 0–10; `retryPolicy` supports `OnFailure` (default), `OnError`, and `Always`, while `OnTransientError` is unsupported; bounded exponential backoff uses `duration` and at least one of `cap` or `maxDuration`, `factor` defaults to 1, and `maxDuration` bounds retries from the first attempt. `OnError` and `Always` retry executor errors; `OnFailure` and `Always` retry nonzero exits. Other workflow-level `onExit` handlers use supported Script, DAG, or Steps templates after entrypoint success, failure, or error, and their results contribute to the workflow result; entrypoint DAG and Steps `when` conditions may compare `{{workflow.status}}` with `Running`, while onExit DAG and Steps `when` conditions may compare it with `Succeeded`, `Failed`, or `Error` using `==` or `!=`; DAG and Steps task arguments interpolate `{{workflow.status}}` as `Running` in the entrypoint and as the final entrypoint status in onExit handlers; supported inline Script sources interpolate current status; script templates may set a positive integer `activeDeadlineSeconds` when the executor provides timeout support, or a positive duration-string `timeout` that bounds execution across attempts, or a positive-duration `pendingTimeout` that bounds a Script node's pending time until local executor start. `timeout` and `pendingTimeout` do not apply to DAG or Steps templates. Workflow `spec.activeDeadlineSeconds` bounds entrypoint tasks from the run start, combines with Script template deadlines using the shorter remaining duration, and does not prevent onExit handlers from running. `SubprocessExecutor` terminates timed scripts and reports them as failed; `InProcessExecutor` returns Error because it cannot stop running code. `KeyboardInterrupt` propagates after calling `Executor.cancel()`; `run(..., cancel_event=threading.Event())` raises `concurrent.futures.CancelledError` when set and calls `Executor.cancel()`. `SubprocessExecutor` terminates active processes and refuses new tasks, while `InProcessExecutor` cannot stop running Python code and waits for it to finish. Retries repeat side effects, so task idempotency must be considered. |
| HTTP and Data templates | Phase 4 evaluation | Network access creates external side effects and needs explicit policy and timeout behavior. |
| Resource templates, Suspend, plugins | Unsupported initially; Phase 4 evaluation | Resource templates mutate/read Kubernetes resources; Suspend depends on controller/user interaction; plugins require external contracts. No implicit cluster calls. |
| ContainerSet, daemon/service templates, Kubernetes-specific fields | Unsupported initially | These depend on pod/container lifecycle or Kubernetes behavior not reproduced by a local Python process. |
| CronWorkflow, WorkflowTemplate/ClusterWorkflowTemplate, events, synchronization | Not part of initial run contract | Definitions may be generated by Hera, but schedules, cluster references, event triggers, and distributed locks are control-plane concerns. Revisit individually if user demand warrants. |

The matrix is a proposal based on Argo's documented template categories and Hera's documented feature surface. It is not a claim that the proposed package can already interpret these fields.

## User journeys and behavior

1. User installs Hera and the new local-runner package with compatible versions.
1. User supplies a Hera workflow definition and inputs through the documented Python API or CLI.
1. The runner validates the workflow against its capability matrix before executing side-effecting tasks.
1. If valid, the runner executes supported tasks locally, records task and workflow states, and makes outputs/artifacts available.
1. If a task fails, the runner records the failure and applies only explicitly supported failure policies. It returns a failed result and non-zero CLI status.
1. If the workflow uses an unsupported feature, the runner identifies the affected task/template/field and stops rather than skipping it or claiming success.

## Edge cases and failure states

- Missing entrypoint, unresolved template reference, invalid task dependency, dependency cycle, or malformed workflow input.
- Unsupported Argo variable/expression syntax, nested loops, skipped tasks, or output references to tasks that did not run.
- Task process crash, non-zero exit, timeout, cancellation, retry exhaustion, or interruption during artifact writes.
- Concurrent tasks write to the same file or output path.
- Missing container runtime, image pull failure, unavailable local image, or a container command that assumes Kubernetes service-account files or cluster DNS.
- Temporary directory exhaustion, path traversal in artifact names, symlink behavior, and cleanup failure.
- Retry of a task with external side effects; local retries can duplicate the side effect.
- Local `when`/expression behavior differs from Argo due to unsupported operators, string coercion, or missing status variables.
- A workflow definition is mutated after validation but before execution.

The runner must report these states without converting partial execution into success. Detailed policy and implementation limits remain design work.

## Privacy, security, accessibility, and operations

- Local execution can run arbitrary user code. Document the trust model and do not describe process execution as a security sandbox.
- Container execution must not be enabled implicitly. Document host mounts, environment variables, network access, credentials, image pulls, and available runtime controls.
- Do not print secrets or serialize sensitive inputs into logs by default. Clarify which workflow values and task outputs are retained.
- Resolve artifact paths within the selected workspace and define symlink and cleanup behavior.
- Avoid any implicit Kubernetes or Argo API access. If future adapters make network calls or mutate external systems, require explicit opt-in and surface the effects before execution.
- Provide actionable errors for invalid workflow structures and unavailable local dependencies.

## Dependencies and rollout

- Hera Python package and its evolving Workflow/template models; support `>=7.2.0,<8` and test the declared range boundaries.
- Python versions used by supported Hera releases.
- For Phase 3, one or more local OCI runtimes and a decision on supported operating systems.
- Existing upstream Argo behavior and documentation for semantic comparisons.

Roll out as a new package with an explicit alpha feature matrix. Start with Hera `>=7.2.0,<8`; CI tests the lowest and highest compatible dependency resolutions across the configured Python versions. Expand Hera support or workflow features only after their fixtures pass. Keep the existing Hera submit path unchanged.

## Assumptions, risks, and open decisions

- **Input API:** Accept a Hera `Workflow` object or its Argo Workflow manifest mapping. Source entrypoints are not supported.
- **Execution environment:** Phase 1 runs supported Python Script templates with host Python and reports the declared-image difference. Container execution is a Phase 3 candidate.
- **Compatibility:** The supported Hera range is `>=7.2.0,<8`; the CI dependency-range job tests its lower and upper boundaries. Argo-version conformance is not a goal for the initial local runner. Review documented Argo behavior when changing semantics, and report local/Argo differences.
- **Local execution:** Phase 1 uses host-process Python; it does not require a local container runtime.
- **Scope of equivalence:** The initial product targets local business-logic tests for the documented subset. It does not emulate all Argo behavior or prove cluster equivalence.
- **Expression support:** Decide whether to implement a safe subset of Argo expression/variable semantics or defer unsupported expressions. Reusing an unsafe general-purpose evaluator is not acceptable without a separate security review.
- **Parallelism:** The subprocess executor is the default, with `max_parallel=4`; the in-process executor is serial and does not support cancellation. See the usage guide for controls and interrupt behavior.
- **External actions:** Decide if HTTP, Resource, or plugin templates are ever enabled and what opt-in boundaries they require.
- **Name and ownership:** Confirm package name availability, maintainers, release policy, and whether the package is independent of or affiliated with the Hera project.
- **Success targets:** Establish representative workflows, baselines, and numeric targets with intended users.

Risks: a partial interpreter can create false confidence; Hera's representation may not retain executable callables; Argo expression/variable semantics are extensive; container execution introduces platform and supply-chain risks; retries and parallel task execution can repeat side effects or expose races.

## Acceptance criteria

For the initial release candidate:

- Given a supported Hera DAG/Steps workflow with supported Python Script tasks and inputs, when invoked through the package with no Argo server or Kubernetes cluster, the runner executes all reachable tasks respecting declared dependencies and returns terminal statuses and outputs.
- Given independent tasks, the runner may execute them concurrently only within its configured concurrency limit; dependent tasks do not start before prerequisites complete.
- Given a task failure, the result identifies the task and cause, and the workflow result is not successful.
- Given an unsupported template or Argo feature, validation reports the responsible template/field and the runner does not silently skip that behavior.
- Given a workflow with no configured external adapters, execution does not submit to Argo or call Kubernetes APIs.
- Given local execution of code declared for a container image, the result or logs make the host-versus-image runtime difference explicit.
- CI tests the declared Hera range at its lower and upper dependency-resolution boundaries across configured Python versions; unit and integration fixtures cover each supported Phase 1 template and control-flow feature. This is not an Argo-version conformance matrix. Review changes that alter documented Argo behavior.

The integration suite runs selected official Hera examples for Script-backed diamond DAGs, result passing, nested DAGs, and nested Steps through both local executors. The fixtures pin their upstream source revision. Hera's own example tests compare generated manifests with YAML snapshots; these extension integration tests execute the workflows. Actual user workflows are unavailable, so user validation remains deferred. This supplies representative feature validation, not user-adoption evidence or Argo-version conformance.

## Sources

Research reviewed on 2026-12-06:

- [Hera repository](https://github.com/argoproj-labs/hera)
- [Hera workflow API](https://hera.readthedocs.io/en/stable/api/workflows/workflow_classes/workflow/)
- [Hera retired decorator guide](https://hera.readthedocs.io/en/stable/user-guides/retired/decorators/)
- [Hera issue #992: Add a local runner](https://github.com/argoproj-labs/hera/issues/992)
- [Hera issue #1492: Local runtime for DAG/Steps decorators](https://github.com/argoproj-labs/hera/issues/1492)
- [Argo workflow concepts](https://argo-workflows.readthedocs.io/en/latest/workflow-concepts/)
- [Argo DAG template](https://argo-workflows.readthedocs.io/en/latest/walk-through/dag/)
- [Argo synchronization](https://argo-workflows.readthedocs.io/en/latest/synchronization/)
- [Argo field reference](https://argo-workflows.readthedocs.io/en/latest/fields/)

## Amendment: feature opportunity research

Research reviewed on 2026-12-06. These opportunities extend the discovery evidence; they do not change the proposed phase commitments or create approved requirements. The issue tracker sample is qualitative. Issue vote counts were not verified, so this is not a popularity ranking.

### Opportunities

1. **Stub tasks and templates during local runs.** Hera issue [#971](https://github.com/argoproj-labs/hera/issues/971) remains open and describes replacing expensive templates or individual tasks with predefined outputs to test workflow paths. This is a close fit for the local runner. Evaluate a local-only API for stubbing selected tasks or templates, including output validation and behavior when the stubbed task is skipped or fails.
1. **Support local artifacts and typed I/O.** Hera issue [#1482](https://github.com/argoproj-labs/hera/issues/1482) remains open and describes friction returning directory artifacts through Pydantic I/O. The local runner currently excludes artifacts and output parameters; local file handoff is already a Phase 3 candidate. Define workspace isolation, path handling, serialization, retention, and cleanup before expanding support.
1. **Render and inspect workflows offline.** Argo issue [#10017](https://github.com/argoproj/argo-workflows/issues/10017) remains open and describes local rendering and snapshot testing to find parameter and templating mistakes without submitting to a server. Consider a preview workflow that complements offline validation and the existing Helm expressions. Keep it distinct from execution, and report unsupported Argo expression semantics rather than implying full Argo rendering.
1. **Improve task-level failure diagnostics.** Hera issue [#972](https://github.com/argoproj-labs/hera/issues/972) remains open and describes difficulty debugging errors in the Hera runner. Consider exposing task identity, exception context, and captured process output in local-run results, with secret-safe logging defaults.
1. **Run asynchronous script functions.** Hera issue [#1382](https://github.com/argoproj-labs/hera/issues/1382) remains open and requests support for `async` functions in the Hera runner. Consider support in local execution after defining event-loop ownership, concurrency behavior, and how coroutine failures map to task status.

### Scope note

Hera issue [#1492](https://github.com/argoproj-labs/hera/issues/1492), which requested stronger local behavior for loops and `when` expressions, was closed as not planned in November 2025. Its maintainer pointed to running the upstream Argo engine outside Kubernetes as the preferred direction. Treat that as a caution against expanding a local Argo-semantics interpreter without validating current product direction. The existing Phase 2 proposal remains a proposal, not a commitment.
