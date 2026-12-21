"""One bounded signed transport for all four review generators; never an unsigned fallback."""

import asyncio
import json
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.core.exceptions import AluaError, ExternalServiceError
from app.modules.practice.ai_gateway.policy import GENERATION_SECONDS, TRANSPORT_SECONDS
from app.modules.practice.ai_gateway.protocol import GatewayError
from app.modules.practice.ai_gateway.service import TicketService


def destination(module, settings):
    origin = settings.ai_gateway_worker_origin
    url = urlsplit(origin)
    local = (
        settings.ai_gateway_environment == "local"
        and settings.environment in {"local", "development"}
        and url.scheme == "http"
        and url.hostname in {"localhost", "127.0.0.1"}
    )
    if (
        url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in {"", "/"}
        or not (local or origin == "https://alua.study")
    ):
        raise GatewayError(503)
    if module not in {"reading", "listening"}:
        raise GatewayError(400)
    return origin.rstrip("/") + f"/api/internal/ai/{module}/infer"


async def infer(database, request, claim, *, budget=TRANSPORT_SECONDS):
    settings = get_settings()
    try:
        url = destination(request.module, settings)
        if budget < 6:
            raise TimeoutError()
        async with asyncio.timeout(budget):
            raw, headers = TicketService(database, settings).issue(
                request,
                claim,
                generation_seconds=min(GENERATION_SECONDS, int(budget) - 1),
            )
            # No session from issuance survives this boundary. content= preserves signed bytes.
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(budget, connect=min(3, budget)), follow_redirects=False
            ) as client:
                async with client.stream("POST", url, content=raw, headers=headers) as response:
                    if response.status_code == 429:
                        raise AluaError(
                            "Please retry shortly.",
                            "ai_review_rate_limited",
                            429,
                            headers={"Retry-After": "5"},
                        )
                    if response.status_code != 200:
                        raise ValueError("Internal inference rejected")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(body) + len(chunk) > 20_000:
                            raise ValueError("Inference response too large")
                        body.extend(chunk)
            data = json.loads(body)
            issued = json.loads(raw)
            if (
                not isinstance(data, dict)
                or data.get("fingerprint") != issued["context_fingerprint"]
            ):
                raise ValueError("Context changed")
            if not isinstance(data.get("review"), dict):
                raise ValueError("Invalid inference response")
            return data
    except (GatewayError, httpx.HTTPError, TimeoutError, ValueError, KeyError) as exc:
        error = ExternalServiceError("AI review is temporarily unavailable. Please retry.")
        error.headers = {"Retry-After": "5"}
        raise error from exc
