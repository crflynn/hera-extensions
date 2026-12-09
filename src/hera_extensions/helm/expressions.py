"""Typed expressions for Helm chart source that emits Argo templates."""

from __future__ import annotations


class Expression(str):
    """A template expression represented as Helm chart source."""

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


class ArgoExpression(Expression):
    """An Argo expression escaped from Helm evaluation."""

    def __new__(cls, expression: str) -> ArgoExpression:
        body = expression.strip()
        if "`" in body:
            # Join raw string pieces with a quoted backtick between them.
            return super().__new__(cls, "{{ print `{{" + body.replace("`", '` "`" `') + "}}` }}")
        return super().__new__(cls, "{{ `" + "{{" + body + "}}" + "` }}")
