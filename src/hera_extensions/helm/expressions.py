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
        return cls._from_body(expression.strip())

    @classmethod
    def _from_body(cls, body: str) -> ArgoExpression:
        if "`" in body:
            # Join raw string pieces with a quoted backtick between them.
            return super().__new__(cls, "{{ print `{{" + body.replace("`", '` "`" `') + "}}` }}")
        return super().__new__(cls, "{{ `" + "{{" + body + "}}" + "` }}")

    @classmethod
    def from_tag(cls, tag: str) -> ArgoExpression:
        """Create a Helm-safe expression from one complete, nonempty Argo template tag."""
        value = str(tag).strip()
        if not value.startswith("{{") or not value.endswith("}}"):
            raise ValueError("Argo tag must start with '{{' and end with '}}'")
        closing_delimiter = value.find("}}", 2)
        if closing_delimiter != len(value) - 2:
            raise ValueError("Argo tag must contain exactly one template tag")
        body = value[2:closing_delimiter]
        if not body.strip():
            raise ValueError("Argo tag must contain a non-empty expression")
        return cls._from_body(body)
