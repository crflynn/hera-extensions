# Phase 3 workspace and artifacts: proposed technical specification

**Status:** Proposed design for PRD Phase 3, not an approved delivery commitment.

This specification defines local workspace and artifact-hand-off contracts for a future local-runner phase.
It covers files and directory artifacts passed between supported tasks.
It does not define typed parameter serialization or the OCI runtime interface.
Those features need separate contracts before implementation.

## Context and requirement traceability

The [local runner PRD](prd.md) treats Phase 3 as a candidate phase.
Its exit condition requires a multi-task workflow with local artifacts and containerized tasks, plus verified cleanup and retention on success and failure.
This document defines the workspace and artifact part of that candidate.

| PRD requirement | Proposed component contract | Verification evidence |
| --- | --- | --- |
| REQ-01: local invocation returns terminal results | A per-run workspace owns task directories, artifact snapshots, and cleanup. | Run a DAG that produces and consumes a file and a directory artifact. |
| REQ-03: reject unsupported workflow features | Parse only the declared local artifact subset and reject unsupported fields or sources before task execution. | Preflight tests check field paths and assert that no executor starts. |
| REQ-04: expose status and outputs | Add immutable artifact metadata to task and workflow results; do not log artifact contents. | Result tests cover successful, missing, and failed artifacts. |
| REQ-05: preserve task dependencies | Artifact references add an execution dependency on their producer; Steps inputs are available only after earlier groups complete. | Planner and scheduler tests cover ordering and parallel consumers. |
| REQ-06: failures cannot become success | Publish outputs only after task success and artifact validation. | Failure tests prove partial files are not visible to consumers as successful outputs. |
| REQ-07: bounded cancellation | Artifact copies and cleanup check cancellation at bounded work boundaries. | Cancellation tests interrupt staging and materialization without starting downstream tasks. |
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

A private `RunWorkspace` should own the run root, task directories, artifact store, and cleanup decision.
The scheduler remains the owner of task state.
The workspace manager receives an explicit task identity and artifact declaration; it does not inspect scheduler state.

The current runner already creates a unique run directory and a separate task working directory for each script.
With no `workdir`, the run directory is temporary and is deleted when `run()` returns.
With `workdir`, the runner creates a new child directory and retains it.
Phase 3 should preserve these rules.

Proposed on-disk layout:

```text
<run-root>/
  <task-path>/                 # Existing task directory and script working directory
  .artifacts/
    <producer-task>/<name>/    # Immutable snapshots, not task working directories
```

Nested task paths continue to use the existing qualified hierarchy.
Artifact storage is private to the run and remains until the run workspace is removed.
Keeping the artifact store until run completion avoids premature deletion when multiple consumers use one output.

Task execution continues to use a task-specific working directory.
Do not mount or expose the whole run root to a container task by default.
A future OCI executor may mount only the task directory and materialized inputs, subject to its separate mount and network policy.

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

An artifact input adds an implicit dependency on its producing task.
An explicit `depends` expression remains in force; an artifact reference must not make an explicitly skipped or omitted producer execute.
If the producer is unsuccessful or its artifact is unavailable, the consumer does not execute and receives an explicit error or omission consistent with the supported dependency expression.
The planner must define this precedence before implementation; do not silently convert a missing artifact into an empty file.

Add immutable artifact metadata to results rather than embedding file contents.
Each artifact record should include its name, producer or consumer task, relative path, file/directory kind, and size.
Absolute paths should be included only when the workspace is retained.
The public result shape and behavior for temporary workspaces remain an open product/API decision below.

## Correctness, resource limits, and compatibility

- Same-name artifacts from different task outputs remain distinct by qualified producer task name.
- Duplicate input destinations and overlapping artifact paths within one task are rejected during preflight.
- Copying a directory preserves relative names and empty directories; it does not preserve ownership, permissions, timestamps, hard links, or extended attributes unless a separate requirement is approved.
- Files are copied as bytes; no text decoding or parameter interpolation occurs.
- The first implementation needs a configurable or explicitly documented artifact count and total-size limit.
  The PRD supplies no numeric values, so do not invent a default limit in implementation.
- Disk-full, permission, cancellation, and cleanup errors are reported with the relevant task and artifact name.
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

1. Keep artifacts unsupported until planner validation, workspace ownership, and result/API decisions are approved.
1. Implement regular-file and directory snapshots behind the documented feature matrix.
1. Add local-only workflow fixtures for a file hand-off, a directory hand-off, multiple consumers, nested tasks, retries, and failure cleanup.
1. Add container execution only after the host workspace contract passes; define mount, network, credentials, and runtime policy separately.
1. Do not change existing workflows that do not declare artifacts.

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

1. **Artifact visibility after `run()` returns:** The PRD requires artifacts to be available, while the current default removes temporary workspaces. Recommended: keep task-to-task hand-off available with temporary workspaces, but require explicit retention (`workdir`) or an explicit export destination for caller-visible output artifacts. Decide whether to add an export API or retain all runs that declare workflow outputs.
1. **Resource limits:** Select maximum artifact count, per-artifact size, and total run artifact size. No values are specified by the PRD.
1. **Directory semantics:** Confirm symlink rejection and the metadata preservation policy. This design recommends rejecting symlinks and copying content only.
1. **Failure phases:** Confirm whether an unavailable input after `continueOn` should be `Error` or `Omitted`. This design recommends an explicit `Error` before the consumer starts unless the dependency condition already omitted it.
1. **Hera API scope:** Confirm whether initial declarations use Hera object APIs, manifest mappings, or both. The current runner accepts both forms; Phase 3 should keep parity if Hera exposes the same artifact contract.
1. **OCI interaction:** Define supported operating systems, runtime selection, mounts, network access, credentials, and image-pull policy in a separate technical design.

No implementation should claim Phase 3 completion until these decisions are closed and the PRD exit condition passes for both success and failure paths.
