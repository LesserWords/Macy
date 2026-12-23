"""One loader for YAML text that a caller sends: plain values, limited size and depth."""

from __future__ import annotations

from typing import Any

import yaml
from frontmatter.default_handlers import SafeLoader

MAX_YAML_CHARS = 100_000
MAX_YAML_DEPTH = 10  # lists and maps inside each other; Macy writes 5
MAX_NUMBER_CHARS = 999
_NUMBER_TAGS = ("tag:yaml.org,2002:int", "tag:yaml.org,2002:float")
_RESOLVER: Any = yaml.resolver.Resolver()

# PyYAML raises these for a value that does not fit its type.
_VALUE_ERRORS = (ValueError, ArithmeticError, LookupError, AttributeError, TypeError)


class PlainYAMLError(ValueError):
    """The YAML text breaks a rule; the message names the rule, not the value."""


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
        depth += isinstance(event, yaml.CollectionStartEvent)
        depth -= isinstance(event, yaml.CollectionEndEvent)
        if depth > MAX_YAML_DEPTH:
            msg = f"{name} has more than {MAX_YAML_DEPTH} levels."
            raise PlainYAMLError(msg)


def load_plain_yaml(text: str, *, name: str) -> Any:
    """Load YAML without anchors, aliases or tags; the checks run before a value is built."""
    if len(text) > MAX_YAML_CHARS:
        msg = f"{name} is longer than {MAX_YAML_CHARS} characters."
        raise PlainYAMLError(msg)
    try:
        _check_events(text, name)
        return yaml.load(text, Loader=SafeLoader)  # noqa: S506 - a safe loader
    except PlainYAMLError:
        raise
    except (yaml.YAMLError, RecursionError, *_VALUE_ERRORS) as exc:
        mark = getattr(exc, "problem_mark", None)
        line = f" (line {mark.line + 1})" if mark is not None else ""
        msg = f'{name} is not valid{line}. Put a value that contains ": " in quotes.'
        raise PlainYAMLError(msg) from None
