"""Optional AI agent for CV reading and question planning via an OpenAI-compatible API.

Only used when ANALYSIS_API_KEY is set and Grok Build has no fixture. Any error falls back to
the rule-based analysis. Guardrails run on the result exactly as on every other plan.
"""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel

from ..config import get_settings

log = logging.getLogger(__name__)


def enabled() -> bool:
    return bool(get_settings().analysis_api_key)


def structured(system: str, user: str, schema: type[BaseModel]) -> BaseModel | None:
    """Ask the model for JSON matching schema. None on any failure (caller uses rules)."""
    s = get_settings()
    try:
        from openai import OpenAI

        client = OpenAI(api_key=s.analysis_api_key, base_url=s.analysis_base_url or None, timeout=60)
        res = client.chat.completions.create(
            model=s.analysis_model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system + "\n\nReturn only JSON matching this schema:\n"
                       + json.dumps(schema.model_json_schema())},
                      {"role": "user", "content": user}],
        )
        return schema.model_validate_json(res.choices[0].message.content or "{}")
    except Exception:
        log.exception("analysis API failed, using rules")
        return None
