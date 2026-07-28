from fastapi import APIRouter

from app.api.deps import AdminToken, DbSession
from app.schemas.knowledge import KnowledgeItemRead
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
def summary(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return AnalyticsService(db).summary(chat_id=chat_id)


@router.get("/top-questions")
def top_questions(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return AnalyticsService(db).top_questions(chat_id=chat_id)


@router.get("/bot-effectiveness")
def bot_effectiveness(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return AnalyticsService(db).summary(chat_id=chat_id)


@router.get("/no-match-topics")
def no_match_topics(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return AnalyticsService(db).no_match_topics(chat_id=chat_id)


@router.get("/top-knowledge-items", response_model=list[KnowledgeItemRead])
def top_knowledge_items(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return AnalyticsService(db).top_knowledge_items(chat_id=chat_id)


@router.get("/false-matches")
def false_matches(db: DbSession, _: AdminToken, chat_id: int | None = None):
    return AnalyticsService(db).false_matches(chat_id=chat_id)
