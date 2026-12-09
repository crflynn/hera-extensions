# Local Runner PRD

## Status

Phase 0 contract and execution-model spike is complete.
Phase 1 implementation is complete based on the acceptance audit; representative Hera examples are exercised by the integration suite.
Phase 2 implementation is complete for the [documented control-flow subset](#phase-2-implementation-closeout).
Phase 3 is complete for the documented local data and Docker Container subset; see [Phase 3 closeout](#phase-3-implementation-closeout).
Phase 4 adapter evaluation is paused while [targeted pilot fixes and reproducers](#current-checkout-pilot-follow-up) are tracked.
Published Hera and Argo examples provide feature acceptance evidence; no private workflows are required for that acceptance.
Package ownership and adoption targets remain open.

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
| 2. Common control semantics | Runtime behavior | Conditional execution, enhanced DAG dependencies, bounded fan-out, Script retries and timeouts, workflow deadlines, cancellation, and exit handlers for the [supported subset](../extensions/local-runner/guides/supported-features.md). | Upstream-derived fixtures cover success, skip, failure, retry, timeout, cancellation, and loop fan-out; unsupported expression and operator forms fail before task execution. |
| 3. Local data and containers | Process and artifact execution | Parameter typing/serialization; files and artifact handoff in a managed local workspace; container/script execution through an explicitly selected local OCI runtime; environment, working directory, mount, output, and cleanup rules. | A user can run a multi-task workflow with local artifacts and containerized tasks; cleanup and retention behavior is verified on success and failure. |
| 4. Extended templates and adapters | Additional Argo/Hera features | Evaluate HTTP, Data, ContainerSet, and other Hera-supported template types one by one. Add local adapters only where their semantics are meaningful and safe. Any external side effect or cluster interaction requires an explicit adapter and opt-in. | Each added template has a feature-specific contract and tests; remaining unsupported features are listed rather than implied to work. |
Phase 1 intentionally starts with Python-backed tasks, not every Argo container template. Its parallel scheduling covers independent DAG tasks and explicit parallel Steps groups, not loop-based fan-out. Running Python on the host differs from running it in the declared image. Phase 3 addresses container execution but still cannot reproduce Kubernetes networking, volumes, identity, scheduling, or policy by default.

### Initial compatibility boundaries

| Argo/Hera feature area | Initial treatment | Notes |
|---|---|---|
| Workflow entrypoint, DAG, Steps | Phase 1 core | Respect dependencies and group ordering; parallel execution of independent tasks must have bounded concurrency. Static Steps `withItems` lists that mix supported scalar values or objects with supported scalar fields, including object-field mapping, literal-JSON `withParam` arrays, and `withSequence` ranges capped at 10,000 items with supported integer formatting, plus non-empty static DAG `withItems` lists, non-empty literal-JSON DAG `withParam` arrays, bounded dynamic DAG `withParam` references to prior task `outputs.result` JSON arrays of at most 10,000 supported values, static DAG `withSequence` ranges of supported values with dependent `.Succeeded` conditions using Argo task-group phase, dynamic DAG `withSequence` ranges with one `count`, `start`, or `end` field from a prior task result, bounded dynamic Steps `withParam` references to prior step `outputs.result` JSON arrays of at most 10,000 supported values, and bounded dynamic Steps `withSequence` ranges with one `count`, `start`, or `end` field from a prior step result are supported Phase 2 subsets; DAG fan-out `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` dependencies are also supported; other Argo loop constructs remain Phase 2. |
| Script templates | Phase 1, constrained | Only source/constructor forms validated in Phase 0. Image, package, environment, and filesystem differences must be visible; other forms are rejected. |
| Container templates | Phase 3, constrained | `container_runtime="docker"` runs supported templates on a local Docker daemon. There is no host-command fallback. |
| Parameters and results | Script and Container parameters; nested DAG and Steps output forwarding | Hera handles typed runner arguments and return serialization. A nested DAG or Steps template can forward a direct named child output with `valueFrom.parameter`. Graph outputs on the entrypoint or `onExit`, global outputs, and expression-valued output declarations are not supported. |
| `when`, `depends`, expressions, loops | Phase 2 supported subset | Support string equality and inequality conditions, DAG status terms with boolean composition, and `continueOn` for failed or errored tasks and steps. Support static and bounded dynamic fan-out from declared parameters, inputs, or prior results. Support direct expression references and quoted string parameter comparisons in the documented fields. Reject forms outside the supported subset. |
| Artifacts and volumes | Local Script and Container artifact subset; volumes unsupported | Local handoff uses task-relative paths for files and directories and selected absolute container paths for regular files only. It does not reproduce artifact repositories or Kubernetes volumes. |
| Retries, timeouts, cancellation, exit handlers | Supported Script and Container subset | Bound retries, backoff, and pending timeout. The subprocess executor and Docker enforce task and workflow deadlines. Cancellation stops new tasks and retries, but the in-process executor cannot interrupt active Python code. |
| HTTP and Data templates | Phase 4 evaluation | Network access creates external side effects and needs explicit policy and timeout behavior. |
| Resource templates, Suspend, plugins | Unsupported initially; Phase 4 evaluation | Resource templates mutate/read Kubernetes resources; Suspend depends on controller/user interaction; plugins require external contracts. No implicit cluster calls. |
| ContainerSet, daemon/service templates, Kubernetes-specific fields | Unsupported initially | These depend on pod/container lifecycle or Kubernetes behavior not reproduced by a local Python process. |
| CronWorkflow and WorkflowTemplate/ClusterWorkflowTemplate | One local run | Normalize the supplied definition to a Workflow. Resolve a CronWorkflow's `workflowTemplateRef` only against a matching local template supplied by the caller. |
| Schedules, events, and synchronization | Unsupported | The local runner does not implement control-plane triggers or distributed locks. |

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
- Keep artifact snapshots in the selected workspace, define symlink and cleanup behavior, and do not add host mounts for absolute container paths.
- Avoid any implicit Kubernetes or Argo API access. If future adapters make network calls or mutate external systems, require explicit opt-in and surface the effects before execution.
- Provide actionable errors for invalid workflow structures and unavailable local dependencies.

## Dependencies and rollout

- Hera Python package and its evolving Workflow/template models; support `>=7.2.0,<8` and test the declared range boundaries.
- Python versions used by supported Hera releases.
- A local Docker CLI and Unix-socket Linux Docker daemon for Container execution only.
- Existing upstream Argo behavior and documentation for semantic comparisons.

Roll out as a new package with an explicit alpha feature matrix. Start with Hera `>=7.2.0,<8`; CI tests the lowest and highest compatible dependency resolutions across the configured Python versions. Expand Hera support or workflow features only after their fixtures pass. Keep the existing Hera submit path unchanged.

## Assumptions, risks, and open decisions

- **Input API:** Accept a Hera `Workflow` object or its Argo Workflow manifest mapping. Source entrypoints are not supported.
- **Execution environment:** Script templates use host Python and report the declared-image difference. Container templates require Docker opt-in and run in their declared image.
- **Compatibility:** The supported Hera range is `>=7.2.0,<8`; the CI dependency-range job tests its lower and upper boundaries. Argo-version conformance is not a goal for the initial local runner. Review documented Argo behavior when changing semantics, and report local/Argo differences.
- **Local execution:** Phase 1 uses host-process Python; it does not require a local container runtime.
- **Scope of equivalence:** The initial product targets local business-logic tests for the documented subset. It does not emulate all Argo behavior or prove cluster equivalence.
- **Expression support:** Use the documented variable and comparison syntax only. General-purpose expression evaluation is outside Phase 2.
- **Parallelism:** The subprocess executor is the default, with `max_parallel=4`. The in-process executor runs tasks serially and must wait for active Python code to finish after cancellation. See [Running workflows](../extensions/local-runner/guides/usage.md#cancel-a-running-workflow).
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

The integration suite executes selected official Hera examples for Script-backed diamond DAGs, result passing, nested DAGs, and nested Steps through both local executors.
Hera's own example tests compare generated manifests with YAML snapshots.

### Phase 2 implementation closeout

Phase 2 meets its feature acceptance criteria with fixtures adapted from published Hera and Argo examples.

| Acceptance case | Fixture evidence |
| --- | --- |
| Success and skip | Hera DAG and Steps `when` examples run only the selected task; Argo's nested-quotes example checks expression conditions in both graph types. |
| Failure and error | Hera's enhanced DAG dependency example joins after a branch fails; Argo-derived `continueOn` and `onExit` cases check continuation and status propagation without changing the original failure or error. |
| Retry | Hera's Script retry and Argo's backoff examples cover retry limits, success after retry, and final failure. |
| Timeout | Argo-derived examples cover Script execution deadlines, pending Script timeouts, workflow deadlines, and exit handlers after a deadline. |
| Cancellation | An adaptation of Argo's timeout example proves that programmatic cancellation stops an active subprocess. Targeted tests check interruption, pending tasks, and retry suppression. |
| Loop fan-out | Hera examples exercise static `withItems` and static and dynamic `withParam` and `withSequence` across DAGs and Steps. Focused tests cover fan-out group status and rejection of invalid expansion inputs. |
| Unsupported syntax | Preflight tests reject unsupported expression operators, conditions, and dependency status terms before tasks start. |

The [supported-features guide](../extensions/local-runner/guides/supported-features.md) defines the remaining limits.
Full expression evaluation, cluster-only behavior, and non-Script deadlines are not Phase 2 acceptance requirements.
These fixtures verify local behavior, not Argo-version conformance or release readiness.

### Phase 3 implementation closeout

Phase 3 meets its exit condition for the [documented subset](../extensions/local-runner/guides/supported-features.md).
A mixed DAG passes a file from a host Python Script to a Docker Container and passes the container's artifact and named output parameter back to a host Script.
The [Ubuntu `test-docker` job](https://github.com/crflynn/hera-extensions/actions/runs/48356985807/job/148492811027) passed the live cases: temporary cleanup and explicit retention on both success and failure, container removal, timeout, and cancellation.
Separate integration fixtures exercise directory artifacts and Hera annotated parameter serialization.

Docker is opt-in for supported Container templates only; Script templates still run on host Python.
Running Script templates inside images, using other OCI runtimes, forwarding graph-level outputs, and reproducing Kubernetes behavior are outside this closeout.

**Release verification:** `uv build --no-sources` built the `1.1.0` wheel and source distribution from the prospective merge of [release PR #11](https://github.com/crflynn/hera-extensions/pull/11) with `main` at `8ce0fb6`.
Both distributions passed host Script and Docker artifact and named parameter smoke tests after non-editable installs in separate clean Python 3.12 environments.
The PyPI `1.0.0` install passed the host smoke test and predates Docker support.
The candidate's `uv lock --check` failed before [PR #23](https://github.com/crflynn/hera-extensions/pull/23) taught Release Please to update the locked project version.
[Release PR #11](https://github.com/crflynn/hera-extensions/pull/11) then shipped [`1.1.0` to PyPI](https://pypi.org/project/hera-extensions/1.1.0/).
The published wheel and source distribution passed the same host and Docker smoke tests in separate clean Python 3.12 environments.

### Published `1.1.0` adoption pilot

Four of nine pinned upstream Hera examples ran unchanged; one ran after edits, and four remained blocked.
A separate mixed host/Docker control passed.
This is a feature-diverse sample of public examples, not a compatibility rate for production workflows.

The pilot installed the PyPI wheel into a clean Python 3.12.15 environment with Hera 7.2.0 on macOS arm64.
It loaded the [upstream source examples at one commit](https://github.com/argoproj-labs/hera/tree/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows) without submitting them, then called `run()` with Docker enabled for Container cases.
Each successful case ran three times and was checked against its expected output.
All five original rejections reported field paths and occurred before a task workspace was created.

| Workflow | Outcome | First blocker or verified result | Median `run()` |
| --- | --- | --- | --- |
| `dags/dag_diamond_with_script` | Unchanged | All four Script tasks returned their branch labels. | 56.1 ms |
| `dags/inner_dag` | Unchanged | The two calls to one nested DAG received distinct inputs and produced the four expected greetings. | 37.9 ms |
| `steps/inner_steps` | Unchanged | The two calls to one nested Steps template received distinct inputs and produced the four expected greetings. | 73.4 ms |
| `loops/json_payload_fanout` | Unchanged | Ten tasks consumed the expected JSON records. | 76.7 ms |
| `scripts/script_runner_io` | Blocked | Writer artifact `archive` rejected first; generated absolute artifact paths, Script `env`, and unmatched parameter names were also reported. | — |
| `dags/dag_input_output` | Blocked | The nested DAG could not expose its task's named parameter to a downstream DAG call (`templates[my-dag-with-outputs].outputs`). | — |
| `dags/conditional_dag_parameter_output` | Blocked | The DAG's `outputs` field was rejected before its expression could be evaluated. | — |
| `dags/dag_diamond_with_container` | Adapted | Moved the parameter from `command[1]` into `args` and swapped the original image for cached `busybox:1.37`; all four labels matched. | 575.3 ms |
| `upstream/artifact_passing` | Blocked | The producer's absolute `/tmp/hello_world.txt` artifact path was rejected; the consumer's absolute path was rejected too. | — |
| Mixed host → Docker → host control | Passed | A host Script wrote `hello`; Docker returned the `HELLO` artifact and named count `5`; the final host Script received both. | 237.6 ms |

These timings measure local calls with an installed package and cached Docker image; they exclude install, imports, image pulls, and the edit itself.
The local loop can check supported task logic without submission, but it does not cover Argo's scheduling or runtime behavior.
The available Kubernetes context lacked the Argo Workflow CRD and no Argo workflow was submitted, so there is no matched cluster timing or speedup claim.

**Recommendation:** Try direct named parameter forwarding from a child task or step through its enclosing DAG or Steps template before adding Script-in-image execution.
Nested calls and input binding already worked in both graph types, while two examples stopped at graph outputs.
Use `dag_input_output` as the direct-reference case and keep expression-valued outputs separate: the conditional example does not demonstrate that direct forwarding alone would make it runnable.
Absolute artifact paths also blocked two examples, one of which has multiple independent blockers; use `artifact_passing` to isolate path handling before considering broader typed I/O support.
No case reached a failure caused by a missing dependency in host Python, so this sample does not establish a need for Script-in-image execution.
Confirm the priority against an adopter's workflow before committing to Phase 4 scope.

#### Reproduce the recurring blockers

The pinned source files serve as inputs for these checks.
They reproduce the published runner's preflight findings without creating task workspaces, pulling images, or contacting a cluster.

```bash
(
  set -eu
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  cd "$tmp"
  base=https://raw.githubusercontent.com/argoproj-labs/hera/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows
  while read -r example field; do
    curl -fsS "$base/$example.py" -o fixture.py
    uv run --isolated --no-project --python 3.12 --with hera-extensions==1.1.0 --with hera==7.2.0 \
      python - "$example" "$field" <<'PY'
import runpy
import sys
from pathlib import Path

from hera_extensions.local_runner import UnsupportedWorkflowError, run

example, field = sys.argv[1:]
workflow = runpy.run_path("fixture.py")["w"]
workspace = Path("runs")
try:
    run(workflow, workdir=workspace, container_runtime="docker")
except UnsupportedWorkflowError as error:
    match = next((str(issue) for issue in error.issues if str(issue).startswith(field + ":")), None)
    assert match, error.issues
    assert not workspace.exists()
    print(f"{example}: {match}")
else:
    raise AssertionError(f"{example}: expected preflight rejection at {field}")
PY
  done <<'FIXTURES'
dags/dag_input_output spec.templates[my-dag-with-outputs].outputs
dags/conditional_dag_parameter_output spec.templates[main].outputs
scripts/script_runner_io spec.templates[writer].outputs.artifacts[0].path
upstream/artifact_passing spec.templates[hello-world-to-file].outputs.artifacts[0].path
FIXTURES
)
```

#### Current checkout pilot follow-up

These changes are separate from the published `1.1.0` results and reproducer above.
Direct named parameter forwarding through nested DAG and Steps calls addresses `dag_input_output` without adding expression-valued outputs.
Opted-in Docker file artifact transfers address `upstream/artifact_passing` without adding host mounts or absolute paths for host Script artifacts.
Phase 4 adapter evaluation remains paused.

| Upstream case | Local coverage |
| --- | --- |
| `dags/dag_diamond_with_container` | The [container diamond](../../tests/fixtures/workflows/hera_pilot_container_diamond.py) uses a literal `echo` command with the parameter in `args` and checks all four task labels on `busybox:1.37`. |
| `upstream/artifact_passing` | The live test loads a [verbatim snapshot](../../tests/fixtures/upstream/artifact_passing.py.txt) of the [pinned Hera source](https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/artifact_passing.py). It substitutes `busybox:1.37` for the source's `busybox` and `alpine:latest` images, but leaves both `/tmp` artifact paths and all commands unchanged. The test checks that the consumer prints the producer's bytes; the [relative-path adaptation](../../tests/fixtures/workflows/hera_pilot_artifact_passing.py) remains a separate regression case. |
| `dags/conditional_dag_parameter_output` | The [conditional DAG](../../tests/fixtures/workflows/hera_pilot_conditional_dag.py) drops the expression-valued output and makes the coin result configurable. The tests choose each branch in turn and read the selected leaf's result. |
| `scripts/script_runner_io` | The [typed I/O example](../../tests/fixtures/workflows/hera_pilot_typed_io.py) binds parameters by their function argument names and reads and writes artifacts at explicitly declared relative paths. Hera parses a compact nested JSON parameter into a Pydantic model and returns the intended exit code `1`. Automatic typed-artifact I/O is still unsupported. |

Run the host adaptations from the repository root:

```bash
uv run --group dev pytest tests/integration/local_runner/test_pilot_adaptations.py
```

Run the live Container pilot cases with a Docker CLI and a local Unix-socket Linux Docker daemon:

```bash
HERA_EXTENSIONS_TEST_DOCKER=1 uv run --group dev pytest tests/integration/local_runner/test_docker.py -k pilot
```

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
1. **Extend local artifacts and typed I/O.** Hera issue [#1482](https://github.com/argoproj-labs/hera/issues/1482) describes friction returning directory artifacts through Pydantic I/O. Local Script file handoff and named output parameters are supported subsets; Pydantic directory artifact returns are outside the current contract.
1. **Render and inspect workflows offline.** Argo issue [#10017](https://github.com/argoproj/argo-workflows/issues/10017) remains open and describes local rendering and snapshot testing to find parameter and templating mistakes without submitting to a server. Consider a preview workflow that complements offline validation and the existing Helm expressions. Keep it distinct from execution, and report unsupported Argo expression semantics rather than implying full Argo rendering.
1. **Improve task-level failure diagnostics.** Hera issue [#972](https://github.com/argoproj-labs/hera/issues/972) remains open and describes difficulty debugging errors in the Hera runner. Consider exposing task identity, exception context, and captured process output in local-run results, with secret-safe logging defaults.
1. **Run asynchronous script functions.** Hera issue [#1382](https://github.com/argoproj-labs/hera/issues/1382) remains open and requests support for `async` functions in the Hera runner. Consider support in local execution after defining event-loop ownership, concurrency behavior, and how coroutine failures map to task status.

### Scope note

Hera issue [#1492](https://github.com/argoproj-labs/hera/issues/1492), which requested stronger local behavior for loops and `when` expressions, was closed as not planned in November 2025. Its maintainer pointed to running the upstream Argo engine outside Kubernetes as the preferred direction. Treat that as a caution against expanding a local Argo-semantics interpreter without validating current product direction. The existing Phase 2 proposal remains a proposal, not a commitment.
