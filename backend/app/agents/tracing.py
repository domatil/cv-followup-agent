"""Langfuse helpers. Everything degrades to no-ops when Langfuse keys are not set."""
import contextlib
import os

from ..config import get_settings

_settings = get_settings()

if _settings.langfuse_enabled:
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", _settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", _settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", _settings.langfuse_host)
    os.environ.setdefault("LANGFUSE_BASE_URL", _settings.langfuse_host)
    from langfuse import get_client as _lf_client
    from langfuse import observe as _lf_observe
    from langfuse import propagate_attributes as _lf_propagate
else:
    _lf_client = None
    _lf_observe = None
    _lf_propagate = None

ENABLED = _settings.langfuse_enabled


def observe(name: str | None = None, as_type: str | None = None):
    """Decorator: Langfuse span if enabled, else identity."""
    if not ENABLED:
        return lambda f: f
    kwargs = {"name": name}
    if as_type:
        kwargs["as_type"] = as_type
    return _lf_observe(**kwargs)


def trace_attributes(session_id: str | None = None, user_id: str | None = None, tags: list[str] | None = None,
                     trace_name: str | None = None, metadata: dict | None = None):
    """Context manager to group spans into one trace/session (session = candidate)."""
    if not ENABLED:
        return contextlib.nullcontext()
    md = {k: str(v) for k, v in (metadata or {}).items()}
    return _lf_propagate(session_id=session_id, user_id=user_id, tags=tags, trace_name=trace_name,
                         metadata=md or None)


def current_trace_url() -> str | None:
    if not ENABLED:
        return None
    try:
        client = _lf_client()
        trace_id = client.get_current_trace_id()
        return client.get_trace_url(trace_id=trace_id) if trace_id else None
    except Exception:
        return None


def log_event(name: str, input=None, output=None, metadata: dict | None = None, level: str | None = None):
    """Record a standalone event (e.g. a voice tool call or a guardrail hit)."""
    if not ENABLED:
        return
    try:
        kwargs = {"name": name, "input": input, "output": output, "metadata": metadata}
        if level:
            kwargs["level"] = level
        _lf_client().create_event(**kwargs)
    except Exception:
        pass


def flush():
    if ENABLED:
        try:
            _lf_client().flush()
        except Exception:
            pass


# ---------- explicit traces (used by long-running calls) ----------

def new_trace_id(seed: str | None = None) -> str | None:
    if not ENABLED:
        return None
    try:
        return _lf_client().create_trace_id(seed=seed)
    except Exception:
        return None


@contextlib.contextmanager
def span_in_trace(trace_id: str | None, name: str, as_type: str = "span", input=None,
                  session_id: str | None = None, trace_name: str | None = None):
    """Open a span inside a given trace; LLM calls made inside are nested under it."""
    if not ENABLED or not trace_id:
        yield None
        return
    with _lf_client().start_as_current_observation(trace_context={"trace_id": trace_id}, name=name,
                                                   as_type=as_type, input=input) as obs:
        with _lf_propagate(session_id=session_id, trace_name=trace_name):
            yield obs


def event_in_trace(trace_id: str | None, name: str, input=None, output=None, level: str | None = None):
    if not ENABLED or not trace_id:
        return
    try:
        kwargs = {"trace_context": {"trace_id": trace_id}, "name": name, "input": input, "output": output}
        if level:
            kwargs["level"] = level
        _lf_client().create_event(**kwargs)
    except Exception:
        pass


def trace_url(trace_id: str | None) -> str | None:
    if not ENABLED or not trace_id:
        return None
    try:
        return _lf_client().get_trace_url(trace_id=trace_id)
    except Exception:
        return None
