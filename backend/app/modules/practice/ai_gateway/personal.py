"""Personal Review integration. Every network boundary is outside a DB session."""

import asyncio
import time

import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AluaError, ExternalServiceError
from app.modules.practice.ai_gateway.admission import PersonalAdmission
from app.modules.practice.ai_gateway.policy import (
    PERSISTENCE_RESERVE_SECONDS,
    TRANSPORT_SECONDS,
    degraded,
)
from app.modules.practice.ai_gateway.protocol import GatewayError
from app.modules.practice.ai_gateway.service import GatewayDatabase, context_digest
from app.modules.practice.ai_gateway.transport import infer
from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest

_log = structlog.get_logger(__name__)


def unavailable():
    error = ExternalServiceError("AI review is temporarily unavailable. Please retry.")
    error.headers = {"Retry-After": "5"}
    return error


def success(module, response):
    value = response.get("review", response)
    return (
        value.get("evidence_status") == "found"
        if module == "reading"
        else value.get("evidence", {}).get("available") is True
    )


def secure_review(ai, module, uid, aid, question, version):
    database = ai.service.db if module == "listening" else ai.service.repo.database
    database = GatewayDatabase(database)
    personal, admission = PersonalReviews(database), PersonalAdmission(database)
    request = ReviewRequest(module, uid, aid, str(question))
    claim = None
    from app.modules.practice.review_runtime import review_deadline

    deadline = review_deadline()
    try:
        context, previous = personal.load(request)
        if previous is not None:
            _log.info("ai_review.personal_cache_hit", extra={"ai_review": {"module": module}})
            return previous
        # Existing cache validators and non-generating source/CORRECT policies remain authoritative.
        initial = ai.context(uid, aid, question)
        expected = context_digest(module, context.input_hash, initial)
        cached = ai._generate(uid, aid, question, "", cache_only=True)
        if cached is not None and not success(module, cached):
            return cached
        if cached is not None:
            _log.info(
                "ai_review.personal_cache_hit",
                extra={"ai_review": {"module": module, "outcome": "private"}},
            )
        if cached is None and degraded():
            raise unavailable()
        state = admission.acquire(context, cache_recovery=cached is not None)
        if state.status == "cached":
            _log.info("ai_review.personal_cache_hit", module=module)
            return state.response
        if state.status not in {"claimed", "running"}:
            raise unavailable()
        if state.status == "running":
            _log.info("ai_review.generation_contended", extra={"ai_review": {"module": module}})
            # Leave time for the existing Retry-After path; release DB before each wait.
            waiting_until = time.monotonic() + 40
            while time.monotonic() < min(deadline - 2, waiting_until):
                if time.monotonic() >= deadline - 2:
                    break
                time.sleep(0.25)
                latest, saved = personal.load(request)
                if latest.input_hash != context.input_hash:
                    raise unavailable()
                if saved is not None:
                    _log.info("ai_review.personal_cache_hit", module=module)
                    return saved
                if not admission.running(context):
                    _, saved = personal.load(request)
                    if saved is not None:
                        _log.info("ai_review.personal_cache_hit", module=module)
                        return saved
                    break
            raise unavailable()
        claim = state.claim
        _log.info(
            "ai_review.generation_claimed",
            extra={"ai_review": {"module": module, "scope": "personal"}},
        )

        def generate(source):
            if context_digest(module, context.input_hash, source) != expected:
                raise unavailable()
            data = asyncio.run(
                infer(
                    database,
                    request,
                    claim,
                    budget=min(
                        TRANSPORT_SECONDS, deadline - time.monotonic() - PERSISTENCE_RESERVE_SECONDS
                    ),
                )
            )
            admission.verify(context, claim)
            fresh = ai.context(uid, aid, question)
            if context_digest(module, context.input_hash, fresh) != expected:
                raise unavailable()
            return data

        response = (
            cached
            if cached is not None
            else ai._generate(
                uid,
                aid,
                question,
                "",
                inference=generate,
            )
        )
        if not success(module, response):
            admission.fail(claim)
            return response
        fresh = ai.context(uid, aid, question)
        if context_digest(module, context.input_hash, fresh) != expected:
            raise unavailable()
        if time.monotonic() >= deadline:
            raise unavailable()
        return admission.complete(context, claim, response, version)
    except BaseException as exc:
        if claim is not None:
            try:
                admission.fail(claim)
            except (GatewayError, SQLAlchemyError):
                pass  # Expired lease recovery also inspects durable ticket state.
        if isinstance(exc, (GatewayError, SQLAlchemyError)):
            raise unavailable() from exc
        if isinstance(exc, AluaError):
            raise
        raise
