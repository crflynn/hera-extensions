# Phase 3 workspace and artifacts

**Status:** Local artifact handoff, named task output parameters, and opt-in Docker execution for Container templates are implemented.

This specification defines the workspace contract for artifact and parameter files passed between tasks.
It also defines how Docker Container templates use that workspace.

## Context and requirement traceability

The [local runner PRD](prd.md) treats Phase 3 as a candidate phase.
Its exit condition requires a multi-task workflow with local artifacts and containerized tasks, plus verified cleanup and retention on success and failure.
Script-in-image execution and other OCI runtimes are outside the current Docker contract.

| PRD requirement | Component contract | Verification evidence |
| --- | --- | --- |
| REQ-01: local invocation returns terminal results | A per-run workspace owns task directories, artifact snapshots, and cleanup. | Run a DAG that produces and consumes a file and a directory artifact. |
| REQ-03: reject unsupported workflow features | Parse only the declared local artifact subset and reject unsupported fields or sources before task execution. | Preflight tests check field paths and assert that no executor starts. |
| REQ-04: expose status and outputs | Task results carry immutable output metadata, not file content. | Result tests cover successful, missing, and failed artifacts. |
| REQ-05: preserve task dependencies | References require an existing DAG ancestor or earlier Steps group. | Planner and scheduler tests cover ordering and multiple consumers. |
| REQ-06: failures cannot become success | Publish outputs only after task success and artifact validation. | Failure tests prove partial files are not visible to consumers as successful outputs. |
| REQ-07: bounded cancellation | Artifact copies check cancellation between entries and file chunks. | A cancelled copy exposes no partial artifact. |
| REQ-08: identify local/Argo differences | Document local paths, copy semantics, retention, and non-equivalence to remote artifact repositories or Kubernetes volumes. | User guide examples and mismatch tests. |
| REQ-09: inspect or retain task files | Preserve the existing `workdir` behavior and expose paths only while the workspace is retained. | Tests cover temporary cleanup and retained work directories on success and failure. |

## Scope and constraints

- Preserve the current `run(workflow, ..., workdir=...)` entry point and existing task working-directory layout.
- Keep one private workspace per run; do not share files between runs.
- Treat workflow scripts as trusted arbitrary code, not as sandboxed processes.
- Use copy-based artifact snapshots; do not use hard links or shared producer paths.
- Resolve all declared artifact paths within the task directory and reject path traversal and symlink escapes.
- Do not imply compatibility with Argo artifact repositories, Kubernetes volumes, container mounts, or remote storage.
- Keep typed parameter serialization separate from file artifacts.

## Architecture and workspace ownership

A private `RunWorkspace` owns the run root, artifact store, and cleanup decision.
The scheduler remains the owner of task state.
The workspace manager receives an explicit task identity and artifact declaration; it does not inspect scheduler state.

The runner creates a unique run directory and a separate working directory for each task.
With no `workdir`, the run directory is temporary and is deleted when `run()` returns.
With `workdir`, the runner creates a new child directory and retains it.
These rules also apply to artifact runs.

The `.artifacts` directory holds snapshots separately from task working directories.
Only the paths in retained artifact results are public; the layout of the store is not.

Nested task paths continue to use the existing qualified hierarchy.
Artifact storage is private to the run and remains until the run workspace is removed.
Keeping the artifact store until run completion avoids premature deletion when multiple consumers use one output.

The Docker runtime mounts the task directory at `/workspace`, including its materialized inputs.
It does not bind the run root or snapshot store.

## Artifact contract

### Accepted declarations

The planner should add explicit input and output artifact models to the supported workflow subset.
An output declaration names an artifact and a path relative to its producer task directory.
An input declaration names an artifact, a destination path relative to its consumer task directory, and a reference to one prior task output.

Initially support only a direct `from` reference to a successful ancestor DAG task output or a successful prior Steps task output.
Reject artifact expressions, artifact locations, remote drivers, optional artifacts, archive settings, and references outside those ordering constraints until each has a contract.

Do not infer file paths from parameter values.
Do not accept absolute paths or paths containing `..`.
Resolve the final path and verify that it remains beneath the task directory.
Reject symlinks in declared source paths and directory trees; do not follow links during copy.

### Publication and materialization

1. Preflight validates names, paths, references, and duplicate or overlapping paths before starting any task.
1. The scheduler waits for the producer task to complete successfully.
1. The workspace manager checks the declared source path with `lstat`; missing paths, unsupported file types, symlinks, and copy errors produce an explicit task `Error`.
1. The manager copies a regular file or directory tree into a staging path under `.artifacts/`.
   It validates the staged tree, then publishes it with an atomic rename on the same filesystem.
1. Before a consumer starts, the manager copies the immutable artifact snapshot into that consumer's task directory at the declared input path.
1. Each consumer receives a private writable copy.
   A consumer cannot modify the producer snapshot or another consumer's copy.

Publish artifacts only after task success.
If a task fails, times out, is cancelled, or exhausts retries, discard its staged artifact outputs.
If artifact validation or publication fails after the script exits successfully, report an `Error`; do not mark the output as available.
If an input artifact cannot be materialized, do not start the consumer.

A producer's retries must not publish output from an unsuccessful attempt.
Before each retry, remove or safely replace only the declared output paths so stale files cannot satisfy a later attempt.
Keep unrelated task files unchanged.

### Dependency and result behavior

An artifact input in a DAG must reference an existing ancestor of the consumer; the reference does not add a scheduling edge.
An explicit `depends` expression remains in force.
If the dependency condition admits a consumer but its producer did not succeed or its artifact is unavailable, the consumer is `Error` and does not execute.

Each output record contains the artifact name, the source path relative to its producing task, the kind, and the size in bytes.
The producing task owns the record.
If the workspace is retained, the record also contains the snapshot's absolute path.

## Named parameter files

The planner accepts task-relative `valueFrom.path` on inline Scripts and Container templates.
For Hera runner scripts, it accepts the default generated parameter paths and environment declaration, then redirects them into the task directory.
Hera retains responsibility for serializing annotated return values and parsing typed inputs; the local runner passes text between tasks.

Collect all named values after process success and before publishing artifact snapshots.
Reject missing files, symlinks, invalid UTF-8, and files larger than 256 KiB.
If any declared output cannot be collected, expose no parameter values or artifact snapshots.
Before a retry, clear only the declared output paths.
`artifact_limits` applies to artifact copies, not parameter files.

Consumers may bind named values only in arguments from existing same-scope DAG ancestors or earlier Steps groups.
Graph output forwarding and fan-out aggregation are outside this contract.

## Docker Container execution

`container_runtime="docker"` is required to execute Container templates.
Planner validation accepts a literal image and command, optional arguments with simple parameter references, and the supported task output and control fields.
The scheduler checks Docker availability before executing any task and does not use Docker when the plan has no Container templates.

The backend runs Linux containers on a local Unix-socket Docker daemon.
It uses the task directory as the sole host bind, passes argv without a shell, runs as the caller's numeric UID and GID, and disables task networking.
It does not inject host environment variables into the container.
Use a trusted Unix socket; the runner cannot distinguish a local daemon from a socket that proxies a remote daemon.
The Docker client may use its configured registry credentials to fetch a missing image; a cached tag is not refreshed.

A pull or launch failure reports `Error` rather than a command exit code.
Workflow and template deadlines and cancellation cover image creation as well as execution.
The runtime attempts forced removal of only its own container and anonymous volumes after every attempt, even on cancellation.
It reports cleanup failures; a daemon outage, a runner hard kill, or a create request that outlives the cleanup window can leave a container behind.
Published outputs and host workspace cleanup follow the same rules as host tasks.

## Correctness, resource limits, and compatibility

- Same-name artifacts from different task outputs remain distinct by qualified producer task name.
- Duplicate input destinations and overlapping artifact paths within one task are rejected during preflight.
- Copying a directory preserves relative names and empty directories; it does not preserve ownership, permissions, timestamps, hard links, or extended attributes unless a separate requirement is approved.
- Files are copied as bytes; no text decoding or parameter interpolation occurs.
- The caller supplies `ArtifactLimits` when running a workflow that declares artifacts.
  The count and byte limits cover the snapshots and materialized input copies, not arbitrary files written by user scripts.
- Artifact I/O errors identify the affected artifact and task.
  Cleanup is best-effort and must not replace the primary task failure.
- Task retries can repeat external side effects; artifact publication is local and atomic, but it does not make user code idempotent.
- Local artifacts do not provide Argo artifact repository behavior, cross-run persistence, Kubernetes volume semantics, or isolation from arbitrary task code.

## Security and privacy

The local runner executes trusted user code with the caller's operating-system privileges.
Process and workspace boundaries are not a security sandbox.

Keep artifact paths under the task directory after path resolution.
Reject symlinks rather than following them during artifact collection or materialization.
Use a staging directory inside the run workspace and atomic rename to avoid exposing partial outputs.
Never log file contents or include artifact bytes in exception messages.

A retained work directory can contain secrets written by task code.
The caller owns its retention, access control, and deletion.
Temporary workspace cleanup remains automatic on success, failure, and cancellation, subject to operating-system cleanup failures.

## Rollout and migration

Host-only workflows use the same executor and workspace behavior without Docker.
Run `HERA_EXTENSIONS_TEST_DOCKER=1 uv run pytest -q tests/integration/local_runner/test_docker.py` against a local daemon to verify a mixed workflow and its retained and temporary workspaces after success and failure.

## Verification plan

- Preflight rejects absolute paths, traversal, symlink-sensitive declarations, duplicate destinations, unsupported artifact fields, and non-ancestor DAG references before executor start.
- A producer's successful file and directory outputs are materialized as independent consumer copies with byte-for-byte content.
- Missing output, unsupported source type, copy failure, timeout, cancellation, and retry exhaustion never publish partial artifacts.
- A skipped, failed, or omitted producer never yields a successful consumer input.
- Multiple consumers do not share writable artifact paths.
- Temporary workspaces are removed after success, failure, and cancellation; explicit work directories remain inspectable in each case.
- Disk exhaustion and cleanup errors preserve the primary failure and include the affected task/artifact identity.
- Existing non-artifact Phase 0–2 fixtures retain their task directories, result phases, and file behavior.

## Decisions and open questions

1. **Artifact visibility after `run()` returns:** `workdir` retains snapshots and makes their paths available in results.
   Temporary runs return metadata without paths.
1. **Resource limits:** Callers set the maximum copy count, per-artifact byte limit, and combined byte limit.
1. **Directory semantics:** The runner rejects symlinks and copies file contents and directory structure only.
1. **Failure phases:** An eligible consumer with an unavailable input is `Error`; dependency conditions can still omit it before the runner checks the input.
1. **Hera API scope:** Use the same declarations in a Hera `Workflow` or manifest mapping.
1. **OCI scope:** Docker is the first supported backend, with automatic missing-image pulls.
   Podman and Script-in-image execution require separate contracts.
