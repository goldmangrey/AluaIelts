"""Read-only operator CLI; never issues/revives tickets or exposes learner context.

Run against an explicitly selected database with a read-only operator role:
python -m app.modules.practice.ai_gateway.diagnostics --limit 20
"""

import argparse
import json
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import String, cast, func, or_, select, text

from app.core.config import get_settings
from app.db.database import Database, get_database
from app.modules import private_ai_cache as cache
from app.modules.practice.ai_gateway.models import PersonalJob, Ticket
from app.modules.practice.ai_gateway.personal import success
from app.modules.practice.ai_gateway.service import context_digest
from app.modules.practice.review_orchestrator import PersonalReviews, ReviewRequest
from app.modules.practice.shared_adapters import source_key
from app.modules.practice.shared_review_models import SharedAIReviewJobRow, SharedAIReviewRow


class ReadOnly(Database):
    def __init__(self, db):
        self.db, self.engine = db, db.engine

    @contextmanager
    def session(self):
        with self.db.session() as session:
            session.execute(text("SET TRANSACTION READ ONLY"))
            session.execute(text("SET LOCAL statement_timeout='1000ms'"))
            yield session


def read_context(db, req):
    """Reuse context construction with SELECT-only repositories, never FOR UPDATE."""
    if req.module == "reading":
        from app.modules.reading.ai_review import ReadingAIReview
        from app.modules.reading.catalog import get_catalog
        from app.modules.reading.repository import ReadingRepository
        from app.modules.reading.service import ReadingService

        class Repository(ReadingRepository):
            @contextmanager
            def transaction(self, uid):
                with self.database.session() as session:
                    yield session

            @staticmethod
            def attempt(session, uid, aid):
                return PersonalReviews._attempt(
                    session, ReviewRequest("reading", uid, aid, req.question)
                )

        service = ReadingService(Repository(db), get_catalog())
        return ReadingAIReview(service).context(req.uid, req.attempt_id, req.question), service
    from app.modules.listening.ai_review import AIReview
    from app.modules.listening.catalog import get_catalog
    from app.modules.listening.service import ListeningService

    class Service(ListeningService):
        @contextmanager
        def transaction(self, uid):
            with self.db.session() as session:
                yield session

        @staticmethod
        def owned(session, uid, aid):
            return PersonalReviews._attempt(
                session, ReviewRequest("listening", uid, aid, req.question)
            )

    listening_service = Service(db, get_catalog())
    return AIReview(listening_service).context(
        req.uid, req.attempt_id, int(req.question)
    ), listening_service


def validated_private(ticket, context):
    """Use existing validators without calling a generator or creating cache directories."""
    root = Path(getattr(get_settings(), f"{ticket.module}_ai_cache_root"))
    if not root.is_dir():
        return False
    if ticket.module == "reading":
        from app.modules.reading.ai_review import digest, validate

        key = digest([ticket.owner, ticket.attempt_id, ticket.question_id, context["fingerprint"]])
        data = cache.load(root / (key + ".json"))
        if data is None or data.get("fingerprint") != context["fingerprint"]:
            return False
        return success("reading", validate(context, data["raw"]))
    from app.modules.listening.ai_review import AIReview
    from app.modules.listening.catalog import digest

    key = digest([ticket.owner, ticket.attempt_id, int(ticket.question_id), context["fingerprint"]])
    data = cache.load(root / (key + ".json"))
    if data is None or data.get("fingerprint") != context["fingerprint"]:
        return False
    value = data["review"]
    raw = {k: value[k] for k in ("what_happened", "why", "next_time")}
    raw.update(segment_ids=value["evidence"]["segment_ids"], quote=value["evidence"]["quote"] or "")
    return success("listening", AIReview.validate(context, raw))


def observe(database, *, limit=20):
    if not 1 <= limit <= 100:
        raise ValueError("limit must be 1..100")
    db = ReadOnly(database)
    with db.session() as session:
        now = session.scalar(select(func.clock_timestamp()))
        tickets = list(
            session.scalars(
                select(Ticket)
                .where(
                    Ticket.state == "consumed",
                    or_(
                        select(PersonalJob.id)
                        .where(
                            cast(PersonalJob.id, String) == Ticket.claim_identity,
                            Ticket.scope == "personal",
                            PersonalJob.status != "completed",
                        )
                        .exists(),
                        select(SharedAIReviewJobRow.cache_key)
                        .where(
                            SharedAIReviewJobRow.cache_key == Ticket.claim_identity,
                            Ticket.scope == "shared",
                            SharedAIReviewJobRow.status != "completed",
                        )
                        .exists(),
                    ),
                )
                .order_by(Ticket.consumed_at.desc())
                .limit(limit)
            )
        )
    observations = []
    for ticket in tickets:
        with db.session() as session:
            model = PersonalJob if ticket.scope == "personal" else SharedAIReviewJobRow
            identity = ticket.claim_identity
            if ticket.scope == "personal":
                from uuid import UUID

                identity = UUID(identity)
            job = session.get(model, identity)
            if job is None or job.status == "completed":
                continue
            published = (
                session.get(SharedAIReviewRow, ticket.claim_identity)
                if ticket.scope == "shared"
                else None
            )
        req = ReviewRequest(ticket.module, ticket.owner, ticket.attempt_id, ticket.question_id)
        saved = private = current = False
        try:
            attempt, previous = PersonalReviews(db).load(req)
            context, service = read_context(db, req)
            saved = previous is not None
            if req.module == "reading":
                item = next(
                    r for r in attempt.result["positions"] if r["question_id"] == req.question
                )
                correct = item["is_correct"]
            else:
                item = next(
                    r
                    for r in attempt.result["questions"]
                    if r["question_number"] == int(req.question)
                )
                correct = item["correct"]
            context = {
                **context,
                "category": "UNANSWERED" if not item["user_answer"].strip() else "INCORRECT",
            }
            current = (
                correct is False
                and not item.get("grading_issue")
                and not context.get("unavailable_reason")
                and context_digest(req.module, attempt.input_hash, context) == ticket.context_digest
                and attempt.input_hash == ticket.input_hash
            )
            if current and ticket.scope == "shared":
                key = source_key(
                    req.module,
                    attempt,
                    {k: v for k, v in context.items() if k != "category"},
                    service,
                )
                current = (
                    key is not None
                    and key.cache_key == ticket.claim_identity
                    and key.document["source_digest"] == ticket.source_digest
                )
            if current and ticket.scope == "personal":
                private = validated_private(ticket, context)
        except Exception:
            # No exception text: validators/DB diagnostics may contain private context.
            current = False
        observations.append(
            dict(
                admission=str(job.id) if ticket.scope == "personal" else job.cache_key,
                module=ticket.module,
                scope=ticket.scope,
                status=job.status,
                fence=job.fence,
                consumed=True,
                saved_result=saved,
                validated_private_result=private,
                shared_publication_present=published is not None,
                source_current=current,
                age_seconds=max(0, int((now - ticket.consumed_at).total_seconds())),
                safe_recovery=current and (saved or private),
                operator_review=not (current and (saved or private)),
            )
        )
    return observations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    print(json.dumps(observe(get_database(), limit=args.limit), indent=2))


if __name__ == "__main__":
    main()
