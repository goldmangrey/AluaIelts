"""HMAC-only callback. No learner-auth fallback and no inference recursion."""

import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.exceptions import AluaError
from app.db.database import get_database
from app.modules.practice.ai_gateway.protocol import (
    CALLBACK_PATH,
    LIMIT,
    GatewayError,
    Redemption,
    verify,
)
from app.modules.practice.ai_gateway.service import TicketService, rings

router = APIRouter()
_log = logging.getLogger(__name__)


@router.post("/internal/ai/inference/redeem-context", include_in_schema=False)
async def redeem_context(request: Request):
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    try:
        settings = get_settings()
        if not settings.internal_ai_gateway_enabled:
            raise GatewayError(503)
        _, keys = rings(settings)
        raw = bytearray()
        async with asyncio.timeout(3):
            async for chunk in request.stream():
                if len(raw) + len(chunk) > LIMIT:
                    raise GatewayError(413)
                raw.extend(chunk)
        obj = verify(
            bytes(raw),
            list(request.headers.items()),
            method=request.method,
            path=request.url.path,
            query=request.url.query,
            expected_path=CALLBACK_PATH,
            audience="alua-backend:" + settings.ai_gateway_environment,
            keys=keys,
            callback=True,
        )
        if not isinstance(obj, Redemption):
            raise GatewayError(400)
        result = await run_in_threadpool(TicketService(get_database(), settings).redeem, obj)
        return JSONResponse(result, headers=headers)
    except GatewayError as exc:
        _log.info(exc.event)
        _log.info("ai_review.ticket_rejected", extra={"ai_review": {"outcome": exc.event}})
        return JSONResponse(
            {"error": {"code": "internal_ai_rejected"}}, status_code=exc.status, headers=headers
        )
    except (SQLAlchemyError, AluaError, OSError, ValueError, KeyError, TimeoutError):
        _log.info("internal_ai_callback_failed")
        return JSONResponse(
            {"error": {"code": "internal_ai_unavailable"}}, status_code=503, headers=headers
        )
