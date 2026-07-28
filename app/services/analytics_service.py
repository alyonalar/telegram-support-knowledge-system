from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.models.knowledge import AnswerFeedback, KnowledgeItem, QuestionEvent, QuestionEventStatus


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def summary(self, chat_id: int | None = None) -> dict[str, float | int]:
        total_query = self.db.query(func.count(QuestionEvent.id))
        answered_query = self.db.query(func.count(QuestionEvent.id)).filter(
            QuestionEvent.status == QuestionEventStatus.ANSWERED.value
        )
        escalated_query = self.db.query(func.count(QuestionEvent.id)).filter(
            QuestionEvent.status == QuestionEventStatus.ESCALATED.value
        )
        if chat_id is not None:
            total_query = total_query.filter(QuestionEvent.chat_id == chat_id)
            answered_query = answered_query.filter(QuestionEvent.chat_id == chat_id)
            escalated_query = escalated_query.filter(QuestionEvent.chat_id == chat_id)
        total = total_query.scalar() or 0
        answered = answered_query.scalar() or 0
        escalated = escalated_query.scalar() or 0
        automation_rate = round(answered / total * 100, 2) if total else 0.0
        return {
            "total_questions": total,
            "answered_by_bot": answered,
            "escalated_to_admin": escalated,
            "automation_rate": automation_rate,
        }

    def top_questions(
        self, limit: int = 10, chat_id: int | None = None
    ) -> list[dict[str, int | str]]:
        query = self.db.query(
            QuestionEvent.normalized_question, func.count(QuestionEvent.id).label("count")
        )
        if chat_id is not None:
            query = query.filter(QuestionEvent.chat_id == chat_id)
        rows = (
            query.group_by(QuestionEvent.normalized_question)
            .order_by(desc("count"))
            .limit(limit)
            .all()
        )
        return [{"question": row[0], "count": row[1]} for row in rows]

    def no_match_topics(
        self, limit: int = 10, chat_id: int | None = None
    ) -> list[dict[str, int | str]]:
        query = self.db.query(
            QuestionEvent.normalized_question, func.count(QuestionEvent.id).label("count")
        ).filter(QuestionEvent.status == QuestionEventStatus.ESCALATED.value)
        if chat_id is not None:
            query = query.filter(QuestionEvent.chat_id == chat_id)
        rows = (
            query.group_by(QuestionEvent.normalized_question)
            .order_by(desc("count"))
            .limit(limit)
            .all()
        )
        return [{"question": row[0], "count": row[1]} for row in rows]

    def top_knowledge_items(
        self, limit: int = 10, chat_id: int | None = None
    ) -> list[KnowledgeItem]:
        query = self.db.query(KnowledgeItem)
        if chat_id is not None:
            query = query.filter(KnowledgeItem.chat_id == chat_id)
        return query.order_by(KnowledgeItem.usage_count.desc()).limit(limit).all()

    def false_matches(self, chat_id: int | None = None, limit: int = 50) -> list[dict]:
        query = (
            self.db.query(AnswerFeedback, QuestionEvent, KnowledgeItem)
            .join(QuestionEvent, QuestionEvent.id == AnswerFeedback.question_event_id)
            .join(KnowledgeItem, KnowledgeItem.id == AnswerFeedback.knowledge_item_id)
            .filter(AnswerFeedback.is_helpful.is_(False))
        )
        if chat_id is not None:
            query = query.filter(QuestionEvent.chat_id == chat_id)
        rows = query.order_by(AnswerFeedback.id.desc()).limit(limit).all()
        return [
            {
                "event_id": event.id,
                "question": event.question_text,
                "knowledge_item_id": item.id,
                "answer": item.answer,
                "similarity_score": event.similarity_score,
                "created_at": feedback.created_at,
            }
            for feedback, event, item in rows
        ]
