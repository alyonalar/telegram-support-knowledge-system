from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.knowledge import AnswerFeedback, KnowledgeReviewFlag
from app.repositories.knowledge import KnowledgeRepository
from app.repositories.users import UserRepository
from app.services.audit_log_service import AuditLogService


@dataclass(frozen=True)
class FeedbackResult:
    feedback: AnswerFeedback
    review_created: bool


class FeedbackService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = KnowledgeRepository(db)

    def record(self, event_id: int, telegram_user_id: int, helpful: bool) -> FeedbackResult:
        event = self.repo.get_event(event_id)
        user = UserRepository(self.db).get(event.user_id) if event else None
        if event is None or user is None or user.telegram_id != telegram_user_id:
            raise PermissionError("Оценить ответ может только автор вопроса.")
        if event.matched_knowledge_item_id is None:
            raise ValueError("У этого вопроса нет автоматического ответа.")
        feedback = self.repo.get_feedback(event_id)
        if feedback:
            feedback.is_helpful = helpful
        else:
            feedback = AnswerFeedback(
                question_event_id=event.id,
                knowledge_item_id=event.matched_knowledge_item_id,
                user_id=event.user_id,
                is_helpful=helpful,
            )
            self.db.add(feedback)
            self.db.flush()
        review_created = False
        if not helpful:
            review_created = self._open_review_if_needed(event.matched_knowledge_item_id)
        AuditLogService(self.db).log(
            "user",
            "answer.feedback",
            str(event.user_id),
            event_id=event.id,
            helpful=helpful,
        )
        return FeedbackResult(feedback=feedback, review_created=review_created)

    def _open_review_if_needed(self, item_id: int) -> bool:
        since = datetime.now(UTC) - timedelta(days=settings.review_window_days)
        negative_count = (
            self.db.query(func.count(distinct(AnswerFeedback.user_id)))
            .filter(
                AnswerFeedback.knowledge_item_id == item_id,
                AnswerFeedback.is_helpful.is_(False),
                AnswerFeedback.updated_at >= since,
            )
            .scalar()
            or 0
        )
        if negative_count < settings.review_negative_threshold:
            return False
        flag = (
            self.db.query(KnowledgeReviewFlag)
            .filter(
                KnowledgeReviewFlag.knowledge_item_id == item_id,
                KnowledgeReviewFlag.status == "open",
            )
            .first()
        )
        if flag is None:
            flag = KnowledgeReviewFlag(
                knowledge_item_id=item_id,
                negative_count=negative_count,
            )
            self.db.add(flag)
            created = True
        else:
            flag.negative_count = negative_count
            created = False
        item = self.repo.get(item_id)
        if item:
            item.review_status = "needs_review"
        return created
