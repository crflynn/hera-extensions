# Executors

An executor runs one task's script and returns its exit code and output.
Pass `"subprocess"`, `"in-process"`, or an object that implements `Executor` as `run(executor=...)`.

For a Workflow `activeDeadlineSeconds` or Script template `activeDeadlineSeconds` or `timeout`, a custom executor must also implement `run_with_timeout(source, task_dir, timeout_seconds)`.
The `timeout_seconds` argument is the remaining execution budget in seconds and can be fractional.
It must return `ProcessOutcome(timed_out=True)` when it stops a task at the deadline.
Workflow deadlines do not limit onExit handlers, but Script template deadlines still do.
An executor without this method returns an `Error` before the timed task starts.

`SubprocessExecutor` starts each task in a separate process group on POSIX.
When a task times out or is cancelled, it terminates that group and bounds process waiting and captured-output draining.
This stops descendants that remain in the task's process group, but is not a sandbox and does not contain descendants that deliberately leave the group.
On other platforms, cleanup stops only the direct child process.

::: hera_extensions.local_runner.executors.Executor

::: hera_extensions.local_runner.executors.ProcessOutcome

::: hera_extensions.local_runner.SubprocessExecutor

::: hera_extensions.local_runner.InProcessExecutor
