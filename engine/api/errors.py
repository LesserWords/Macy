"""Plain-language JSON error envelope and domain exception mapping (ADR-036)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from engine import services
from engine.passwords import PasswordLengthError
from engine.pipeline import ActiveRunExistsError

logger = logging.getLogger(__name__)


class PlainAPIError(Exception):
    """Structured plain-language API error without stack traces."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        user_message: str,
        recovery_hint: str,
    ) -> None:
        super().__init__(user_message)
        self.status_code = status_code
        self.code = code
        self.user_message = user_message
        self.recovery_hint = recovery_hint

    def to_payload(self) -> dict[str, Any]:
        """Return JSON-serializable plain-language error payload."""
        return {
            "code": self.code,
            "user_message": self.user_message,
            "recovery_hint": self.recovery_hint,
        }


def _message(exc: Exception) -> str:
    """Return the text of an error; a validation error names its fields and not the values."""
    if not isinstance(exc, ValidationError):
        return str(exc)
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())


def _permission_denied(exc: PermissionError) -> PlainAPIError:
    if isinstance(exc, services.SharedSourceReadOnly):
        message = "This source is shared, so a workspace cannot edit it."
        hint = "Switch it off for your workspace and add your own source."
    else:
        message = "You do not have permission to perform this action."
        hint = "Ask a workspace admin to verify your workspace access and role."
    return PlainAPIError(
        status_code=403, code="PERMISSION_DENIED", user_message=message, recovery_hint=hint
    )


def map_domain_exception(exc: Exception) -> PlainAPIError:
    """Translate domain/service exceptions into marketer-friendly API errors."""
    if isinstance(exc, PlainAPIError):
        return exc
    if isinstance(exc, services.MCP_BUDGET_EXCEPTIONS):
        return PlainAPIError(
            status_code=402,
            code="BUDGET_CAP_EXCEEDED",
            user_message="Your monthly or run budget cap has been reached.",
            recovery_hint="Raise your campaign budget cap in Settings or wait for the next cycle.",
        )
    if isinstance(exc, services.DraftChanged):
        return PlainAPIError(
            status_code=409,
            code="DRAFT_CHANGED",
            user_message="Someone saved this draft after the AI read it.",
            recovery_hint=(
                "Reload the draft, compare it with the proposal and accept it again."
                if isinstance(exc, services.ProposalDraftChanged)  # #221: a chat proposal
                else "Run the action again so the AI reads the saved text."
            ),
        )
    if isinstance(exc, ActiveRunExistsError):
        return PlainAPIError(
            status_code=409,
            code="RUN_ALREADY_ACTIVE",
            user_message="A run is already queued or running for this campaign.",
            recovery_hint="Wait for it to finish, then start a new run.",
        )
    if isinstance(exc, services.AiProposalConflict):
        return PlainAPIError(
            status_code=409,
            code="PROPOSAL_CONFLICT",
            user_message=str(exc),
            recovery_hint="Reload the draft, compare the text and try again.",
        )
    if isinstance(exc, services.CapabilityDisabled):
        return PlainAPIError(
            status_code=403,
            code="CAPABILITY_DISABLED",
            user_message="This feature is switched off for your workspace.",
            recovery_hint="Ask a workspace admin to turn it on in Settings.",
        )
    if isinstance(exc, PermissionError):
        return _permission_denied(exc)
    if isinstance(exc, services.SafeHTTPError):
        # Fixed text: the host, its IPs and DNS errors stay on the server.
        return PlainAPIError(
            status_code=400,
            code="UNSAFE_URL",
            user_message="Macy cannot fetch that address.",
            recovery_hint="Use a public HTTPS address of your own site.",
        )
    if isinstance(exc, LookupError):
        return PlainAPIError(
            status_code=404,
            code="NOT_FOUND",
            user_message="The requested item could not be found.",
            recovery_hint="Refresh the page and try again.",
        )
    return _bad_request(exc)


def _brief_repair(exc: services.UnknownBriefFormatError) -> tuple[str, str]:
    """Code and Studio repair of a brief with an unknown format."""
    tab = "Open the Brief tab of the draft"
    if exc.new_brief_id:
        hint = f"{tab} and click Write draft to write a new draft from the new brief."
        return "BRIEF_FORMAT_REPAIRED", hint
    write = "Then click Write draft: this draft keeps its old brief."
    if not exc.draft:
        write = "Then click Write draft."
    return "BRIEF_FORMAT_UNKNOWN", f"{tab}, choose a format and click Regenerate. {write}"


def _bad_request(exc: Exception) -> PlainAPIError:
    """A refused request; a brief with an unknown format names the Studio repair (#329)."""
    code, hint = "INVALID_REQUEST", "Check your input values and try again."
    if isinstance(exc, services.UnknownBriefFormatError):
        code, hint = _brief_repair(exc)
    elif isinstance(exc, PasswordLengthError):
        code = "PASSWORD_LENGTH"
    return PlainAPIError(
        status_code=400,
        code=code,
        user_message=_message(exc) or "Invalid request.",
        recovery_hint=hint,
    )


async def plain_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """FastAPI exception handler returning plain-language JSON error envelopes."""
    mapped = map_domain_exception(exc)
    return JSONResponse(status_code=mapped.status_code, content=mapped.to_payload())


async def request_validation_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Name each refused field and the reason; the answer does not repeat the request body."""
    errors = exc.errors() if isinstance(exc, RequestValidationError) else ()
    detail = [{key: error[key] for key in ("loc", "msg", "type")} for error in errors]
    return JSONResponse(status_code=422, content={"detail": detail})


# psycopg refuses a text value; PostgreSQL refuses the same character inside JSON.
_NUL_ERRORS = ("NUL (0x00)", "\\u0000")


async def unsaved_text_handler(request: Request, exc: Exception) -> JSONResponse:
    """Answer 400 for a NUL character, which PostgreSQL cannot store; other errors stay errors."""
    if any(text in str(exc) for text in _NUL_ERRORS):
        # The text can also come from the server, such as a model answer: leave a trace.
        # The path itself can hold the text, so log the route template.
        route = getattr(request.scope.get("route"), "path", "(no route template)")
        logger.warning("NUL character refused: %s %s", request.method, route)
        msg = "The text has a character that cannot be saved (NUL). Remove it."
        return await plain_error_handler(request, ValueError(msg))
    raise exc
