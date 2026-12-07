"""Typed expressions for Helm chart source that emits Argo templates."""

from __future__ import annotations

from abc import ABC
from abc import abstractmethod


class Expression(str, ABC):
    """A template expression represented as Helm chart source."""

    @abstractmethod
    def to_helm(self) -> str:
        """Return the expression as source for a Helm chart."""

    def __copy__(self) -> Expression:
        """Return this immutable expression unchanged when copied."""
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> Expression:
        """Return this immutable expression unchanged when deep-copied by Hera."""
        memo[id(self)] = self
        return self


class HelmExpression(Expression):
    """A Helm expression, padded with one space inside each delimiter."""

    def __new__(cls, expression: str) -> HelmExpression:
        body = expression.strip()
        return super().__new__(cls, f"{{{{ {body} }}}}")

    def to_helm(self) -> str:
        """Return this Helm expression in chart source."""
        return str(self)


class ArgoExpression(Expression):
    """An Argo expression escaped from Helm evaluation."""

    def __new__(cls, expression: str) -> ArgoExpression:
        body = expression.strip()
        return super().__new__(cls, "{{ `" + "{{" + body + "}}" + "` }}")

    def to_helm(self) -> str:
        """Return Helm source that renders the Argo expression as literal text."""
        return str(self)
