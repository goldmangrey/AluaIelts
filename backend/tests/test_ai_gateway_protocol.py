"""Real stdlib HMAC and shared golden vectors; never an external credential."""

import base64
import json
from pathlib import Path

import pytest

from app.modules.practice.ai_gateway.protocol import (
    CALLBACK_PATH,
    GatewayError,
    Inference,
    Redemption,
    canonical,
    independent,
    keyring,
    parse,
    serialize,
    sha,
    sign,
    verify,
)

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/alua-ai-v1.json"


def vector(name="inference"):
    fixture = json.loads(FIXTURE.read_text())
    v = fixture[name]
    return fixture, v, base64.b64decode(v["raw_base64"])


@pytest.mark.parametrize("direction", ["inference", "callback"])
def test_golden_vectors(direction):
    fixture, v, raw = vector(direction)
    value = parse(raw, callback=direction == "callback")
    obj = value.inference if isinstance(value, Redemption) else value
    keys = keyring(json.dumps({v["kid"]: v["test_secret_hex"]}))
    assert sha(raw) == v["body_sha256"]
    encoded = canonical(
        obj, v["kid"], str(fixture["timestamp"]), v["path"], v["audience"], sha(raw)
    )
    assert encoded.decode() == v["canonical"]
    assert encoded.hex() == v["canonical_hex"]
    headers = sign(
        raw,
        obj,
        keys=keys,
        kid=v["kid"],
        path=v["path"],
        audience=v["audience"],
        timestamp=fixture["timestamp"],
    )
    assert headers == v["headers"]
    assert base64.urlsafe_b64decode(headers["x-alua-ai-signature"] + "=").hex() == v["hmac_hex"]
    assert (
        verify(
            raw,
            list(headers.items()),
            method="POST",
            path=v["path"],
            query="",
            expected_path=v["path"],
            audience=v["audience"],
            keys=keys,
            callback=direction == "callback",
            now=fixture["timestamp"],
        )
        == value
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "byte",
        "space",
        "unicode",
        "method",
        "path",
        "query",
        "audience",
        "key",
        "missing",
        "duplicate",
        "merged",
        "padding",
        "signature",
        "unknown",
        "old",
        "future",
        "negative",
        "zero_prefix",
    ],
)
def test_rejected_mutations(mutation):
    fixture, v, raw = vector()
    keys = keyring(json.dumps({v["kid"]: v["test_secret_hex"]}))
    headers = list(v["headers"].items())
    kwargs = dict(
        method="POST",
        path=v["path"],
        query="",
        expected_path=v["path"],
        audience=v["audience"],
        keys=keys,
        now=fixture["timestamp"],
    )
    if mutation == "byte":
        raw = raw.replace(b'"reading"', b'"listening"')
    if mutation == "space":
        raw += b" "
    if mutation == "unicode":
        raw = raw.replace(b"reading", b"\\u0072eading")
    if mutation == "method":
        kwargs["method"] = "GET"
    if mutation == "path":
        kwargs["path"] += "/"
    if mutation == "query":
        kwargs["query"] = "a=1"
    if mutation == "audience":
        kwargs["audience"] += "x"
    if mutation == "key":
        kwargs["keys"] = {v["kid"]: b"x" * 32}
    h = dict(headers)
    if mutation == "missing":
        h.pop("x-alua-ai-signature")
    if mutation == "merged":
        h["x-alua-ai-kid"] += ", other"
    if mutation == "padding":
        h["x-alua-ai-signature"] += "="
    if mutation == "signature":
        h["x-alua-ai-signature"] = "!" * 43
    if mutation == "unknown":
        h["x-alua-ai-kid"] = "retired"
    if mutation == "old":
        kwargs["now"] += 16
    if mutation == "future":
        kwargs["now"] -= 3
    if mutation == "negative":
        h["x-alua-ai-timestamp"] = "-1"
    if mutation == "zero_prefix":
        h["x-alua-ai-timestamp"] = "0" + h["x-alua-ai-timestamp"]
    headers = list(h.items())
    if mutation == "duplicate":
        headers.append(headers[-1])
    with pytest.raises(GatewayError):
        verify(raw, headers, **kwargs)


@pytest.mark.parametrize("delta", [-2, 15])
def test_timestamp_boundaries(delta):
    fixture, v, raw = vector()
    verify(
        raw,
        list(v["headers"].items()),
        method="POST",
        path=v["path"],
        query="",
        expected_path=v["path"],
        audience=v["audience"],
        keys={v["kid"]: bytes.fromhex(v["test_secret_hex"])},
        now=fixture["timestamp"] + delta,
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"\xff",
        b'{"x":1,"x":2}',
        b'{"claim":{"x":1,"\\u0078":2}}',
        b"{}" * 5000,
        b'{"x":NaN}',
        b"[]",
        b"null",
    ],
)
def test_invalid_raw(raw):
    with pytest.raises(GatewayError):
        parse(raw)


@pytest.mark.parametrize("direction", ["inference", "callback"])
def test_key_rotation(direction):
    fixture, v, raw = vector(direction)
    value = parse(raw, callback=direction == "callback")
    obj = value.inference if isinstance(value, Redemption) else value
    old = bytes.fromhex(v["test_secret_hex"])
    next_key = b"n" * 32

    def accept(keys, kid):
        headers = sign(
            raw,
            obj,
            kid=kid,
            keys={"old": old, "next": next_key},
            path=v["path"],
            audience=v["audience"],
            timestamp=fixture["timestamp"],
        )
        return verify(
            raw,
            list(headers.items()),
            method="POST",
            path=v["path"],
            query="",
            expected_path=v["path"],
            audience=v["audience"],
            keys=keys,
            callback=direction == "callback",
            now=fixture["timestamp"],
        )

    assert accept({"old": old}, "old")
    for kid in ("old", "next"):
        assert accept({"old": old, "next": next_key}, kid)
    assert accept({"next": next_key}, "next")
    with pytest.raises(GatewayError):
        accept({"next": next_key}, "old")
    with pytest.raises(GatewayError):
        independent({"old": old}, {"other": old})


def test_defaults_off():
    from app.core.config import Settings

    settings = Settings(_env_file=None)
    assert not settings.internal_ai_gateway_enabled
    assert not settings.ai_inference_ticket_issuance_enabled
    assert not settings.shared_ai_review_enabled and not settings.shared_ai_review_write_enabled
    assert settings.shared_ai_review_canary_percent == 0
    assert CALLBACK_PATH == "/api/v1/internal/ai/inference/redeem-context"
    assert Inference.model_fields["source_digest"].is_required()
    assert serialize({"test": "данные"}).isascii()


@pytest.mark.parametrize("field", ["module", "scope", "question", "context", "fence", "token"])
def test_valid_schema_mutation_still_requires_new_signature(field):
    fixture, v, raw = vector()
    data = json.loads(raw)
    if field == "module":
        data.update(module="listening", question_id="1")
    elif field == "scope":
        data.update(scope="shared", source_digest="e" * 64)
        data["claim"].update(kind="shared", identity="e" * 64)
    elif field == "question":
        data["question_id"] = "q2"
    elif field == "context":
        data["context_digest"] = "e" * 64
    elif field == "fence":
        data["claim"]["fence"] = 2
    else:
        data["claim"]["lease_token"] = "99999999-2222-4333-8444-555555555555"
    changed = serialize(data)
    parse(changed)  # This is a well-formed alternative, not just schema rejection.
    with pytest.raises(GatewayError):
        verify(
            changed,
            list(v["headers"].items()),
            method="POST",
            path=v["path"],
            query="",
            expected_path=v["path"],
            audience=v["audience"],
            keys={v["kid"]: bytes.fromhex(v["test_secret_hex"])},
            now=fixture["timestamp"],
        )
