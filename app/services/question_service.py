from sqlalchemy.orm import Session

from app.integrations.embeddings.base import EmbeddingProvider
from app.models.entities import Chat, User
from app.models.knowledge import QuestionEvent, QuestionEventStatus
from app.repositories.knowledge import KnowledgeRepository
from app.services.audit_log_service import AuditLogService
from app.services.semantic_search_service import SearchResult, SemanticSearchService
from app.services.text import normalize_question


class QuestionService:
    def __init__(self, db: Session, embedding_provider: EmbeddingProvider) -> None:
        self.db = db
        self.repo = KnowledgeRepository(db)
        self.search = SemanticSearchService(db, embedding_provider)
        self.audit = AuditLogService(db)

    def handle_question(
        self, chat: Chat, user: User, telegram_message_id: int, text: str
    ) -> tuple[QuestionEvent, SearchResult | None]:
        existing = self.repo.get_event_by_message(chat.id, telegram_message_id)
        if existing:
            if existing.matched_knowledge_item_id:
                item = self.repo.get(existing.matched_knowledge_item_id)
                if item:
                    return existing, SearchResult(item=item, score=existing.similarity_score or 0.0)
            return existing, None
        outcome = self.search.search(chat.id, text, chat.confidence_threshold)
        result = outcome.result
        if result:
            result.item.usage_count += 1
            event = self.repo.create_event(
                chat_id=chat.id,
                user_id=user.id,
                telegram_message_id=telegram_message_id,
                question_text=text,
                normalized_question=normalize_question(text, chat.bot_username),
                matched_knowledge_item_id=result.item.id,
                similarity_score=result.score,
                status=QuestionEventStatus.ANSWERED.value,
                query_embedding=outcome.query_embedding,
            )
            self.audit.log("bot", "question.answered", event_id=event.id, item_id=result.item.id)
            return event, result
        event = self.repo.create_event(
            chat_id=chat.id,
            user_id=user.id,
            telegram_message_id=telegram_message_id,
            question_text=text,
            normalized_question=normalize_question(text, chat.bot_username),
            status=QuestionEventStatus.ESCALATED.value,
            query_embedding=outcome.query_embedding,
        )
        self.audit.log("bot", "question.escalated", event_id=event.id)
        return event, None
