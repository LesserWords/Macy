"""Tell plugin credentials from settings that people may see (ADR-008)."""

import re
from decimal import Decimal
from types import UnionType
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from pydantic import BaseModel, SecretStr, ValidationError

from engine.integrations.registry import IntegrationMisconfigured, discover_plugins

_CREDENTIAL_NAME = re.compile(
    r"(access|account|api|signing)_?key|(^|_)key$|authorization|bearer|connection_string|cookie"
    r"|credential|pass(word|phrase|wd)|private|secret|service_account|token"
    r"|(^|_)(auth|dsn|jwt|pwd)(_|$)"
)
_CONTROL_CHARACTER = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_VALUE_TYPES = (bool, int, float, Decimal, type(None))


class InvalidSettings(IntegrationMisconfigured):
    """Settings that a plugin refuses. The text names the fields, never their values."""


class SettingRule(ValueError):
    """A rule that a validator of a plugin gives. Its text never holds a value that was sent."""


def _types(annotation: Any) -> tuple[Any, ...]:
    """The members of a union, or the type itself."""
    if get_origin(annotation) is Annotated:
        return _types(get_args(annotation)[0])
    if get_origin(annotation) in (Union, UnionType):
        return tuple(t for member in get_args(annotation) for t in _types(member))
    return (annotation,)


def secret_fields(settings_cls: type[BaseModel]) -> set[str]:
    """Names of the settings that a plugin types as `SecretStr`."""
    return {n for n, f in settings_cls.model_fields.items() if SecretStr in _types(f.annotation)}


def _password_fields(settings_cls: type[BaseModel]) -> set[str]:
    """Names of the settings that the schema marks with `format: password`."""
    return {
        name
        for name, spec in settings_cls.model_json_schema().get("properties", {}).items()
        if any(part.get("format") == "password" for part in (spec, *spec.get("anyOf", ())))
    }


def untyped_credentials(plugin_cls: type[Any]) -> set[str]:
    """Settings with a credential-like name or a password format that are not `SecretStr`.

    A plugin lists the names that hold no credential in `plain_settings`.
    """
    named = {
        name
        for name, field in plugin_cls.Settings.model_fields.items()
        if _CREDENTIAL_NAME.search(name.lower())
        and not all(
            t in (SecretStr, *_VALUE_TYPES) or get_origin(t) is Literal
            for t in _types(field.annotation)
        )
    } - set(getattr(plugin_cls, "plain_settings", ()))
    return named | (_password_fields(plugin_cls.Settings) - secret_fields(plugin_cls.Settings))


def _reason(error: Any) -> str:
    """The text of Pydantic or of a `SettingRule`. Another text of a plugin can repeat the value.

    Only a built-in error has a `url`: a `PydanticCustomError` has none, whatever its type name.
    """
    raised = error.get("ctx", {}).get("error")
    if isinstance(raised, SettingRule):
        return str(raised)
    repeats = ("value_error", "assertion_error", "union_tag_invalid")
    built_in = "url" in error and error["type"] not in repeats
    return str(error["msg"]) if built_in else "refused by the plugin"


def validate_settings(settings_cls: type[BaseModel], values: dict[str, Any]) -> BaseModel:
    """Build the settings of a plugin; an error does not repeat what was stored or sent."""
    try:
        return settings_cls.model_validate(values)
    except ValidationError as exc:
        problems = [
            f"{'.'.join(map(str, e['loc']))}: {_reason(e)}" for e in exc.errors(include_url=True)
        ]
    raise InvalidSettings(f"Invalid settings: {'; '.join(problems)}")


def checked_secrets(plugin_cls: type[Any], secrets: dict[str, Any]) -> dict[str, Any]:
    """Drop one line break at the end of a paste; refuse other control characters in a secret.

    A plugin lists the secrets that have lines, such as a JSON file, in `multiline_secrets`.
    """
    multiline = getattr(plugin_cls, "multiline_secrets", ())
    cleaned = {
        name: re.sub(r"(\r\n|\r|\n)\Z", "", value) if isinstance(value, str) else value
        for name, value in secrets.items()
    }
    for name, value in cleaned.items():
        text = re.sub(r"[\t\r\n]", "", str(value)) if name in multiline else str(value)
        if _CONTROL_CHARACTER.search(text):
            raise InvalidSettings(
                f"Invalid settings: {name}: has a line break or another control character. "
                "Copy only the key and enter it again"
            )
    return cleaned


def sendable_key(key: str) -> str:
    """Refuse a key that a header cannot hold: the error of the AI client would repeat it."""
    if key.isascii() and key.isprintable() and key == key.strip():
        return key
    raise IntegrationMisconfigured(
        "The key of the AI app has a line break, a space at its start or end, or a character that "
        "HTTP refuses. An admin must save the app again with a corrected key."
    )


def split_credentials(
    settings: dict[str, Any], names: set[str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split settings into those to show and the credentials among them that have a value."""
    shown = {key: value for key, value in settings.items() if key not in names}
    return shown, {key: value for key, value in settings.items() if key in names and value}


def split_row(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The row with only the settings that its plugin declares, and the credentials among them.

    Without the plugin, nobody can tell which settings are credentials, so none are shown.
    """
    plugin_cls = discover_plugins(row["port"]).get(row["port"], {}).get(row["plugin"])
    if plugin_cls is None:
        return {**row, "settings": {}}, {}
    fields = plugin_cls.Settings.model_fields
    declared = {key: value for key, value in (row.get("settings") or {}).items() if key in fields}
    hidden = secret_fields(plugin_cls.Settings) | untyped_credentials(plugin_cls)
    shown, credentials = split_credentials(declared, hidden)
    return {**row, "settings": shown}, credentials
