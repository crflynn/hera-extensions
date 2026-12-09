# How it works

## From workflow to result

1. **Load.**
   The runner calls `workflow.to_dict()` to get the Argo manifest, or copies the manifest that you pass.
   Before planning, it normalizes template and cron definitions to a single Workflow.
   Building the manifest is local; Hera does not contact Argo.
1. **Check.**
   The runner compares the entrypoint and the templates that it calls with the [accepted fields](supported-features.md#accepted-fields), and checks references, dependencies, and arguments.
   It continues after the first issue, so one run of `validate()` usually shows all of them.
   It stops early if it cannot resolve the definition or plan its entrypoint.
1. **Plan.**
   The runner turns the entrypoint and each DAG or Steps template that it calls into a set of tasks with dependencies.
   A step depends on every step in the previous group, so Steps and DAG templates use the same scheduler.
1. **Schedule.**
   The scheduler starts each task whose dependencies have succeeded, up to `max_parallel` Script and Container tasks at a time.
   A task that runs a DAG or Steps template opens a new scope with its own tasks, results, and fail-fast state.
   When every task in the scope has finished, the calling task gets its phase.
   It runs in your process and only waits for tasks, so it does not need parallel Python threads.
1. **Run.**
   The runner substitutes `{{...}}` values into task arguments, Script sources, and supported Container arguments.
   It writes Python Script sources to `script.py` in the task directory and hands them to the Python executor.
   The task directory of a nested task is under the directory of the task that called its template, for example `double/first`.
   For a runner-constructor script, `script.py` is a short launcher for Hera's runner module instead.
   With Docker selected, the runner launches Container templates in their image and mounts only the task directory from the host.
   When a task uses [local artifacts](usage.md#pass-files-between-tasks), the runner copies inputs before execution and publishes output snapshots only after it succeeds.
   For absolute Docker artifact paths, the runner uses bounded Docker archive transfers: inputs are copied in before the container starts, and outputs are copied out of the stopped container after a zero exit.
   The runner removes the container after the attempt; `workdir` retains the host snapshots, not the container files.
1. **Report.**
   The runner returns a `WorkflowResult` with the phase, inputs, output, and timing of every task.

## Why the runner runs Hera's generated source

For an inline Script template, Hera generates a standalone Python program from the function body, and Argo runs that program.
The runner runs the same program instead of calling your Python function.
This keeps the local behavior close to Argo in three ways:

- Inputs arrive as strings and are parsed the same way.
- The task result is the program's stdout, not a return value.
- The program cannot use imports or variables from the module that defines the function.

Because the runner works from the manifest, a later version can also accept Argo YAML files.

## Runner-constructor scripts

A runner-constructor script has no generated program.
In Argo, the container runs `python -m hera.workflows.runner -e <module>:<function> <file>`, where the file holds the template's input parameters as JSON.

The runner writes a launcher program to `script.py` that does the same thing:

1. It writes the input parameters to `inputs.json` in the task directory.
1. If the function's module is loaded in the process that called `run()`, it adds the directory that the module was imported from to `sys.path`.
1. It runs `hera.workflows.runner` with `runpy`, with the same arguments as in Argo.

Because Hera's own runner module parses the inputs and prints the return value, the result text is the same as in Argo.
Both executors run the launcher like any other script.

## Executors

The subprocess executor starts the host Python interpreter (`sys.executable`) for each Script task.
The task directory is the working directory, stdin is empty, and stdout and stderr are captured.
The process inherits the environment of the process that calls `run()`.
To stop tasks, the executor sends a terminate signal, waits up to 5 seconds, and then kills processes that are still running.

The in-process executor runs each task with `exec` in the calling interpreter, one task at a time.
While a task runs, it changes the working directory, `sys.argv`, `sys.path`, `sys.stdout`, and `sys.stderr`, and it restores them afterward.
Because these are process-wide, do not run other code in the same process at the same time.
It cannot stop a task that is running.

## Differences from Argo

A local run is a fast check, not a copy of an Argo run.
Expect these differences:

- **Interpreter and packages.**
  Script tasks use host Python and its installed packages, not the image declared in `script.image`.
  With Docker selected, Container tasks use their declared image.
  `result.warnings` describes the execution environment for each task template.
- **Environment.**
  Host Python tasks inherit your environment variables and see your file system.
  Docker tasks see the image's environment and their mounted task directory, not the caller's environment variables.
- **Kubernetes.**
  There are no service accounts, secrets, volumes, cluster DNS, resource limits, or node placement.
  The runner rejects fields that set them.
- **Isolation.**
  Host Python tasks that run at the same time can write to the same files.
- **Errors found earlier.**
  The runner rejects some workflows, such as an inline script that returns a value, that Argo accepts and then fails at run time.
- **Imports.**
  A runner-constructor script imports your module from the host environment, which can differ from the files in the image.

## Security

Host Script tasks run with your operating-system permissions.
The runner does not treat host processes or Docker execution as a security sandbox.
Run only trusted workflows and images.

The runner does not log parameter values, but task stdout and stderr are kept in the result and, with `workdir`, the substituted source is kept in each `script.py`.
For runner-constructor scripts, `inputs.json` also holds the input values.
Do not pass secrets as parameters if you keep task files.
