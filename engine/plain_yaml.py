"""One loader for YAML text that a caller sends: plain values, limited size and depth."""

from __future__ import annotations

import re
from typing import Any

import yaml
from frontmatter.default_handlers import SafeLoader

MAX_YAML_CHARS = 100_000
MAX_YAML_DEPTH = 10  # lists and maps inside each other; Macy writes 5
MAX_NUMBER_CHARS = 999
UNSAVABLE_RE = re.compile("[\0\ud800-\udfff]")  # NUL and half of a character pair
_NUMBER_TAGS = ("tag:yaml.org,2002:int", "tag:yaml.org,2002:float")
_RESOLVER: Any = yaml.resolver.Resolver()

# PyYAML raises these for a value that does not fit its type.
_SYNTAX_ERRORS = (yaml.scanner.ScannerError, yaml.parser.ParserError)
_VALUE_ERRORS = (ValueError, ArithmeticError, LookupError, AttributeError, TypeError)


class PlainYAMLError(ValueError):
    """The YAML text breaks a rule; the message names the rule, not the value."""


class _SameKeyError(ValueError):
    """A map has a key two times."""


class _PlainLoader(SafeLoader):  # type: ignore[misc, valid-type]
    """The safe loader, but a key can occur only once in a map."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        mapping: dict[Any, Any] = super().construct_mapping(node, deep=deep)
        if len(mapping) < len(node.value):
            raise _SameKeyError
        return mapping


def _is_long_number(event: yaml.Event) -> bool:
    """Tell if PyYAML reads a long text as a number; the time for that grows with its square."""
    if not isinstance(event, yaml.ScalarEvent) or len(event.value) <= MAX_NUMBER_CHARS:
        return False
    return _RESOLVER.resolve(yaml.ScalarNode, event.value, event.implicit) in _NUMBER_TAGS


def _check_events(text: str, name: str) -> None:
    depth = 0
    for event in yaml.parse(text, Loader=SafeLoader):  # the same parser as the load
        if getattr(event, "anchor", None):
            msg = f"{name} cannot use YAML anchors (&) or aliases (*)."
            raise PlainYAMLError(msg)
        if getattr(event, "tag", None):
            msg = f"{name} cannot use YAML tags (!)."
            raise PlainYAMLError(msg)
        if _is_long_number(event):
            msg = f"{name} has a number that is too long."
            raise PlainYAMLError(msg)
        if isinstance(event, yaml.ScalarEvent) and UNSAVABLE_RE.search(event.value):
            msg = f"{name} has a character that Macy cannot save."
            raise PlainYAMLError(msg)
        depth += isinstance(event, yaml.CollectionStartEvent)
        depth -= isinstance(event, yaml.CollectionEndEvent)
        if depth > MAX_YAML_DEPTH:
            msg = f"{name} has more than {MAX_YAML_DEPTH} levels."
            raise PlainYAMLError(msg)


def _error_place(exc: Exception) -> str:
    """Say where YAML is wrong; an open quote or bracket is found later than it starts."""
    end, start = getattr(exc, "problem_mark", None), getattr(exc, "context_mark", None)
    if end is None:
        return ": a date, a number or a character in it is not valid"
    if start is None:
        return f" (line {end.line + 1})"
    part = f"the part that starts at line {start.line + 1}, column {start.column + 1}"
    return f" (line {end.line + 1}, in {part})"


def load_plain_yaml(text: str, *, name: str) -> Any:
    """Load YAML without anchors, aliases or tags; the checks run before a value is built."""
    if len(text) > MAX_YAML_CHARS:
        msg = f"{name} is longer than {MAX_YAML_CHARS} characters."
        raise PlainYAMLError(msg)
    try:
        _check_events(text, name)
        return yaml.load(text, Loader=_PlainLoader)  # noqa: S506 - a safe loader
    except PlainYAMLError:
        raise
    except _SameKeyError:
        msg = f"{name} has the same key twice in one map."
        raise PlainYAMLError(msg) from None
    except (yaml.YAMLError, RecursionError, *_VALUE_ERRORS) as exc:
        hint = (
            ' Put a value that contains ": " in quotes.' if isinstance(exc, _SYNTAX_ERRORS) else ""
        )
        msg = f"{name} is not valid{_error_place(exc)}.{hint}"
        raise PlainYAMLError(msg) from None
