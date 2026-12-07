# Executors

An executor runs one task's script and returns its exit code and output.
Pass `"subprocess"`, `"in-process"`, or an object that implements `Executor` as `run(executor=...)`.

For a Workflow `activeDeadlineSeconds` or Script template `activeDeadlineSeconds` or `timeout`, a custom executor must also implement `run_with_timeout(source, task_dir, timeout_seconds)`.
The `timeout_seconds` argument is the remaining execution budget in seconds and can be fractional.
It must return `ProcessOutcome(timed_out=True)` when it stops a task at the deadline.
Workflow deadlines do not limit onExit handlers, but Script template deadlines still do.
An executor without this method returns an `Error` before the timed task starts.

::: hera_extensions.local_runner.executors.Executor

::: hera_extensions.local_runner.executors.ProcessOutcome

::: hera_extensions.local_runner.SubprocessExecutor

::: hera_extensions.local_runner.InProcessExecutor
