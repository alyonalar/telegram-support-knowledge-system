from __future__ import annotations

from app.models.knowledge import (
    AdminReplyCandidate,
    AnswerFeedback,
    KnowledgeItem,
    KnowledgeItemRevision,
    KnowledgePhrase,
    KnowledgeReviewFlag,
    QuestionEvent,
)
from app.repositories.base import Repository


class KnowledgeRepository(Repository):
    def list(
        self,
        chat_id: int | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[KnowledgeItem]:
        query = self.db.query(KnowledgeItem)
        if chat_id is not None:
            query = query.filter(KnowledgeItem.chat_id == chat_id)
        return query.order_by(KnowledgeItem.id.desc()).offset(offset).limit(limit).all()

    def get(self, item_id: int) -> KnowledgeItem | None:
        return self.db.get(KnowledgeItem, item_id)

    def create(self, **data) -> KnowledgeItem:  # type: ignore[no-untyped-def]
        row = KnowledgeItem(**data)
        self.db.add(row)
        self.db.flush()
        return row

    def list_events(
        self,
        status: str | None = None,
        chat_id: int | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[QuestionEvent]:
        query = self.db.query(QuestionEvent)
        if status:
            query = query.filter(QuestionEvent.status == status)
        if chat_id is not None:
            query = query.filter(QuestionEvent.chat_id == chat_id)
        return query.order_by(QuestionEvent.id.desc()).offset(offset).limit(limit).all()

    def create_event(self, **data) -> QuestionEvent:  # type: ignore[no-untyped-def]
        row = QuestionEvent(**data)
        self.db.add(row)
        self.db.flush()
        return row

    def get_event(self, event_id: int) -> QuestionEvent | None:
        return self.db.get(QuestionEvent, event_id)

    def get_event_for_update(self, event_id: int) -> QuestionEvent | None:
        return (
            self.db.query(QuestionEvent)
            .filter(QuestionEvent.id == event_id)
            .with_for_update()
            .populate_existing()
            .first()
        )

    def get_event_by_message(self, chat_id: int, telegram_message_id: int) -> QuestionEvent | None:
        return (
            self.db.query(QuestionEvent)
            .filter(
                QuestionEvent.chat_id == chat_id,
                QuestionEvent.telegram_message_id == telegram_message_id,
            )
            .first()
        )

    def list_unresolved(self, chat_id: int | None, limit: int = 10) -> list[QuestionEvent]:
        query = self.db.query(QuestionEvent).filter(
            QuestionEvent.status == "escalated",
            QuestionEvent.resolved_at.is_(None),
        )
        if chat_id is not None:
            query = query.filter(QuestionEvent.chat_id == chat_id)
        return query.order_by(QuestionEvent.id.desc()).limit(limit).all()

    def create_candidate(self, **data) -> AdminReplyCandidate:  # type: ignore[no-untyped-def]
        row = AdminReplyCandidate(**data)
        self.db.add(row)
        self.db.flush()
        return row

    def get_candidate(self, candidate_id: int) -> AdminReplyCandidate | None:
        return self.db.get(AdminReplyCandidate, candidate_id)

    def get_candidate_for_update(self, candidate_id: int) -> AdminReplyCandidate | None:
        return (
            self.db.query(AdminReplyCandidate)
            .filter(AdminReplyCandidate.id == candidate_id)
            .with_for_update()
            .populate_existing()
            .first()
        )

    def list_pending_candidates_for_event(
        self, event_id: int, exclude_candidate_id: int | None = None
    ) -> list[AdminReplyCandidate]:
        query = self.db.query(AdminReplyCandidate).filter(
            AdminReplyCandidate.question_event_id == event_id,
            AdminReplyCandidate.status == "pending",
        )
        if exclude_candidate_id is not None:
            query = query.filter(AdminReplyCandidate.id != exclude_candidate_id)
        return query.with_for_update().all()

    def get_candidate_by_reply(
        self, chat_id: int, reply_message_id: int
    ) -> AdminReplyCandidate | None:
        return (
            self.db.query(AdminReplyCandidate)
            .filter(
                AdminReplyCandidate.chat_id == chat_id,
                AdminReplyCandidate.reply_message_id == reply_message_id,
            )
            .first()
        )

    def create_phrase(self, **data) -> KnowledgePhrase:  # type: ignore[no-untyped-def]
        row = KnowledgePhrase(**data)
        self.db.add(row)
        self.db.flush()
        return row

    def get_phrase(self, phrase_id: int) -> KnowledgePhrase | None:
        return self.db.get(KnowledgePhrase, phrase_id)

    def list_phrases(self, item_id: int) -> list[KnowledgePhrase]:
        return (
            self.db.query(KnowledgePhrase)
            .filter(KnowledgePhrase.knowledge_item_id == item_id)
            .order_by(KnowledgePhrase.is_primary.desc(), KnowledgePhrase.id)
            .all()
        )

    def create_revision(self, **data) -> KnowledgeItemRevision:  # type: ignore[no-untyped-def]
        row = KnowledgeItemRevision(**data)
        self.db.add(row)
        self.db.flush()
        return row

    def list_revisions(self, item_id: int) -> list[KnowledgeItemRevision]:
        return (
            self.db.query(KnowledgeItemRevision)
            .filter(KnowledgeItemRevision.knowledge_item_id == item_id)
            .order_by(KnowledgeItemRevision.id.desc())
            .all()
        )

    def get_revision(self, revision_id: int) -> KnowledgeItemRevision | None:
        return self.db.get(KnowledgeItemRevision, revision_id)

    def get_feedback(self, event_id: int) -> AnswerFeedback | None:
        return (
            self.db.query(AnswerFeedback)
            .filter(AnswerFeedback.question_event_id == event_id)
            .first()
        )

    def list_open_reviews(self, chat_id: int) -> list[KnowledgeReviewFlag]:
        return (
            self.db.query(KnowledgeReviewFlag)
            .join(KnowledgeItem, KnowledgeItem.id == KnowledgeReviewFlag.knowledge_item_id)
            .filter(KnowledgeItem.chat_id == chat_id, KnowledgeReviewFlag.status == "open")
            .order_by(KnowledgeReviewFlag.id.desc())
            .all()
        )

    def get_review(self, flag_id: int) -> KnowledgeReviewFlag | None:
        return self.db.get(KnowledgeReviewFlag, flag_id)
