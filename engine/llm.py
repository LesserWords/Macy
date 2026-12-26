"""Structured LLM call helper with Instructor, OpenRouter caching, retries, and usage logging.

Implements ADR-002, ADR-007, and ADR-016.
"""

import functools
import json
import logging
import time
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any, cast

import openai
import psycopg
from instructor.core.exceptions import InstructorRetryException
from pydantic import BaseModel, ValidationError

from engine import budget, db
from engine.integrations import registry
from engine.integrations.fakes import FakeLLM
from engine.integrations.openai_compat import UniversalOpenAILLM
from engine.integrations.openrouter import OpenRouterLLM
from engine.integrations.ports import LLMPort

logger = logging.getLogger(__name__)

DEFAULT_REASONING_STAGES: set[str] = {"write", "evaluate"}


def build_openrouter_call_params(  # noqa: PLR0913
    *,
    prompt: str,
    input_data: BaseModel | dict[str, Any] | str,
    run_id: uuid.UUID | None = None,
    stage: str = "research",
    model: str = "anthropic/claude-haiku-5.5",
    data_policy: str = "deny",
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """Construct messages with stable cached prefix and OpenRouter routing metadata."""
    user_str = (
        input_data.model_dump_json()
        if isinstance(input_data, BaseModel)
        else (json.dumps(input_data) if isinstance(input_data, dict) else input_data)
    )

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": [
                {
                    "type": "text",
                    "text": prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
        },
        {"role": "user", "content": user_str},
    ]

    extra_body: dict[str, Any] = {
        "provider": {
            "require_parameters": True,
            "data_collection": data_policy,
        },
        "usage": {"include": True},  # ADR-016: every row carries the provider cost
    }
    if run_id is not None:
        extra_body["session_id"] = str(run_id)

    effort = reasoning_effort or ("high" if stage in DEFAULT_REASONING_STAGES else None)
    if effort:
        extra_body["reasoning_effort"] = effort

    return {
        "model": model,
        "messages": messages,
        "extra_body": extra_body,
    }


def _extract_cost_and_tokens(
    completion: Any,
) -> tuple[Decimal | None, int, int, int, str | None]:
    usage = getattr(completion, "usage", None)
    cost: float | None = None
    input_tokens = 0
    output_tokens = 0
    cached_tokens = 0
    generation_id = getattr(completion, "id", None)

    if usage is not None:
        cost = getattr(usage, "cost", None)
        if cost is None and hasattr(usage, "model_extra") and usage.model_extra:
            cost = usage.model_extra.get("cost")

        input_tokens = getattr(usage, "prompt_tokens", 0) or 0
        output_tokens = getattr(usage, "completion_tokens", 0) or 0
        if hasattr(usage, "prompt_tokens_details") and usage.prompt_tokens_details:
            cached_tokens = getattr(usage.prompt_tokens_details, "cached_tokens", 0) or 0

    cost_usd = Decimal(str(cost)).quantize(Decimal("0.000001")) if cost is not None else None
    return cost_usd, input_tokens, output_tokens, cached_tokens, generation_id


def _execute_non_openrouter[T: BaseModel](
    model_cls: type[T],
    prompt: str,
    max_retries: int,
    send: Callable[[int, str], dict[str, Any]],
) -> T:
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        feedback_prompt = prompt
        if attempt > 0 and last_error:
            feedback_prompt += f"\nValidation error in previous attempt: {last_error}"

        try:
            return model_cls.model_validate(send(attempt, feedback_prompt))
        except InstructorRetryException as e:
            if not e.failed_attempts:  # provider error, not a bad answer: do not re-ask
                raise
            last_error = e
        except ValidationError as e:
            last_error = e

    if last_error is not None:
        raise last_error
    msg = f"Failed to complete structured call for {model_cls.__name__}"
    raise RuntimeError(msg)


# ponytail: one ceiling for every model (US$ 150 per million tokens) and a US$ 0.01 floor
# per call; a per-model price table if estimates ever matter beyond stopping the run.
_UNKNOWN_COST_USD_PER_TOKEN = Decimal("0.000150")
_UNKNOWN_COST_FLOOR_USD = Decimal("0.010000")


def estimate_unknown_cost(tokens: int) -> Decimal:
    """Ceiling estimate for a paid reply without a cost, so the caps count it (ADR-016)."""
    return max(
        (Decimal(tokens) * _UNKNOWN_COST_USD_PER_TOKEN).quantize(Decimal("0.000001")),
        _UNKNOWN_COST_FLOOR_USD,
    )


# The provider-cost path has no price before the reply: check that spend is still under
# each cap with the smallest ledger amount (ADR-016).
_REQUEST_FLOOR_USD = Decimal("0.000001")


class UnknownLLMCost(ValueError):
    """A provider that reports its cost sent none; the row is kept and the run must stop."""


class UnmeteredLLMCall(ValueError):
    """A priced LLM call without a connection and workspace to cap and record it (ADR-016)."""


# Errors that must reach the run: per-item handlers re-raise them instead of recording a
# failed item (ADR-016).
STOP_RUN_ERRORS = (UnknownLLMCost, budget.BudgetCapReached, budget.MonthlyCapReached)

# Auth, payment and rate errors: no re-ask, no JSON fallback (ADR-016). Other 4xx (400, 404
# when no endpoint supports strict schema) keep the JSON fallback (ADR-007).
_PROVIDER_ERROR_CODES = frozenset({401, 402, 403, 429})


def _is_provider_error(exc: Exception) -> bool:
    cause = exc.__cause__ if isinstance(exc, InstructorRetryException) else exc
    if isinstance(cause, openai.APIStatusError):
        return cause.status_code in _PROVIDER_ERROR_CODES or cause.status_code >= 500  # noqa: PLR2004
    return isinstance(cause, openai.APIConnectionError)


def _execute_openrouter[T: BaseModel](  # noqa: PLR0913
    adapter: OpenRouterLLM,
    target_model: str,
    model_cls: type[T],
    call_params: dict[str, Any],
    max_retries: int,
    charge: Callable[[Any, dict[str, Any]], None],
    before_request: Callable[[], None],
) -> tuple[T, Any]:
    before_request()  # ADR-016: no request starts past a cap
    try:
        raw_result = adapter.instructor_client.chat.completions.create_with_completion(
            model=target_model,
            response_model=model_cls,
            messages=call_params["messages"],
            max_retries=max_retries,
            extra_body=call_params["extra_body"],
        )
        return cast(tuple[T, Any], raw_result)
    except Exception as exc:  # Fallback to JSON mode (ADR-007)
        failed = getattr(exc, "failed_attempts", None)
        if failed:  # instructor sums usage over attempts into the last completion
            charge(failed[-1].completion, {"error": type(failed[-1].exception).__name__})
        if _is_provider_error(exc):
            raise
        logger.warning(
            "Structured call failed for %s (%s); using JSON fallback",
            target_model,
            type(exc).__name__,
        )
    before_request()
    schema_message: Any = {
        "role": "user",
        "content": (
            "Reply with only a JSON object matching this JSON Schema:\n"
            f"{json.dumps(model_cls.model_json_schema())}"
        ),
    }
    json_resp = adapter.client.chat.completions.create(
        model=target_model,
        messages=[*call_params["messages"], schema_message],
        response_format={"type": "json_object"},
        extra_body=call_params["extra_body"],
    )
    content = (
        json_resp.choices[0].message.content
        if json_resp.choices and json_resp.choices[0].message
        else "{}"
    )
    try:
        return model_cls.model_validate_json(content or "{}"), json_resp
    except ValidationError as exc:
        charge(json_resp, {"error": type(exc).__name__})
        raise


def _persist_usage_and_payload(  # noqa: PLR0913
    conn: psycopg.Connection[Any],
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID | None,
    stage: str,
    vendor: str,
    model: str,
    cost_usd: Decimal,
    latency_ms: int,
    prompt_version: str | None,
    raw_completion: Any,
    request_payload: dict[str, Any],
    response_payload: dict[str, Any],
    reports_real_cost: bool = False,
    entity: tuple[str, uuid.UUID] | None = None,
) -> None:
    cost_calc, in_toks, out_toks, cached_toks, gen_id = _extract_cost_and_tokens(raw_completion)
    cost_missing = reports_real_cost and cost_calc is None
    final_cost = cost_calc if reports_real_cost and cost_calc is not None else cost_usd
    if cost_missing:
        # Keep tokens and generation id for reconciliation, record a ceiling estimate so the
        # caps count it, then stop the run (ADR-016).
        final_cost = estimate_unknown_cost(in_toks + out_toks)
        response_payload = {**response_payload, "error": "usage.cost missing; cost estimated"}
    usage_id = db.record_usage(
        conn,
        workspace_id=workspace_id,
        run_id=run_id,
        stage=stage,
        kind="llm",
        vendor=vendor,
        model=model,
        generation_id=gen_id,
        input_tokens=in_toks,
        output_tokens=out_toks,
        cached_tokens=cached_toks,
        cost_usd=final_cost,
        latency_ms=latency_ms,
        prompt_version=prompt_version,
        entity_type=entity[0] if entity else None,
        entity_id=entity[1] if entity else None,
    )
    db.record_llm_payload(
        conn,
        workspace_id=workspace_id,
        usage_id=usage_id,
        request=request_payload,
        response=response_payload,
    )
    if cost_missing:
        msg = (
            f"{vendor} returned no usage.cost for generation {gen_id}; "
            "the row keeps its tokens, the run stops (ADR-016)"
        )
        raise UnknownLLMCost(msg)


def _resolve_local_adapter(
    conn: psycopg.Connection[Any] | None, workspace_id: uuid.UUID | None
) -> LLMPort:
    """The workspace `llm_local` adapter, on a local host; never falls back to `llm` (ADR-047)."""
    from engine.integrations.config import plugin_config
    from engine.integrations.openai_compat import require_local_llm_url
    from engine.integrations.registry import IntegrationMissing

    if conn is None or workspace_id is None:
        msg = "The local AI app needs a workspace"
        raise ValueError(msg)
    try:
        plugin_cls, settings_obj = plugin_config(conn, workspace_id=workspace_id, port="llm_local")
    except IntegrationMissing as exc:
        msg = "Local AI is not set up: an admin must save an llm_local app first"
        raise ValueError(msg) from exc
    values = settings_obj.model_dump()
    if Decimal(values["unit_cost_usd"]) > 0:
        msg = "A local AI app must be free: unit_cost_usd must be 0"
        raise ValueError(msg)
    require_local_llm_url(values["base_url"], free_local=values["free_local"])
    return cast(LLMPort, plugin_cls(settings=settings_obj))


def _resolve_llm_adapter(
    conn: psycopg.Connection[Any] | None,
    workspace_id: uuid.UUID | None,
    plugin: LLMPort | None,
    port: str = "llm",
) -> LLMPort:
    """Resolve explicit LLM plugin or load workspace configured LLM integration."""
    if plugin is not None:
        return plugin
    if port == "llm_local":
        return _resolve_local_adapter(conn, workspace_id)
    if conn is not None and workspace_id is not None:
        from engine.integrations.config import plugin_config
        from engine.integrations.registry import IntegrationMissing

        try:
            plugin_cls, settings_obj = plugin_config(conn, workspace_id=workspace_id, port="llm")
            return cast(LLMPort, plugin_cls(settings=settings_obj))
        except IntegrationMissing:
            pass
    return OpenRouterLLM()


def metered_adapter(
    conn: psycopg.Connection[Any] | None,
    workspace_id: uuid.UUID | None,
    plugin: LLMPort | None,
    run_id: uuid.UUID | None = None,
) -> LLMPort:
    """Resolve the adapter; refuse a priced one that no cap check or ledger row covers (ADR-016)."""
    adapter = _resolve_llm_adapter(conn, workspace_id, plugin)
    if conn is not None and workspace_id is not None:
        run = run_id and db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
        if run_id is not None and not run:
            msg = f"Run {run_id} is not in workspace {workspace_id}"
            raise UnmeteredLLMCall(msg)
        return adapter
    _refuse_unmetered(adapter)
    return adapter


def _refuse_unmetered(adapter: LLMPort) -> None:
    """Refuse a priced adapter that has no connection and workspace for caps and the ledger."""
    if getattr(adapter, "reports_real_cost", False) is True or _unit_cost(adapter) > 0:
        msg = f"Priced LLM call without a connection and workspace: {type(adapter).__name__}"
        raise UnmeteredLLMCall(msg)


def _resolve_non_openrouter_model(adapter: LLMPort, stage: str, explicit_model: str | None) -> str:
    """Resolve model name for non-OpenRouter LLM adapters including stage overrides."""
    if explicit_model:
        return explicit_model
    settings_obj = getattr(adapter, "settings", None)
    stage_map = getattr(settings_obj, "models_by_stage", None)
    if isinstance(stage_map, dict) and stage in stage_map and stage_map[stage]:
        return str(stage_map[stage])
    return str(
        getattr(settings_obj, "model_name", None)
        or getattr(settings_obj, "default_model", None)
        or "fake"
    )


def format_prompt_input(
    prompt: str,
    input_payload: dict[str, Any] | str,
) -> str:
    """Template + blank line + `Input:` + JSON: non-OpenRouter calls and Send to AI (ADR-047)."""
    if not input_payload:
        return prompt
    serialized = (
        input_payload
        if isinstance(input_payload, str)
        else json.dumps(input_payload, default=str, ensure_ascii=False)
    )
    return f"{prompt}\n\nInput:\n{serialized}"


def _structured_call_non_openrouter[T: BaseModel](
    adapter: LLMPort,
    model_cls: type[T],
    prompt: str,
    input_payload: dict[str, Any] | str,
    ctx: dict[str, Any],
) -> T:
    """Run a non-OpenRouter call; charge unit_cost_usd per HTTP request, also on failure."""
    unit_cost = _unit_cost(adapter)
    sent = [0]  # Macy counts what it sends; a plugin counter is not trusted (ADR-016)
    request = {"prompt": prompt, "input": input_payload}
    effective_prompt = format_prompt_input(prompt, input_payload)

    model = _resolve_non_openrouter_model(adapter, ctx["stage"], ctx["model"])

    def send(attempt: int, attempt_prompt: str) -> dict[str, Any]:
        _check_caps(ctx, unit_cost * (attempt + 1))  # earlier attempts are recorded after
        sent[0] += 1
        if isinstance(adapter, UniversalOpenAILLM):  # send the model the ledger names
            return adapter.complete(attempt_prompt, schema=model_cls, model=model)
        return adapter.complete(attempt_prompt, schema=model_cls)

    try:
        result = _execute_non_openrouter(model_cls, effective_prompt, ctx["max_retries"], send)
    except Exception as exc:
        if unit_cost > 0:
            _record_non_openrouter(
                adapter, ctx, unit_cost * sent[0], request, {"error": type(exc).__name__}
            )
        raise
    _record_non_openrouter(
        adapter, ctx, unit_cost * sent[0], request, result.model_dump(mode="json")
    )
    return result


def _unit_cost(adapter: LLMPort) -> Decimal:
    """The price per request, known (or the call refused) before the first request (ADR-016).

    Only `FakeLLM` (and its subclasses) runs free. Every other adapter must declare
    `call_cost_usd()` (as `openai_compat` and `ollama` do) or `reports_real_cost`.
    """
    price = getattr(type(adapter), "call_cost_usd", None)
    if callable(price):
        return cast(Decimal, price(adapter))
    if isinstance(adapter, FakeLLM):
        return Decimal("0.000000")
    name = _plugin_name(adapter) or type(adapter).__name__
    msg = f"LLM adapter '{name}' declares no price (call_cost_usd or reports_real_cost) (ADR-016)"
    raise UnknownLLMCost(msg)


@functools.cache
def _llm_plugin_classes() -> tuple[tuple[str, type[Any]], ...]:
    """Registered `llm` plugins, scanned once per process (entry points do not change)."""
    return tuple(registry.discover_plugins("llm").get("llm", {}).items())


def _plugin_name(adapter: LLMPort) -> str | None:
    """The registry name of the adapter's `llm` plugin class, if it is registered."""
    return next((n for n, cls in _llm_plugin_classes() if type(adapter) is cls), None)


def _check_caps(ctx: dict[str, Any], cost: Decimal) -> None:
    """Refuse a priced request that would pass the run or monthly cap (ADR-016).

    Without a run, the workspace monthly cap (primary campaign) still applies.
    """
    conn, workspace_id, run_id = ctx["conn"], ctx["workspace_id"], ctx["run_id"]
    if cost <= 0 or conn is None or workspace_id is None:
        return
    run_row = run_id and db.get_run(conn, workspace_id=workspace_id, run_id=run_id)
    if run_row:
        budget.check_run_budget(
            conn,
            workspace_id=workspace_id,
            run_id=run_row["id"],
            run_cap_usd=Decimal(str(run_row["run_cap_usd"])),
            estimated_cost=cost,
            # A later stage on a finished run is refused; the run keeps its status.
            move_to_blocked=run_row["status"] == "running",
        )
        campaign = db.get_campaign(
            conn, workspace_id=workspace_id, campaign_id=run_row["campaign_id"]
        )
    else:
        campaign = budget.primary_campaign(db.list_campaigns(conn, workspace_id=workspace_id))
    if campaign is None:  # no campaign, no cap to check
        return
    monthly_cap = Decimal(str(campaign["monthly_cap_usd"]))
    spent = budget.check_monthly_budget(
        conn, workspace_id=workspace_id, monthly_cap_usd=monthly_cap
    )
    if spent + cost > monthly_cap:
        raise budget.MonthlyCapReached(workspace_id, monthly_cap, spent + cost)


def _record_non_openrouter(
    adapter: LLMPort,
    ctx: dict[str, Any],
    cost_usd: Decimal,
    request_payload: dict[str, Any],
    response_payload: dict[str, Any],
) -> None:
    conn, workspace_id = ctx["conn"], ctx["workspace_id"]
    if conn is None or workspace_id is None:
        return
    vendor_name = "fake" if adapter.__class__.__name__.startswith("Fake") else "custom"
    _persist_usage_and_payload(
        conn,
        workspace_id=workspace_id,
        run_id=ctx["run_id"],
        stage=ctx["stage"],
        vendor=vendor_name,
        model=_resolve_non_openrouter_model(adapter, ctx["stage"], ctx["model"]),
        cost_usd=cost_usd,
        latency_ms=int((time.perf_counter() - ctx["start_time"]) * 1000),
        prompt_version=ctx["prompt_version"],
        entity=ctx["entity"],
        raw_completion=None,
        request_payload=request_payload,
        response_payload=response_payload,
    )


def structured_call[T: BaseModel](  # noqa: PLR0913
    *,
    stage: str,
    model_cls: type[T],
    prompt: str,
    input: BaseModel | dict[str, Any] | str,
    workspace_id: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
    conn: psycopg.Connection[Any] | None = None,
    plugin: LLMPort | None = None,
    max_retries: int = 2,
    reasoning_effort: str | None = None,
    prompt_version: str | None = None,
    model: str | None = None,
    entity: tuple[str, uuid.UUID] | None = None,
    port: str = "llm",
) -> T:
    """Execute a structured completion returning validated model instance and logging usage.

    `port="llm_local"` uses the workspace's local app only, on a local host (ADR-047).

    `entity` (type, id) is written on the ledger rows, such as the draft of a claim check.
    An adapter that declares `reports_real_cost = True` goes through the provider-cost path
    (cost from `usage.cost`) and must offer what `OpenRouterLLM` offers: `client`,
    `instructor_client` and `settings` with `default_model`, `models_by_stage` and
    `data_policy`. Other adapters are priced per request (`unit_cost_usd`).
    """
    start_time = time.perf_counter()
    adapter = _resolve_llm_adapter(conn, workspace_id, plugin, port)
    if conn is None or workspace_id is None:
        _refuse_unmetered(adapter)
    input_payload: dict[str, Any] | str = (
        input.model_dump()
        if isinstance(input, BaseModel)
        else (dict(input) if isinstance(input, dict) else input)
    )

    if getattr(adapter, "reports_real_cost", False) is not True:
        return _structured_call_non_openrouter(
            adapter,
            model_cls,
            prompt,
            input_payload,
            {
                "stage": stage,
                "workspace_id": workspace_id,
                "run_id": run_id,
                "conn": conn,
                "max_retries": max_retries,
                "prompt_version": prompt_version,
                "model": model,
                "start_time": start_time,
                "entity": entity,
            },
        )
    adapter = cast(OpenRouterLLM, adapter)
    vendor = _plugin_name(adapter) or "openrouter"
    caps = {"conn": conn, "workspace_id": workspace_id, "run_id": run_id}

    target_model = model or adapter.settings.models_by_stage.get(
        stage, adapter.settings.default_model
    )
    call_params = build_openrouter_call_params(
        prompt=prompt,
        input_data=input,
        run_id=run_id,
        stage=stage,
        model=target_model,
        data_policy=adapter.settings.data_policy,
        reasoning_effort=reasoning_effort,
    )

    def persist(raw: Any, response_payload: dict[str, Any]) -> None:
        if conn is not None and workspace_id is not None:
            _persist_usage_and_payload(
                conn,
                workspace_id=workspace_id,
                run_id=run_id,
                stage=stage,
                vendor=vendor,
                model=target_model,
                cost_usd=Decimal("0.000000"),
                reports_real_cost=True,
                entity=entity,
                latency_ms=int((time.perf_counter() - start_time) * 1000),
                prompt_version=prompt_version,
                raw_completion=raw,
                request_payload={
                    "messages": call_params["messages"],
                    "extra_body": call_params["extra_body"],
                },
                response_payload=response_payload,
            )

    response_model, raw_completion = _execute_openrouter(
        adapter,
        target_model,
        model_cls,
        call_params,
        max_retries,
        persist,
        lambda: _check_caps(caps, _REQUEST_FLOOR_USD),
    )
    persist(raw_completion, response_model.model_dump(mode="json"))
    return response_model
