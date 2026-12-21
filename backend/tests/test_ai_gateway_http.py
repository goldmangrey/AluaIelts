"""Actual TS route -> signed local HTTP -> FastAPI -> real disposable PostgreSQL.

No HMAC/database mocks. Provider adapters alone are fake; synthetic source fixtures
are explicitly separate from the real frozen Reading-context integration test.
"""

# ruff: noqa: F811

import base64
import copy
import json
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_ai_gateway import gateway, settings  # noqa: F401
from test_household_bootstrap import bootstrap, headers, postgres_url, system  # noqa: F401
from test_reading import start
from test_reading_ai import model_for, submit_payload
from test_shared_reviews import database  # noqa: F401

from app.core.config import get_settings
from app.modules.listening.ai_review import AIReview
from app.modules.listening.models import ListeningAttemptRow
from app.modules.practice.ai_gateway import router as callback_module
from app.modules.practice.ai_gateway.models import Ticket
from app.modules.practice.ai_gateway.protocol import CALLBACK_PATH, parse
from app.modules.practice.ai_gateway.service import TicketService
from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest
from app.modules.reading.ai_review import ReadingAIReview
from app.modules.reading.models import ReadingAttemptRow

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def node_worker():
    process = subprocess.Popen(
        ["node", str(ROOT / "web/scripts/test-ai-gateway.cjs"), "--server"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        startup = json.loads(process.stdout.readline())
        yield "http://127.0.0.1:" + str(startup["port"])
    finally:
        process.terminate()
        process.communicate(timeout=10)


@contextmanager
def callback_server(svc, monkeypatch, mode="normal", check_connections=True):
    monkeypatch.setattr(callback_module, "get_settings", lambda: svc.settings)
    monkeypatch.setattr(callback_module, "get_database", lambda: svc.db)
    app = FastAPI()
    app.include_router(callback_module.router, prefix="/api/v1")
    received = []
    with TestClient(app) as client:

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                if check_connections:
                    assert svc.db.engine.pool.checkedout() == 0
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                received.append(dict(self.headers.items()))
                if mode == "unavailable":
                    self.send_error(503)
                    return
                if mode == "redirect":
                    self.send_response(307)
                    self.send_header("Location", "http://127.0.0.1:1/forbidden")
                    self.end_headers()
                    return
                result = client.post(self.path, headers=dict(self.headers.items()), content=raw)
                if mode == "slow":
                    time.sleep(3.2)
                if check_connections:
                    assert svc.db.engine.pool.checkedout() == 0
                if mode == "lost" and result.status_code == 200:
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.connection.close()
                    return
                response = result.content if mode != "oversized" else b" " * 160001
                self.send_response(result.status_code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                try:
                    self.wfile.write(response)
                except BrokenPipeError:
                    pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{CALLBACK_PATH}", received
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()


def command(raw, signed_headers, callback_url, *, module="reading", output=None):
    return dict(
        module=module,
        raw_base64=base64.b64encode(raw).decode(),
        headers=signed_headers,
        provider_output=output,
        env={
            "AI_REVIEW_PROFILE": "SECURE_ENFORCED",
            "INTERNAL_AI_GATEWAY_ENABLED": "true",
            "AI_GATEWAY_ENVIRONMENT": "local",
            "AI_GATEWAY_INFERENCE_KEYS": json.dumps({"inference-test": "11" * 32}),
            "AI_GATEWAY_CALLBACK_KEYS": json.dumps({"callback-test": "22" * 32}),
            "AI_GATEWAY_CALLBACK_KID": "callback-test",
            "AI_GATEWAY_CALLBACK_URL": callback_url,
        },
    )


def invoke(worker, value):
    with urlopen(
        Request(
            worker + "/run",
            data=json.dumps(value).encode(),
            headers={"Content-Type": "application/json"},
        ),
        timeout=15,
    ) as response:
        return json.loads(response.read())


def stats(worker):
    with urlopen(worker + "/stats", timeout=5) as response:
        return json.loads(response.read())


def reading_output():
    return json.loads((ROOT / "web/tests/fixtures/reading-ai-cases.json").read_text())["raw"]


@pytest.mark.parametrize("module", ["reading", "listening"])
def test_real_ts_routes_redeem_and_replay(gateway, monkeypatch, module):
    svc, req, ctx, *_ = gateway
    output = reading_output()
    if module == "listening":
        with svc.db.session() as session:
            row = session.get(ReadingAttemptRow, req.attempt_id)
            session.add(
                ListeningAttemptRow(
                    id=row.id,
                    learner_id=row.learner_id,
                    exam_id="synthetic",
                    status="submitted",
                    version=1,
                    snapshot=row.snapshot,
                    answers={"q1": "wrong"},
                    state={},
                    result={
                        "questions": [
                            {"question_number": 1, "correct": False, "user_answer": "wrong"}
                        ]
                    },
                    started_at=row.started_at,
                    updated_at=row.updated_at,
                    submitted_at=row.submitted_at,
                )
            )
        req = ReviewRequest("listening", req.uid, req.attempt_id, "1")
        ctx = dict(
            learner_id=req.uid,
            attempt_id=req.attempt_id,
            fingerprint="d" * 64,
            question_number=1,
            question_type="short_answer",
            user_answer="wrong",
            question="Synthetic question",
            correct_answer="shopping",
            unavailable_reason=None,
            duration=12,
            segments=[dict(id="seg-0001", start=1, end=5, text="The answer is shopping.")],
        )
        monkeypatch.setattr(AIReview, "context", lambda *_: copy.deepcopy(ctx))
        output = dict(
            what_happened="Указан другой ответ.",
            why="В записи звучит другое слово.",
            next_time="Сравните ответ с цитатой.",
            segment_ids=["seg-0001"],
            quote="shopping",
        )
    claim = svc.personal_claim(req)
    raw, signed = svc.issue(req, claim)
    obj = parse(raw)
    with callback_server(svc, monkeypatch) as (url, received), node_worker() as worker:
        value = command(raw, signed, url, module=module, output=output)
        first = invoke(worker, value)
        assert first["status"] == 200, first
        assert first["body"]["fingerprint"] == obj.context_fingerprint
        assert first["routerEntries"] == 1 and first["providerCalls"] == 1
        assert invoke(worker, value)["status"] == 409
        assert stats(worker)["routerEntries"] == 1
        assert all("authorization" not in {k.lower() for k in item} for item in received)
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state == "consumed"


def test_twenty_replays_two_independent_worker_instances(gateway, monkeypatch):
    svc, req, *_ = gateway
    raw, signed = svc.issue(req, svc.personal_claim(req))
    with (
        callback_server(svc, monkeypatch, check_connections=False) as (url, _),
        node_worker() as a,
        node_worker() as b,
    ):
        value = command(raw, signed, url, output=reading_output())
        with ThreadPoolExecutor(max_workers=20) as pool:
            results = list(pool.map(lambda n: invoke(a if n % 2 else b, value), range(20)))
        assert sum(r["status"] == 200 for r in results) == 1
        assert sum(r["status"] == 409 for r in results) == 19
        assert stats(a)["routerEntries"] + stats(b)["routerEntries"] == 1


@pytest.mark.parametrize("mode", ["unavailable", "lost", "redirect", "oversized"])
def test_callback_failures_no_provider(gateway, monkeypatch, mode):
    svc, req, *_ = gateway
    raw, signed = svc.issue(req, svc.personal_claim(req))
    obj = parse(raw)
    with callback_server(svc, monkeypatch, mode) as (url, _), node_worker() as worker:
        value = command(raw, signed, url, output=reading_output())
        assert invoke(worker, value)["status"] != 200
        assert invoke(worker, value)["status"] != 200
        assert stats(worker)["routerEntries"] == 0
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state == (
            "consumed" if mode in {"lost", "oversized"} else "issued"
        )


@pytest.mark.parametrize(
    "failure",
    [
        "bearer",
        "tampered",
        "missing_secret",
        "disabled",
        "wrong_path",
        "query",
        "oversized",
        "invalid_json",
        "stale",
        "wrong_module",
    ],
)
def test_fail_closed_before_provider(gateway, monkeypatch, failure):
    svc, req, *_ = gateway
    raw, signed = svc.issue(req, svc.personal_claim(req))
    obj = parse(raw)
    with callback_server(svc, monkeypatch) as (url, received), node_worker() as worker:
        value = command(raw, signed, url, output=reading_output())
        if failure == "bearer":
            value["headers"] = {"Authorization": "Bearer test-learner"}
        if failure == "tampered":
            value["raw_base64"] = base64.b64encode(raw + b" ").decode()
        if failure == "missing_secret":
            value["env"]["AI_GATEWAY_CALLBACK_KEYS"] = ""
        if failure == "disabled":
            value["env"]["INTERNAL_AI_GATEWAY_ENABLED"] = "false"
        if failure == "wrong_path":
            value["url"] = "http://localhost/api/internal/ai/reading/wrong"
        if failure == "query":
            value["url"] = "http://localhost/api/internal/ai/reading/infer?x=1"
        if failure == "oversized":
            value["raw_base64"] = base64.b64encode(b" " * 8193).decode()
        if failure == "invalid_json":
            value["raw_base64"] = base64.b64encode(b'{"x":1,"x":2}').decode()
        if failure == "stale":
            assert svc.revoke(obj)
        if failure == "wrong_module":
            value["module"] = "listening"
        assert invoke(worker, value)["status"] != 200
        assert stats(worker)["routerEntries"] == 0
        if failure != "stale":
            assert received == []


@pytest.mark.parametrize("output", [{"invalid": "output"}, {"why": "я" * 25000}])
def test_invalid_provider_output_consumes_without_result(gateway, monkeypatch, output):
    svc, req, *_ = gateway
    raw, signed = svc.issue(req, svc.personal_claim(req))
    obj = parse(raw)
    with callback_server(svc, monkeypatch) as (url, _), node_worker() as worker:
        value = command(raw, signed, url, output=output)
        assert invoke(worker, value)["status"] != 200
        assert stats(worker)["routerEntries"] == 1
        assert invoke(worker, value)["status"] == 409
        assert stats(worker)["routerEntries"] == 1
    with svc.db.session() as session:
        assert session.get(Ticket, UUID(obj.ticket_id)).state == "consumed"


def test_actual_frozen_reading_context_and_shared_claim(system, monkeypatch):
    db, client, _ = system
    owner, _ = bootstrap(client, "husband")
    h = headers(owner)
    attempt, _ = start(client, h, eid="cambridge-04-test-01")
    qid = "cambridge-04-test-01-q-01"
    response = client.post(
        f"/api/v1/reading/attempts/{attempt['id']}/submit",
        headers=h,
        json=submit_payload(attempt, {qid: ""}),
    )
    assert response.status_code == 200, response.text
    with db.session() as session:
        uid = session.get(ReadingAttemptRow, attempt["id"]).learner_id
    req = ReviewRequest("reading", uid, attempt["id"], qid)
    from app.modules.practice.ai_gateway.protocol import Claim
    from app.modules.practice.ai_gateway.service import authoritative

    binding = authoritative(db, req, "shared")
    assert binding.shared_key
    from app.modules.practice.shared_adapters import source_key
    from app.modules.reading.router import get_reading_service

    service = get_reading_service()
    ctx = ReadingAIReview(service).context(req.uid, req.attempt_id, qid)
    frozen, _ = PersonalReviews(db).load(req)
    key = source_key("reading", frozen, ctx, service)
    from app.modules.practice.shared_reviews import SharedReviewRepository

    lease = SharedReviewRepository(db).claim(key, lease_seconds=65, overall_seconds=65).lease
    svc = TicketService(db, settings())
    raw, signed = svc.issue(
        req,
        Claim(
            kind="shared", identity=key.cache_key, fence=lease.fence, lease_token=str(lease.token)
        ),
    )
    with callback_server(svc, monkeypatch) as (url, _), node_worker() as worker:
        result = invoke(worker, command(raw, signed, url, output=model_for(ctx)))
        assert result["status"] == 200, result
        assert result["routerEntries"] == 1
    assert not get_settings().shared_ai_review_enabled


def test_callback_requires_directional_hmac_and_rejects_duplicates(gateway, monkeypatch):
    from app.modules.practice.ai_gateway.protocol import Redemption, serialize, sha, sign

    svc, req, *_ = gateway
    raw, _ = svc.issue(req, svc.personal_claim(req))
    obj = parse(raw)
    redemption = Redemption(
        inference=obj, inference_body_sha256=sha(raw), redemption_id=str(uuid4())
    )
    callback_raw = serialize(redemption)
    signed = sign(
        callback_raw,
        obj,
        kid="callback-test",
        keys={"callback-test": bytes.fromhex("22" * 32)},
        path=CALLBACK_PATH,
        audience="alua-backend:local",
    )
    monkeypatch.setattr(callback_module, "get_settings", lambda: svc.settings)
    monkeypatch.setattr(callback_module, "get_database", lambda: svc.db)
    app = FastAPI()
    app.include_router(callback_module.router, prefix="/api/v1")
    with TestClient(app) as client:
        assert (
            client.post(
                CALLBACK_PATH, content=callback_raw, headers={"Authorization": "Bearer fixture"}
            ).status_code
            == 401
        )
        duplicate = list(signed.items()) + [("x-alua-ai-kid", "callback-test")]
        assert (
            client.post(CALLBACK_PATH, content=callback_raw, headers=duplicate).status_code == 401
        )
        assert (
            client.post(CALLBACK_PATH, content=callback_raw + b" ", headers=signed).status_code
            == 401
        )
        assert client.post(CALLBACK_PATH, content=callback_raw, headers=signed).status_code == 200
        assert client.post(CALLBACK_PATH, content=callback_raw, headers=signed).status_code == 409


def test_python_typescript_shared_golden_fixture():
    result = subprocess.run(
        ["node", str(ROOT / "web/scripts/test-ai-gateway.cjs"), "--protocol"],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    assert json.loads(result.stdout) == {"protocol_checks": 82, "status": "passed"}
