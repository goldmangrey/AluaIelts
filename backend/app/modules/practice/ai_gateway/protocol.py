"""alua-ai-v1: exact raw bytes, fixed routes, independent directional keyrings."""

import base64
import hashlib
import hmac
import json
import re
import time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "alua-ai-v1"
LIMIT = 8192
CALLBACK_PATH = "/api/v1/internal/ai/inference/redeem-context"
HEX = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
IDENTIFIER = Annotated[str, Field(pattern=r"^[-A-Za-z0-9_]{1,100}$")]
MAX_INTEGER = 9007199254740991  # JavaScript safe integer boundary.


class GatewayError(Exception):
    def __init__(self, status: int = 401, event: str = "internal_ai_signature_rejected"):
        super().__init__("Internal AI authorization rejected")
        self.status, self.event = status, event


def uuid_text(value: str) -> bool:
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Claim(Contract):
    kind: Literal["shared", "personal"]
    identity: str
    fence: int = Field(ge=1, le=MAX_INTEGER)
    lease_token: str

    @model_validator(mode="after")
    def binding(self):
        if not uuid_text(self.lease_token) or not (
            re.fullmatch(r"[0-9a-f]{64}", self.identity)
            if self.kind == "shared"
            else uuid_text(self.identity)
        ):
            raise ValueError("Invalid claim")
        return self


class Inference(Contract):
    version: Literal["alua-ai-v1"]
    ticket_id: str
    module: Literal["reading", "listening"]
    scope: Literal["shared", "personal"]
    owner: IDENTIFIER
    attempt_id: str
    question_id: IDENTIFIER
    input_hash: HEX
    context_fingerprint: HEX
    context_digest: HEX
    source_digest: HEX | None
    claim: Claim
    generation_deadline: int = Field(ge=1, le=MAX_INTEGER)  # UTC epoch milliseconds.

    @model_validator(mode="after")
    def binding(self):
        if not uuid_text(self.ticket_id) or not uuid_text(self.attempt_id):
            raise ValueError("Invalid UUID")
        if self.scope != self.claim.kind or (self.source_digest is None) != (
            self.scope == "personal"
        ):
            raise ValueError("Invalid scope")
        if self.module == "listening" and not re.fullmatch(
            r"[1-9]|[1-3][0-9]|40", self.question_id
        ):
            raise ValueError("Invalid question")
        return self


class Redemption(Contract):
    inference: Inference
    inference_body_sha256: HEX
    redemption_id: str

    @model_validator(mode="after")
    def binding(self):
        if not uuid_text(self.redemption_id):
            raise ValueError("Invalid redemption")
        return self


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def parse(raw: bytes, *, callback: bool = False) -> Inference | Redemption:
    if len(raw) > LIMIT:
        raise GatewayError(413)
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_object,
            parse_int=lambda value: (
                int(value) if value != "-0" else (_ for _ in ()).throw(ValueError())
            ),
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
        )
        return (Redemption if callback else Inference).model_validate(value)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise GatewayError(400) from exc


def serialize(value: BaseModel | dict) -> bytes:
    if isinstance(value, BaseModel):
        value = value.model_dump()
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def keyring(raw: str) -> dict[str, bytes]:
    try:
        value = json.loads(raw, object_pairs_hook=_object)
        if not isinstance(value, dict) or not 1 <= len(value) <= 3:
            raise ValueError()
        if any(
            not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", k)
            or not isinstance(v, str)
            or not re.fullmatch(r"[0-9a-f]{64}", v)
            for k, v in value.items()
        ):
            raise ValueError()
        return {k: bytes.fromhex(v) for k, v in value.items()}
    except (ValueError, TypeError) as exc:
        raise GatewayError(503) from exc


def independent(first: dict[str, bytes], second: dict[str, bytes]) -> None:
    if set(first.values()) & set(second.values()):
        raise GatewayError(503)


def canonical(
    obj: Inference, kid: str, timestamp: str, path: str, audience: str, body_hash: str
) -> bytes:
    # Every component is ASCII, avoiding cross-language Unicode serialization ambiguities.
    return json.dumps(
        [
            VERSION,
            kid,
            "POST",
            path,
            audience,
            timestamp,
            obj.ticket_id,
            obj.module,
            obj.scope,
            obj.input_hash,
            obj.context_digest,
            obj.claim.identity,
            str(obj.claim.fence),
            obj.claim.lease_token,
            body_hash,
        ],
        separators=(",", ":"),
    ).encode()


def sign(
    raw: bytes,
    obj: Inference,
    *,
    kid: str,
    keys: dict[str, bytes],
    path: str,
    audience: str,
    timestamp: int | None = None,
) -> dict[str, str]:
    stamp = str(int(time.time()) if timestamp is None else timestamp)
    if kid not in keys:
        raise GatewayError(503)
    digest = hmac.digest(keys[kid], canonical(obj, kid, stamp, path, audience, sha(raw)), "sha256")
    return {
        "content-type": "application/json",
        "x-alua-ai-kid": kid,
        "x-alua-ai-timestamp": stamp,
        "x-alua-ai-ticket": obj.ticket_id,
        "x-alua-ai-signature": base64.urlsafe_b64encode(digest).decode().rstrip("="),
    }


def verify(
    raw: bytes,
    pairs: list[tuple[str, str]],
    *,
    method: str,
    path: str,
    query: str,
    expected_path: str,
    audience: str,
    keys: dict[str, bytes],
    callback: bool = False,
    now: int | None = None,
) -> Inference | Redemption:
    if method != "POST" or path != expected_path or query:
        raise GatewayError()
    headers: dict[str, str] = {}
    names = {
        "content-type",
        "x-alua-ai-kid",
        "x-alua-ai-timestamp",
        "x-alua-ai-ticket",
        "x-alua-ai-signature",
    }
    for name, value in pairs:
        name = name.lower()
        if name in names:
            if name in headers:
                raise GatewayError()
            headers[name] = value
    if set(headers) != names or headers["content-type"] != "application/json":
        raise GatewayError()
    kid, stamp, signature = (headers["x-alua-ai-" + k] for k in ("kid", "timestamp", "signature"))
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", kid) or kid not in keys:
        raise GatewayError()
    if not re.fullmatch(r"0|[1-9][0-9]{0,10}", stamp):
        raise GatewayError()
    clock = int(time.time()) if now is None else now
    if not clock - 15 <= int(stamp) <= clock + 2:
        raise GatewayError()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", signature):
        raise GatewayError()
    obj = parse(raw, callback=callback)
    inference = obj.inference if isinstance(obj, Redemption) else obj
    if headers["x-alua-ai-ticket"] != inference.ticket_id:
        raise GatewayError()
    digest = hmac.digest(
        keys[kid], canonical(inference, kid, stamp, path, audience, sha(raw)), "sha256"
    )
    expected = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    if not hmac.compare_digest(signature, expected):
        raise GatewayError()
    return obj
