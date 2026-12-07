"""Offline checks for common Kubernetes ObjectMeta constraints."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from hera_extensions.validation.issues import Issue

DNS1123_LABEL = re.compile(r"^[a-z0-9](?:[-a-z0-9]*[a-z0-9])?$")
DNS1123_SUBDOMAIN = re.compile(r"^[a-z0-9](?:[-a-z0-9]*[a-z0-9])?(?:\.[a-z0-9](?:[-a-z0-9]*[a-z0-9])?)*$")
QUALIFIED_NAME = re.compile(r"^[A-Za-z0-9](?:[-A-Za-z0-9_.]*[A-Za-z0-9])?$")
LABEL_VALUE = QUALIFIED_NAME
DNS1123_LABEL_MAX_LENGTH = 63
DNS1123_SUBDOMAIN_MAX_LENGTH = 253
QUALIFIED_NAME_MAX_LENGTH = 63
ANNOTATIONS_MAX_BYTES = 256 * 1024


def validate_kubernetes_metadata(manifest: Mapping[str, Any]) -> list[Issue]:
    """Validate Kubernetes ObjectMeta name, namespace, labels, and annotations."""
    issues: list[Issue] = []
    raw_metadata = manifest.get("metadata", {})
    if not isinstance(raw_metadata, Mapping):
        return issues
    metadata = raw_metadata

    name = metadata.get("name")
    generate_name = metadata.get("generateName")
    has_name = name is not None and name != ""
    has_generate_name = generate_name is not None and generate_name != ""
    if not has_name and not has_generate_name:
        _issue(issues, "metadata.name", "Kubernetes requires name or generateName")
    if has_name:
        if not isinstance(name, str):
            _issue(issues, "metadata.name", "Kubernetes object name must be a string")
        else:
            _validate_dns_subdomain(issues, "metadata.name", name)
    if has_generate_name:
        if not isinstance(generate_name, str):
            _issue(issues, "metadata.generateName", "Kubernetes generateName must be a string")
        else:
            _validate_dns_subdomain(issues, "metadata.generateName", generate_name, prefix=True)

    namespace = metadata.get("namespace")
    if namespace not in (None, ""):
        if not isinstance(namespace, str) or not _valid_dns_label(namespace):
            _issue(
                issues,
                "metadata.namespace",
                f"Kubernetes namespace must be a DNS label of at most {DNS1123_LABEL_MAX_LENGTH} characters",
            )

    labels = metadata.get("labels", {})
    if isinstance(labels, Mapping):
        for key, value in labels.items():
            location = f"metadata.labels[{key}]"
            if not isinstance(key, str) or not _valid_qualified_name(key):
                _issue(issues, location, "Kubernetes label key must be a qualified name")
            if not isinstance(value, str) or not _valid_label_value(value):
                _issue(
                    issues, location, "Kubernetes label value must be empty or a valid value of at most 63 characters"
                )
    elif labels is not None:
        _issue(issues, "metadata.labels", "Kubernetes labels must be a string map")

    annotations = metadata.get("annotations", {})
    if isinstance(annotations, Mapping):
        annotation_bytes = 0
        for key, value in annotations.items():
            location = f"metadata.annotations[{key}]"
            if not isinstance(key, str) or not _valid_qualified_name(key.lower() if isinstance(key, str) else ""):
                _issue(issues, location, "Kubernetes annotation key must be a qualified name")
            if not isinstance(value, str):
                _issue(issues, location, "Kubernetes annotation value must be a string")
            else:
                annotation_bytes += len(str(key).encode("utf-8")) + len(value.encode("utf-8"))
        if annotation_bytes > ANNOTATIONS_MAX_BYTES:
            _issue(issues, "metadata.annotations", "Kubernetes annotations must not exceed 256 KiB")
    elif annotations is not None:
        _issue(issues, "metadata.annotations", "Kubernetes annotations must be a string map")

    return issues


def _validate_dns_subdomain(issues: list[Issue], location: str, value: str, *, prefix: bool = False) -> None:
    candidate = value[:-2] + "a" if prefix and len(value) > 1 and value.endswith("-") else value
    if len(value.encode("utf-8")) > DNS1123_SUBDOMAIN_MAX_LENGTH or not DNS1123_SUBDOMAIN.fullmatch(candidate):
        name_kind = "generated-name prefix" if prefix else "object name"
        _issue(
            issues,
            location,
            f"Kubernetes {name_kind} must be a lowercase DNS subdomain "
            f"of at most {DNS1123_SUBDOMAIN_MAX_LENGTH} characters",
        )


def _valid_dns_label(value: str) -> bool:
    return len(value.encode("utf-8")) <= DNS1123_LABEL_MAX_LENGTH and DNS1123_LABEL.fullmatch(value) is not None


def _valid_qualified_name(value: str) -> bool:
    if value.count("/") > 1:
        return False
    prefix, separator, name = value.partition("/")
    if separator and not _valid_dns_subdomain(prefix):
        return False
    return len(name.encode("utf-8")) <= QUALIFIED_NAME_MAX_LENGTH and QUALIFIED_NAME.fullmatch(name) is not None


def _valid_dns_subdomain(value: str) -> bool:
    return len(value.encode("utf-8")) <= DNS1123_SUBDOMAIN_MAX_LENGTH and DNS1123_SUBDOMAIN.fullmatch(value) is not None


def _valid_label_value(value: str) -> bool:
    return len(value.encode("utf-8")) <= QUALIFIED_NAME_MAX_LENGTH and (
        not value or LABEL_VALUE.fullmatch(value) is not None
    )


def _issue(issues: list[Issue], location: str, message: str) -> None:
    issues.append(Issue(source="kubernetes", check="object_metadata", location=location, message=message))
