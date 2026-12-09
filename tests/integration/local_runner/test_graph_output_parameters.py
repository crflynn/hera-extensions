"""Nested DAGs and Steps forward named outputs without sharing their local scopes."""

import os

import pytest

from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import run


def _workflow(*templates):
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"name": "graph-outputs"},
        "spec": {"entrypoint": "main", "templates": list(templates)},
    }


def _arguments(value):
    return {"parameters": [{"name": "payload", "value": value}]}


def _reference(kind, source, parameter):
    prefix = "tasks" if kind == "dag" else "steps"
    return f"{{{{{prefix}.{source}.outputs.parameters.{parameter}}}}}"


def _export(name, reference):
    return {"name": name, "valueFrom": {"parameter": reference}}


def _script(name, source, **fields):
    return {"name": name, "script": {"image": "python:3.12", "source": source}, **fields}


def _reader():
    return _script(
        "reader",
        'print(len("""{{inputs.parameters.payload}}"""))',
        inputs={"parameters": [{"name": "payload"}]},
    )


def _forwarding_workflow(root_kind):
    outer_kind = "steps" if root_kind == "dag" else "dag"
    calls = [
        {"name": "full", "template": "outer", "arguments": _arguments("  café ")},
        {"name": "empty", "template": "outer", "arguments": _arguments("")},
    ]
    readers = [
        {
            "name": f"read-{call['name']}",
            "template": "reader",
            "arguments": _arguments(_reference(root_kind, call["name"], "published")),
        }
        for call in calls
    ]
    if root_kind == "dag":
        for reader, call in zip(readers, calls, strict=True):
            reader["depends"] = call["name"]
        root = {"dag": {"tasks": [*readers, *calls]}}
    else:
        root = {"steps": [calls, readers]}

    def forward(name, kind, source, template, output, port):
        node = {"name": source, "template": template, "arguments": _arguments("{{inputs.parameters.payload}}")}
        return {
            "name": name,
            **({"dag": {"tasks": [node]}} if kind == "dag" else {"steps": [[node]]}),
            "inputs": {"parameters": [{"name": "payload"}]},
            "outputs": {"parameters": [_export(output, _reference(kind, source, port))]},
        }

    writer = _script(
        "writer",
        "from pathlib import Path\n"
        'value = "{{inputs.parameters.payload}}"\n'
        "Path('payload').write_bytes(value.encode() + b'\\n\\n' if value else b'')\n"
        "print('separate stdout')",
        inputs={"parameters": [{"name": "payload"}]},
        outputs={"parameters": [{"name": "raw", "valueFrom": {"path": "payload"}}]},
    )
    return _workflow(
        {"name": "main", **root},
        forward("outer", outer_kind, "body", "inner", "published", "local"),
        _reader(),
        forward("inner", root_kind, "emit", "writer", "local", "raw"),
        writer,
    )


@pytest.mark.parametrize("root_kind", ["dag", "steps"])
def test_mixed_nested_graphs_forward_values_per_invocation(root_kind):
    result = run(_forwarding_workflow(root_kind), executor="in-process")

    assert result.succeeded, result.failed_tasks
    for call, payload in [("full", "  café \n"), ("empty", "")]:
        assert result.tasks[f"{call}.body.emit"].output_parameters == {"raw": payload}
        assert result.tasks[f"{call}.body"].output_parameters == {"local": payload}
        assert result.tasks[call].output_parameters == {"published": payload}
        assert result.tasks[call].result is None
        assert result.tasks[f"read-{call}"].inputs == {"payload": payload}
        assert result.tasks[f"read-{call}"].result == str(len(payload))


def _availability_workflow(kind="dag"):
    first = {"name": "first", "template": "writer"}
    source = {"name": "source", "template": "writer"}
    if kind == "dag":
        source["depends"] = "first.Succeeded"
        graph = {"dag": {"tasks": [source, first]}}
    else:
        graph = {"steps": [[first], [source]]}
    main = {
        "name": "main",
        "dag": {
            "tasks": [
                {"name": "call", "template": "nested"},
                {
                    "name": "read",
                    "template": "reader",
                    "depends": "call.Succeeded",
                    "arguments": _arguments(_reference("dag", "call", "forwarded")),
                },
            ]
        },
    }
    nested = {
        "name": "nested",
        **graph,
        "outputs": {
            "parameters": [
                _export("available", _reference(kind, "first", "raw")),
                _export("forwarded", _reference(kind, "source", "raw")),
            ]
        },
    }
    writer = _script(
        "writer",
        "from pathlib import Path\nPath('payload').write_text('ready')",
        outputs={"parameters": [{"name": "raw", "valueFrom": {"path": "payload"}}]},
    )
    return _workflow(main, nested, writer, _reader()), source


@pytest.mark.parametrize(
    ("kind", "source_phase"),
    [
        ("dag", Phase.SKIPPED),
        ("steps", Phase.SKIPPED),
        ("dag", Phase.OMITTED),
        ("dag", Phase.FAILED),
        ("steps", Phase.FAILED),
        ("dag", Phase.ERROR),
    ],
)
def test_unavailable_graph_source_never_publishes_partial_outputs(kind, source_phase):
    manifest, source = _availability_workflow(kind)
    if source_phase is Phase.SKIPPED:
        prefix = "tasks" if kind == "dag" else "steps"
        source["when"] = f"{{{{{prefix}.first.status}}}} == Failed"
    elif source_phase is Phase.OMITTED:
        source["depends"] = "first.Failed"
    else:
        source["template"] = "broken"
        broken = _script(
            "broken",
            "from pathlib import Path\nPath('payload').write_text('not published')\nraise SystemExit(4)"
            if source_phase is Phase.FAILED
            else "print('no output file')",
            outputs={"parameters": [{"name": "raw", "valueFrom": {"path": "payload"}}]},
        )
        manifest["spec"]["templates"].append(broken)

    result = run(manifest, executor="in-process")

    assert result.tasks["call.first"].output_parameters == {"raw": "ready"}
    child = result.tasks["call.source"]
    assert child.phase is source_phase
    assert not child.output_parameters
    if source_phase is Phase.ERROR:
        assert child.exit_code == 0
        assert child.message and "raw" in child.message
    call = result.tasks["call"]
    assert not call.output_parameters
    assert call.phase is (Phase.FAILED if source_phase is Phase.FAILED else Phase.ERROR)
    if source_phase in (Phase.SKIPPED, Phase.OMITTED):
        assert call.message and "source" in call.message and "forwarded" in call.message
    assert result.tasks["read"].phase is Phase.OMITTED


@pytest.mark.skipif(os.environ.get("HERA_EXTENSIONS_TEST_DOCKER") != "1", reason="opt-in Docker tests")
def test_nested_graph_can_forward_named_container_outputs():
    manifest, source = _availability_workflow()
    source["template"] = "container-writer"
    manifest["spec"]["templates"].append(
        {
            "name": "container-writer",
            "container": {
                "image": "busybox:1.37",
                "command": ["/bin/sh", "-eu", "-c"],
                "args": ["printf 'in container\\n' >payload"],
            },
            "outputs": {"parameters": [{"name": "raw", "valueFrom": {"path": "payload"}}]},
        }
    )

    result = run(manifest, executor="in-process", container_runtime="docker")

    assert result.succeeded, result.failed_tasks
    assert result.tasks["call"].output_parameters == {"available": "ready", "forwarded": "in container"}
    assert result.tasks["read"].inputs == {"payload": "in container"}


@pytest.mark.parametrize(
    "reference",
    [
        "{{steps.source.outputs.parameters.raw}}",
        "{{tasks.not-local.outputs.parameters.raw}}",
        "{{tasks.source.outputs.parameters.undeclared}}",
        "{{tasks.source.outputs.result}}",
        "{{tasks.source.outputs.artifacts.raw}}",
        "{{tasks.source[0].outputs.parameters.raw}}",
        "{{=tasks.source.outputs.parameters.raw}}",
        "prefix-{{tasks.source.outputs.parameters.raw}}",
        "{{tasks.first.outputs.parameters.raw}}/{{tasks.source.outputs.parameters.raw}}",
    ],
)
def test_graph_export_requires_one_simple_local_named_parameter(reference, tmp_path):
    manifest, _ = _availability_workflow()
    manifest["spec"]["templates"][1]["outputs"]["parameters"][1] = _export("forwarded", reference)

    with pytest.raises(UnsupportedWorkflowError) as caught:
        run(manifest, workdir=tmp_path)

    assert any("outputs.parameters" in issue.location for issue in caught.value.issues)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "change", ["name", "valueFrom", "path", "default", "expression", "globalName", "artifacts", "fanout"]
)
def test_graph_export_rejects_unsupported_declarations(change, tmp_path):
    manifest, source = _availability_workflow()
    outputs = manifest["spec"]["templates"][1]["outputs"]
    parameter = outputs["parameters"][1]
    if change == "name":
        del parameter["name"]
    elif change == "valueFrom":
        del parameter["valueFrom"]
    elif change == "path":
        parameter["valueFrom"] = {"path": "payload"}
    elif change == "default":
        parameter["valueFrom"]["default"] = "fallback"
    elif change == "expression":
        parameter["valueFrom"] = {"expression": "tasks.source.outputs.parameters.raw"}
    elif change == "globalName":
        parameter["globalName"] = "shared"
    elif change == "artifacts":
        outputs["artifacts"] = [{"name": "raw", "from": "{{tasks.source.outputs.artifacts.raw}}"}]
    else:
        source["withItems"] = ["one", "two"]

    with pytest.raises(UnsupportedWorkflowError) as caught:
        run(manifest, workdir=tmp_path)

    assert any("outputs" in issue.location for issue in caught.value.issues)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["dag", "steps"])
@pytest.mark.parametrize("change", ["ordering", "undeclared", "result"])
def test_consumer_binding_still_requires_an_available_named_output(kind, change, tmp_path):
    manifest = _forwarding_workflow(kind)
    main = manifest["spec"]["templates"][0]
    reader = main["dag"]["tasks"][0] if kind == "dag" else main["steps"][1][0]
    if change == "ordering":
        if kind == "dag":
            del reader["depends"]
        else:
            main["steps"][0].append(main["steps"][1].pop(0))
    elif change == "undeclared":
        reader["arguments"] = _arguments(_reference(kind, "full", "local"))
    else:
        prefix = "tasks" if kind == "dag" else "steps"
        reader["arguments"] = _arguments(f"{{{{{prefix}.full.outputs.result}}}}")

    with pytest.raises(UnsupportedWorkflowError) as caught:
        run(manifest, workdir=tmp_path)

    assert any("arguments.parameters" in issue.location for issue in caught.value.issues)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("role", ["entrypoint", "onExit"])
@pytest.mark.parametrize("kind", ["dag", "steps"])
def test_direct_graph_exports_are_rejected_for_workflow_roots(role, kind, tmp_path):
    manifest, _ = _availability_workflow(kind)
    spec = manifest["spec"]
    _, nested, writer, _ = spec["templates"]
    if role == "entrypoint":
        spec["entrypoint"] = "nested"
        spec["templates"] = [nested, writer]
    else:
        spec["onExit"] = "nested"
        main = _script("main", "print('start')")
        spec["templates"] = [main, nested, writer]

    with pytest.raises(UnsupportedWorkflowError) as caught:
        run(manifest, workdir=tmp_path)

    assert any("outputs" in issue.location or issue.location == f"spec.{role}" for issue in caught.value.issues)
    assert not list(tmp_path.iterdir())
