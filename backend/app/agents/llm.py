"""Precomputed structured outputs.

Grok Build writes JSON fixtures ahead of time. This module does not call an LLM API.
"""
import logging
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def structured(
    name: str,
    system: str,
    user: str,
    schema: type[T],
    precomputed: Callable[[], T] | None = None,
    mock: Callable[[], T] | None = None,
    temperature: float = 0.2,
    metadata: dict | None = None,
) -> T:
    """Return the precomputed object for this step.

    `mock` is an alias of `precomputed` so existing callers keep working.
    `system`, `user`, `temperature` and `metadata` stay in the signature because
    callers pass them. They are not sent to any API.
    """
    _ = (system, user, temperature, metadata)
    loader = precomputed or mock
    if loader is None:
        raise RuntimeError(f"{name}: no precomputed output available")
    log.info("%s: returning precomputed %s", name, schema.__name__)
    return loader()
