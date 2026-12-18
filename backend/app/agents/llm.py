"""Grok client (OpenAI-compatible) with structured outputs, Langfuse tracing and a mock mode."""
import json
import logging
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..config import get_settings
from . import tracing

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
settings = get_settings()

_client = None


def get_client():
    global _client
    if _client is None:
        if tracing.ENABLED:
            from langfuse.openai import OpenAI  # drop-in wrapper, traces every call
        else:
            from openai import OpenAI
        _client = OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url, timeout=90)
    return _client


def _extra(name: str, metadata: dict | None) -> dict:
    return {"name": name, "metadata": metadata or {}} if tracing.ENABLED else {}


def structured(
    name: str,
    system: str,
    user: str,
    schema: type[T],
    mock: Callable[[], T] | None = None,
    temperature: float = 0.2,
    metadata: dict | None = None,
) -> T:
    """Call Grok and return a validated Pydantic object.

    1. json_schema structured output via chat.completions.parse
    2. fallback: json_object mode with the schema in the prompt, one repair retry
    """
    if settings.is_mock:
        if mock is None:
            raise RuntimeError(f"{name}: LLM_MODE=mock and no mock available")
        log.info("%s: returning mock output", name)
        return mock()

    client = get_client()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    try:
        resp = client.chat.completions.parse(
            model=settings.llm_model,
            messages=messages,
            response_format=schema,
            temperature=temperature,
            **_extra(name, metadata),
        )
        parsed = resp.choices[0].message.parsed
        if parsed is not None:
            return parsed
        log.warning("%s: parse returned no object, falling back", name)
    except Exception as e:  # noqa: BLE001 - provider differences; fall back below
        log.warning("%s: structured parse failed (%s), falling back to json_object", name, e)

    schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    messages[0]["content"] = (
        f"{system}\n\nReturn ONLY one JSON object that validates against this JSON schema:\n{schema_json}"
    )
    last_err = None
    for _ in range(2):
        resp = client.chat.completions.create(
            model=settings.llm_model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=temperature,
            **_extra(f"{name}.fallback", metadata),
        )
        content = resp.choices[0].message.content or ""
        try:
            return schema.model_validate_json(content)
        except ValidationError as e:
            last_err = e
            messages += [
                {"role": "assistant", "content": content},
                {"role": "user", "content": f"The JSON did not validate: {e}. Return the corrected JSON only."},
            ]
    raise RuntimeError(f"{name}: could not get valid JSON: {last_err}")
