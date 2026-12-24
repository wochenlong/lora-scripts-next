"""Only a verified tool handler can supply a job's origin; never parse it from user config."""
from contextlib import contextmanager
from contextvars import ContextVar


_origin = ContextVar("agent_job_origin", default=None)


@contextmanager
def agent_job_origin(principal, *, plan_id=None):
    """Wrap the synchronous submission (not the lifetime of the worker)."""
    origin = {"actor": "agent", "client_id": principal.client_id, "client": principal.client}
    if plan_id is not None:
        origin["agent_plan_id"] = plan_id
    token = _origin.set(origin)
    try:
        yield
    finally:
        _origin.reset(token)


def current_origin():
    return dict(_origin.get() or {})
