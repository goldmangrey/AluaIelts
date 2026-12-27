from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import FileResponse

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.exceptions import NotFoundError
from app.db.database import get_database
from app.modules.reading.catalog import get_catalog
from app.modules.reading.repository import ReadingRepository
from app.modules.reading.schemas import (
    AnswerMutation,
    BatchMutation,
    CheckMutation,
    CreateAttempt,
    StateMutation,
    SubmitMutation,
)
from app.modules.reading.service import ReadingService


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/reading", tags=["reading"], dependencies=[Depends(get_current_user), Depends(no_store)]
)
Identity = Annotated[AuthenticatedUser, Depends(get_current_user)]


def get_reading_service() -> ReadingService:
    return ReadingService(ReadingRepository(get_database()), get_catalog())


Service = Annotated[ReadingService, Depends(get_reading_service)]


@router.get("/books")
def books(identity: Identity, service: Service):
    library = service.library(identity.uid)
    return {
        "items": [
            {
                "book_number": book,
                "exams": [e for e in library["items"] if e["source_book"] == book],
            }
            for book in service.catalog.manifest["books"]
        ],
        "dataset_version": library["dataset_version"],
    }


@router.get("/exams")
def exams(identity: Identity, service: Service, book: int | None = Query(None, ge=4, le=21)):
    return service.library(identity.uid, book)


@router.get("/exams/{exam_id}")
def exam(exam_id: str, identity: Identity, service: Service):
    entry = service.catalog.enabled(exam_id)
    metadata = {k: v for k, v in entry.items() if k != "answer_key_hash"}
    return service.catalog.public_exam(service.catalog.exams[exam_id]) | {"metadata": metadata}


@router.post("/attempts", status_code=201)
def create_attempt(request: CreateAttempt, identity: Identity, service: Service):
    created = service.create(identity.uid, request)
    from app.modules.analytics.service import track_event_and_activity

    attempt_id = str(created.get("id", "")) if isinstance(created, dict) else ""
    track_event_and_activity(
        "reading_test_started",
        "reading_started_count",
        learner_id=identity.uid,
        module="reading",
        properties={"exam_id": request.exam_id, "attempt_id": attempt_id or None},
        deduplication_key=f"reading_test_started:{attempt_id}" if attempt_id else None,
    )
    return created


@router.get("/attempts")
def attempts(
    identity: Identity,
    service: Service,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return service.list(identity.uid, limit, offset)


@router.get("/attempts/{attempt_id}")
def attempt(attempt_id: UUID, identity: Identity, service: Service):
    return service.get(identity.uid, str(attempt_id))


@router.put("/attempts/{attempt_id}/answers/{question_id}")
def answer(
    attempt_id: UUID,
    question_id: str,
    request: AnswerMutation,
    identity: Identity,
    service: Service,
):
    return service.mutate(identity.uid, str(attempt_id), "answer", request, question_id=question_id)


@router.post("/attempts/{attempt_id}/sync")
def sync(attempt_id: UUID, request: BatchMutation, identity: Identity, service: Service):
    return service.mutate(identity.uid, str(attempt_id), "batch", request)


@router.patch("/attempts/{attempt_id}/state")
def state(attempt_id: UUID, request: StateMutation, identity: Identity, service: Service):
    return service.mutate(identity.uid, str(attempt_id), "state", request)


@router.post("/attempts/{attempt_id}/check")
def check(attempt_id: UUID, request: CheckMutation, identity: Identity, service: Service):
    return service.mutate(identity.uid, str(attempt_id), "check", request)


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: UUID, request: SubmitMutation, identity: Identity, service: Service):
    submitted = service.mutate(identity.uid, str(attempt_id), "submit", request)
    from app.modules.analytics.service import track_event_and_activity

    track_event_and_activity(
        "reading_test_completed",
        "reading_completed_count",
        learner_id=identity.uid,
        module="reading",
        properties={"attempt_id": str(attempt_id)},
        deduplication_key=f"reading_test_completed:{attempt_id}",
    )
    return submitted


@router.get("/attempts/{attempt_id}/result")
def result(attempt_id: UUID, identity: Identity, service: Service):
    return service.result(identity.uid, str(attempt_id))


@router.get("/assets/{asset_id}")
def asset(asset_id: str, request: Request, identity: Identity):
    catalog = get_catalog()
    value = catalog.assets.get(asset_id)
    if value is None:
        raise NotFoundError("Reading asset not found.")
    etag = '"' + value["sha256"] + '"'
    headers = {
        "ETag": etag,
        "Cache-Control": "private, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
        "Vary": "Authorization",
        "X-Image-Width": str(value["width"]),
        "X-Image-Height": str(value["height"]),
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(catalog.path(value["path"]), media_type="image/png", headers=headers)


@router.get("/attempts/{attempt_id}/ai-review/{question_id}/context")
def ai_context(
    attempt_id: UUID,
    question_id: Annotated[str, Path(min_length=1, max_length=96, pattern=r"^[-A-Za-z0-9_]+$")],
    identity: Identity,
    service: Service,
):
    from app.modules.reading.ai_review import ReadingAIReview, context_quota

    context = ReadingAIReview(service).context(identity.uid, str(attempt_id), question_id)
    context_quota(identity.uid)
    return context


@router.post("/attempts/{attempt_id}/ai-review/{question_id}")
async def ai_explanation(
    attempt_id: UUID,
    question_id: Annotated[str, Path(min_length=1, max_length=96, pattern=r"^[-A-Za-z0-9_]+$")],
    request: Request,
    identity: Identity,
    service: Service,
):
    from app.modules.practice.review_runtime import run_review
    from app.modules.reading.ai_review import ReadingAIReview

    return await run_review(
        request, ReadingAIReview(service).explain,
        identity.uid, str(attempt_id), question_id, request.headers.get("authorization", "")
    )
