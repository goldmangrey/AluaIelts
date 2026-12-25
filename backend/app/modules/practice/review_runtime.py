"""Bound review threads separately so signed Worker callbacks can still run."""

import time
from contextvars import ContextVar
from functools import partial

from anyio import CapacityLimiter, fail_after, to_thread

from app.core.exceptions import ExternalServiceError
from app.modules.practice.ai_gateway.policy import REVIEW_SECONDS

_deadline = ContextVar("ai_review_deadline", default=None)


def review_deadline():
    return _deadline.get() or time.monotonic() + REVIEW_SECONDS


async def run_review(request, function, *args):
    # Per application/event loop; never change the default callback/dependency limiter.
    if not hasattr(request.app.state, "ai_review_limiter"):
        request.app.state.ai_review_limiter = CapacityLimiter(16)
    token = _deadline.set(time.monotonic() + REVIEW_SECONDS)
    try:
        with fail_after(REVIEW_SECONDS):
            # Keep cancellation shielded once running: no detached inference or publication.
            return await to_thread.run_sync(
                partial(function, *args), limiter=request.app.state.ai_review_limiter
            )
    except TimeoutError as exc:
        error = ExternalServiceError("AI review is temporarily unavailable. Please retry.")
        error.headers = {"Retry-After": "5"}
        raise error from exc
    finally:
        _deadline.reset(token)
