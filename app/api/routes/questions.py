from fastapi import APIRouter

from app.api.deps import AdminToken, DbSession
from app.models.knowledge import QuestionEventStatus
from app.repositories.knowledge import KnowledgeRepository
from app.schemas.knowledge import QuestionEventRead

router = APIRouter(prefix="/questions", tags=["questions"])


@router.get("/events", response_model=list[QuestionEventRead])
def events(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return KnowledgeRepository(db).list_events(chat_id=chat_id)


@router.get("/unanswered", response_model=list[QuestionEventRead])
def unanswered(db: DbSession, _: AdminToken, chat_id: int | None = None):
    if chat_id is None:
        return KnowledgeRepository(db).list_unresolved(None, limit=100)
    return KnowledgeRepository(db).list_unresolved(chat_id, limit=100)


@router.get("/escalated", response_model=list[QuestionEventRead])
def escalated(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return KnowledgeRepository(db).list_events(QuestionEventStatus.ESCALATED.value, chat_id=chat_id)
