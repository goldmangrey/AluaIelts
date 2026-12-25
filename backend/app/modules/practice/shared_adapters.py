"""Default-off real source adapters. No model routing changes or public inference API.

Only eligible closed-option incorrect answers and unanswered questions are shared.
Source digests are content identities, not semantic proof of model prose. Validators
remain responsible for evidence; unsupported/group-dependent contexts stay personal.
"""

import asyncio
import hashlib
import json
import math
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
import structlog
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.exceptions import AluaError, ExternalServiceError
from app.modules.listening.catalog import CONTENT
from app.modules.practice.ai_gateway.policy import (
    TRANSPORT_SECONDS,
    degraded,
    uses_gateway,
)
from app.modules.practice.review_orchestrator import (
    PersonalReviews,
    ReadOnlySharedMiss,
    ReviewOrchestrator,
    ReviewRequest,
    TransientGenerationError,
    TrustedAdapter,
)
from app.modules.practice.shared_reviews import (
    CHOICE_TYPES,
    EXACT_TEXT_SCHEMA,
    EXACT_TEXT_TYPES,
    SharedReviewRepository,
    TrustedValidatedReview,
    bounded_text,
    build_trusted_key,
    canonical_json,
)

# Backend-owned, independently audited audio/transcript binding. Missing entries fail closed.
AUDIO_PROVENANCE = CONTENT / "listening_audio_v1/shared_audio_provenance.json"


def digest(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def enabled(uid, module=None):
    settings = get_settings()
    participating = settings.shared_ai_review_enabled and (
        int(hashlib.sha256(uid.encode()).hexdigest()[:8], 16) % 100
        < settings.shared_ai_review_canary_percent
    )

    _log.info("ai_review.request", module=module, canary=participating)
    return participating


_log = structlog.get_logger(__name__)
_PRIVATE_FIELD = re.compile(
    r"\b(?:e-?mail|phone|telephone|contact|address|surname|first name|last name|"
    r"full name|passport|postcode|zip code|password|account number)\b",
    re.I,
)


def _one_letter_edit(first: str, second: str) -> bool:
    if not first.isalpha() or not second.isalpha() or min(len(first), len(second)) < 3:
        return False
    if len(first) == len(second):
        return sum(a != b for a, b in zip(first, second, strict=True)) == 1
    short, long = sorted((first, second), key=len)
    return len(long) == len(short) + 1 and any(
        short == long[:i] + long[i + 1 :] for i in range(len(long))
    )


def source_bounded_answer(answer: str, official_forms: list[str], field: str) -> bool:
    """Admit a narrow source-derived vocabulary. Comparison here never defines key equality."""
    if not bounded_text(answer) or _PRIVATE_FIELD.search(field):
        return False
    given = answer.lower().split()
    for variant in official_forms:
        if not isinstance(variant, str) or not bounded_text(variant):
            continue
        expected = variant.lower().split()
        if len(expected) != len(given):
            continue
        differences = [(a, b) for a, b in zip(given, expected, strict=True) if a != b]
        if not differences or len(differences) == 1 and _one_letter_edit(*differences[0]):
            return True
    return False


def _bypass(module, reason):
    _log.info("ai_review.eligibility_bypass", module=module, reason=reason)
    return None


def source_key(module, attempt, context, service):
    """Return None for unsafe equivalence. Errors in provenance never authorize sharing."""
    from app.modules.listening import ai_review as listening
    from app.modules.reading import ai_review as reading

    if context.get("unavailable_reason") or context.get("group_answers"):
        return _bypass(module, "context_or_group")
    qtype = context["question_type"]
    allowed = {
        "multiple_choice_single",
        "single_choice",
        "true_false_not_given",
        "yes_no_not_given",
        "sentence_completion",
        "summary_completion",
        "note_completion",
        "table_completion",
        "short_answer",
        "form_completion",
        "matching_information",
        "matching_features",
        "matching_sentence_endings",
    }
    if qtype not in allowed:
        return _bypass(module, "unsupported_type")
    snap = attempt.snapshot
    if module == "reading":
        saved = next(
            r for r in attempt.result["positions"] if r["question_id"] == context["question_id"]
        )
        key = next(k for k in snap["key"]["answers"] if k["question_id"] == context["question_id"])
        source = {
            "passage_id": context["passage_id"],
            "dataset_version": snap["exam"]["dataset_version"],
            "content_revision": snap["metadata"].get("content_revision"),
            "blocks": context["blocks"],
            "candidates": context["candidates"],
            "source_status": context["source_status"],
        }
        exam = snap["exam"]["id"]
        qid = context["question_id"]
        correct = saved["is_correct"]
        version = reading.VERSION
        official_forms = key.get("accepted_answers", [])
        simple_text = key.get("grading", {}).get("mode") == "variants"
    else:
        saved = next(
            r
            for r in attempt.result["questions"]
            if r["question_number"] == context["question_number"]
        )
        qid = saved["question_id"]
        # The frozen key is deliberately included in full: grading dependencies must not vanish.
        key = next(k for k in snap["key"]["answers"] if k["question_id"] == qid)
        if key.get("unordered_group") or any(
            saved["question_number"] in g["question_numbers"]
            for g in snap["key"].get("unordered_groups", [])
        ):
            return _bypass(module, "unordered_group")
        correct = saved["correct"]
        exam = snap["exam"]["exam_id"]
        version = listening.VERSION
        official_forms = key.get("explicit_slash_forms") or [key["official_answer"]]
        simple_text = (
            saved.get("key_verified") is True
            and not key.get("parenthetical_notation_requires_source_interpretation")
            and not any(
                rule["question_id"] == qid for rule in snap["key"].get("within_position_rules", [])
            )
        )
        part, group, question = listening.questions(snap["exam"])[qid]
        simple_text = (
            simple_text
            and question["input_type"] == "text"
            and group.get("presentation_mode") == "structured"
        )
        if group.get("question_type") in {"multiple_choice_multiple", "matching"}:
            return _bypass(module, "dependent_group")
        doc_path = listening.TRANSCRIPTS / (
            f"cambridge-{context['book']:02}-test-{context['test']:02}-"
            f"part-{context['part']:02}.json"
        )
        data = doc_path.read_bytes()
        manifest = json.loads((listening.TRANSCRIPTS / "manifest.json").read_bytes())
        expected = next(i["sha256"] for i in manifest["items"] if i["file"] == doc_path.name)
        if hashlib.sha256(data).hexdigest() != expected:
            return _bypass(module, "audio_manifest")
        doc = json.loads(data)
        if not doc.get("complete") or doc["segments"] != context["segments"]:
            return _bypass(module, "transcript")
        audio = snap["audio"].get(str(context["part"]), snap["audio"].get(context["part"]))
        if not audio or Path(audio["relative_path"]).stem != Path(doc["source_audio"]).stem:
            return _bypass(module, "audio_source")
        from app.modules.listening.provenance import binding_for

        binding, verified_doc = binding_for(
            service.catalog, exam, context["part"], audio, AUDIO_PROVENANCE, listening.TRANSCRIPTS
        )
        if verified_doc != doc:
            return _bypass(module, "provenance")
        audio_digest = binding["audio_sha256"]
        source = {
            "verified_binding": binding,
            "transcript": doc,
            "manifest_digest": digest(manifest),
            "audio_sha256": audio_digest,
            "duration": context["duration"],
        }
    if saved.get("grading_group") or saved.get("grading_issue") or type(correct) is not bool:
        return _bypass(module, "grading")
    answer = saved["user_answer"]
    if not isinstance(answer, str):
        return _bypass(module, "answer_shape")
    if correct:
        return _bypass(module, "correct")
    category = "UNANSWERED" if not answer.strip() else "INCORRECT"
    if category == "INCORRECT" and qtype in CHOICE_TYPES and context.get("options"):
        if answer not in {o["label"] for o in context["options"]}:
            return _bypass(module, "option")
    exact = category == "INCORRECT" and qtype not in CHOICE_TYPES
    max_words = (context.get("constraints") or {}).get("max_words")
    if exact and (
        (type(max_words) is int and len(answer.split()) > max_words)
        or context.get("options")
        or qtype not in EXACT_TEXT_TYPES
        or not simple_text
        or not source_bounded_answer(
            answer,
            official_forms,
            " ".join(str(context.get(field) or "") for field in ("question", "instructions")),
        )
    ):
        _log.debug("shared_review event=ineligible_text")
        return _bypass(module, "text_policy")
    identity_context = {
        k: v
        for k, v in context.items()
        if k
        not in {
            "learner_id",
            "attempt_id",
            "fingerprint",
            "user_answer",
            "is_correct",
            "category",
            "correct",
            "accepted_answers",
            "correct_answer",
        }
    }
    source_digest = digest(source)
    return build_trusted_key(
        {
            "key_schema_version": EXACT_TEXT_SCHEMA if exact else "shared-review-v1",
            "module": module,
            "exam_identity": exam,
            "question_identity": qid,
            "question_type": qtype,
            "source_digest": source_digest,
            "source_provenance": {
                "kind": "reading_frozen_v1" if module == "reading" else "listening_verified_v1",
                "fixture_id": exam,
                "digest": source_digest,
            },
            "question_context_digest": digest(identity_context),
            "grading_key_digest": digest(
                {"key": key, "policy": snap.get("grading_policy", "reading-v1")}
            ),
            "grading_policy_version": "frozen-grading-v1",
            "category": category,
            "answer_representation": "__UNANSWERED__" if category == "UNANSWERED" else answer,
            "accepted_variant": None,
            "group_context_digest": None,
            "language": "ru",
            "prompt_version": version + "-shared-v1",
            "validation_version": "source-validator-v1",
            "response_schema_version": "review-v1",
            "model_policy_version": "existing-router-v1",
        }
    )


async def infer(module, context, authorization):
    """Existing authenticated Worker route and unchanged provider router, bounded body."""
    settings = get_settings()
    if uses_gateway():
        raise ExternalServiceError("AI review is temporarily unavailable.")
    url = getattr(settings, f"{module}_ai_worker_url")
    parsed = urlparse(url)
    local = (
        settings.environment in {"local", "development"}
        and parsed.scheme == "http"
        and parsed.hostname in {"localhost", "127.0.0.1"}
    )
    if (
        parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path != f"/api/{module}/explain"
        or not (local or parsed.scheme == "https" and parsed.netloc == "alua.study")
    ):
        raise ValueError("Untrusted inference URL")
    payload = {"attempt_id": context["attempt_id"]}
    payload.update(
        {"question_id": context["question_id"]}
        if module == "reading"
        else {"question_number": context["question_number"]}
    )
    try:
        async with httpx.AsyncClient(timeout=43, follow_redirects=False) as client:
            async with client.stream(
                "POST", url, headers={"Authorization": authorization}, json=payload
            ) as response:
                if response.status_code in {408, 429, 500, 502, 503, 504}:
                    retry = response.headers.get("Retry-After", "0")
                    try:
                        seconds = (
                            int(retry)
                            if retry.isdigit()
                            else math.ceil(
                                (parsedate_to_datetime(retry) - datetime.now(UTC)).total_seconds()
                            )
                        )
                    except (ValueError, TypeError, OverflowError):
                        seconds = 0
                    raise TransientGenerationError(seconds)
                if response.status_code != 200:
                    raise ValueError("Inference rejected")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 20_000:
                        raise ValueError("Oversized inference response")
        data = json.loads(body)
        if data["fingerprint"] != context["fingerprint"]:
            raise ValueError("Context changed")
        return data["review"]
    except httpx.HTTPError as exc:
        raise TransientGenerationError() from exc


def dispatch(ai, module, uid, aid, question, authorization):
    try:
        return _dispatch(ai, module, uid, aid, question, authorization)
    except SQLAlchemyError as exc:
        raise ExternalServiceError("AI review is temporarily unavailable.") from exc


def _dispatch(ai, module, uid, aid, question, authorization):
    """Called only behind enabled(); None means trusted personal-only fallback."""
    from app.modules.listening.ai_review import allowance as listening_allowance
    from app.modules.practice.review_runtime import review_deadline
    from app.modules.reading.ai_review import allowance as reading_allowance
    from app.modules.reading.ai_review import validate as reading_validate

    deadline = review_deadline()
    db = ai.service.db if module == "listening" else ai.service.repo.database
    personal = PersonalReviews(db)
    request = ReviewRequest(module, uid, aid, str(question))
    attempt, previous = personal.load(request)
    if previous is not None:
        _log.info("ai_review.personal_cache_hit", module=module)
        return previous
    context = ai.context(uid, aid, question)
    try:
        key = source_key(module, attempt, context, ai.service)
    except (OSError, ValueError, KeyError, TypeError, StopIteration, AluaError):
        _log.info("ai_review.eligibility_bypass", module=module, reason="source_error")
        key = None
    if key is None:
        _log.info("ai_review.shared_ineligible", extra={"ai_review": {"module": module}})
        return None
    _log.info("ai_review.shared_eligible", extra={"ai_review": {"module": module}})
    validate = reading_validate if module == "reading" else ai.validate

    def checked(raw):
        if isinstance(raw, dict):
            serialized = canonical_json(raw)
            # Evidence IDs are opaque structural fields and can contain long digit runs.
            prose = " ".join(
                value
                for field, value in raw.items()
                if field
                in {
                    "why_user_answer_wrong",
                    "why_correct_answer_works",
                    "ielts_tip",
                    "what_happened",
                    "why",
                    "next_time",
                }
                and isinstance(value, str)
            )
            if (
                uid in serialized
                or aid in serialized
                or re.search(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,}|(?:\+?\d[\s().-]*){7,}", prose)
            ):
                raise ValueError("Non-shareable explanation")
        value = validate(context, raw)
        success = (
            value.get("evidence_status") == "found"
            if module == "reading"
            else value.get("evidence", {}).get("available") is True
        )
        if not success:
            raise ValueError("Evidence unavailable")
        return value

    async def generate(_):
        allowance = reading_allowance if module == "reading" else listening_allowance
        try:
            with allowance(uid):
                _log.debug("shared_review event=generation_attempt")
                return await infer(module, context, authorization)
        except AluaError as exc:
            # A requesting learner's quota must not permanently poison a global key.
            if exc.status_code == 429:
                raise TransientGenerationError(5) from exc
            raise

    async def generate_claimed(_, lease, budget):
        from app.modules.practice.ai_gateway.admission import quarantine_shared
        from app.modules.practice.ai_gateway.protocol import Claim
        from app.modules.practice.ai_gateway.transport import infer as signed_infer

        allowance = reading_allowance if module == "reading" else listening_allowance
        try:
            with allowance(uid):
                response = await signed_infer(
                    db,
                    request,
                    Claim(
                        kind="shared",
                        identity=lease.cache_key,
                        fence=lease.fence,
                        lease_token=str(lease.token),
                    ),
                    budget=min(TRANSPORT_SECONDS, budget),
                )
                # Check current frozen input/context as well as the existing source adapter.
                fresh, _ = personal.load(request)
                if (
                    fresh.input_hash != attempt.input_hash
                    or ai.context(uid, aid, question) != context
                ):
                    raise ValueError("Context changed during inference")
                return response["review"]
        except BaseException as exc:
            from app.modules.practice.ai_gateway.budget import BudgetExceeded

            if isinstance(exc, BudgetExceeded):
                error = TransientGenerationError(5)
                error.public_error = exc
                raise error from exc
            try:
                quarantine_shared(db, lease)
            except (SQLAlchemyError, ValueError):
                pass
            if isinstance(exc, AluaError) and exc.status_code in {429, 503}:
                raise TransientGenerationError(5) from exc
            raise

    def validated(_, supplied, raw):
        if source_key(module, attempt, context, ai.service) != supplied:
            raise ValueError("Source changed during inference")
        checked(raw)
        doc = supplied.document
        return TrustedValidatedReview(
            validation_scope=doc["source_provenance"]["kind"],
            source_digest=doc["source_digest"],
            fixture_id=doc["source_provenance"]["fixture_id"],
            validation_version=doc["validation_version"],
            raw_review=raw,
            evidence_provenance={"source_digest": doc["source_digest"]},
            generation_metadata={"policy": "existing-router-v1"},
        )

    def revalidate(_, result):
        try:
            # Recheck manifest binding and raw evidence without scanning audio.
            return source_key(module, attempt, context, ai.service) == result.key and bool(
                checked(result.raw_review)
            )
        except (OSError, ValueError, KeyError, TypeError, AluaError):
            return False

    def assemble(_, result, cached):
        value = checked(result.raw_review)
        if module == "reading":
            return {
                "question_id": question,
                "fingerprint": context["fingerprint"],
                "review": value,
                "cached": cached,
                "source_status": context["source_status"],
            }
        return {**value, "cached": cached}

    def publish_current(session):
        from app.modules.practice.ai_gateway.service import TicketService

        TicketService._attempt(session, request, attempt.input_hash)

    adapter = TrustedAdapter(
        lambda _: key,
        generate,
        validated,
        revalidate,
        assemble,
        generate_claimed=generate_claimed if uses_gateway() else None,
        publish_current=publish_current if uses_gateway() else None,
    )
    service = ReviewOrchestrator(personal, SharedReviewRepository(db))
    write_enabled = get_settings().shared_ai_review_write_enabled and not degraded()
    try:
        return asyncio.run(
            service.review(
                request,
                adapter,
                write_enabled=write_enabled,
                deadline=deadline,
                allow_read_only_miss=(not write_enabled) and (not degraded()),
            )
        )
    except ReadOnlySharedMiss:
        return None
