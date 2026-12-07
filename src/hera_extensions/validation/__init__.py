"""Offline Argo and Kubernetes metadata checks."""

from collections.abc import Mapping
from typing import Any

from hera_extensions.validation.issues import Issue
from hera_extensions.validation.kubernetes import validate_kubernetes_metadata
from hera_extensions.validation.settings import ValidationSettings
from hera_extensions.validation.workflow import WorkflowValidator


def validate_argo(
    manifest: Mapping[str, Any],
    settings: ValidationSettings | None = None,
) -> list[Issue]:
    """Return static Argo Workflow findings without contacting an Argo server.

    This checks a local subset of Argo server rules. A clean result does not
    prove that a Kubernetes API server or cluster admission policy will accept
    the Workflow.

    Args:
        manifest: An Argo Workflow manifest mapping.
        settings: Argo check groups to run; the Kubernetes metadata setting is ignored.

    Returns:
        Findings with Argo field paths and stable check-group identifiers.
    """
    resolved_settings = ValidationSettings() if settings is None else settings
    checker = WorkflowValidator(manifest, resolved_settings)
    checker.check()
    return checker.issues


def validate_kubernetes(
    manifest: Mapping[str, Any],
    settings: ValidationSettings | None = None,
) -> list[Issue]:
    """Return static Kubernetes ObjectMeta findings without contacting a cluster.

    Args:
        manifest: An Argo Workflow manifest mapping.
        settings: Shared settings; only `kubernetes_metadata` applies.

    Returns:
        Kubernetes ObjectMeta findings with field paths and stable check-group identifiers.
    """
    resolved_settings = ValidationSettings() if settings is None else settings
    if not resolved_settings.kubernetes_metadata or not isinstance(manifest, Mapping):
        return []
    return validate_kubernetes_metadata(manifest)


def validate(
    manifest: Mapping[str, Any],
    settings: ValidationSettings | None = None,
) -> list[Issue]:
    """Return all static Argo and Kubernetes findings without contacting a server.

    Args:
        manifest: An Argo Workflow manifest mapping.
        settings: Check groups to run; all groups are enabled by default.

    Returns:
        Argo and Kubernetes findings with source, field path, and check-group identifiers.
    """
    resolved_settings = ValidationSettings() if settings is None else settings
    return [
        *validate_argo(manifest, resolved_settings),
        *validate_kubernetes(manifest, resolved_settings),
    ]


__all__ = ["Issue", "ValidationSettings", "validate", "validate_argo", "validate_kubernetes"]
