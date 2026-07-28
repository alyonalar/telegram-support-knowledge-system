from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.integrations.embeddings.base import EmbeddingProvider
from app.models.knowledge import (
    AdminReplyCandidate,
    AdminReplyCandidateStatus,
    KnowledgeItem,
    KnowledgeItemRevision,
    KnowledgePhrase,
    KnowledgeSourceType,
    KnowledgeStatus,
)
from app.repositories.knowledge import KnowledgeRepository
from app.services.audit_log_service import AuditLogService
from app.services.text import normalize_question


class KnowledgeService:
    def __init__(self, db: Session, embedding_provider: EmbeddingProvider) -> None:
        self.db = db
        self.embedding_provider = embedding_provider
        self.repo = KnowledgeRepository(db)
        self.audit = AuditLogService(db)

    def create_item(
        self,
        chat_id: int,
        question: str,
        answer: str,
        source_type: str = KnowledgeSourceType.MANUAL.value,
        status: str = KnowledgeStatus.DRAFT.value,
        created_by_admin_id: int | None = None,
    ) -> KnowledgeItem:
        normalized = normalize_question(question)
        item = self.repo.create(
            chat_id=chat_id,
            question=question,
            normalized_question=normalized,
            answer=answer,
            embedding=self.embedding_provider.embed(normalized),
            source_type=source_type,
            status=status,
            created_by_admin_id=created_by_admin_id,
        )
        self.repo.create_phrase(
            knowledge_item_id=item.id,
            text=question,
            normalized_text=normalized,
            embedding=list(item.embedding),
            is_primary=True,
            embedding_model=self.embedding_provider.__class__.__name__,
        )
        self.audit.log("system", "knowledge_item.created", item_id=item.id, status=status)
        return item

    def _snapshot(self, item: KnowledgeItem) -> dict:
        return {
            "question": item.question,
            "answer": item.answer,
            "status": item.status,
            "phrases": [
                {"text": phrase.text, "is_primary": phrase.is_primary}
                for phrase in self.repo.list_phrases(item.id)
            ],
        }

    def _revision(
        self,
        item: KnowledgeItem,
        change_type: str,
        changed_by_admin_id: int | None,
    ) -> KnowledgeItemRevision:
        return self.repo.create_revision(
            knowledge_item_id=item.id,
            changed_by_admin_id=changed_by_admin_id,
            change_type=change_type,
            snapshot=self._snapshot(item),
        )

    def update_item(
        self,
        item_id: int,
        changed_by_admin_id: int | None = None,
        **data,
    ) -> KnowledgeItem:  # type: ignore[no-untyped-def]
        item = self.repo.get(item_id)
        if item is None:
            raise ValueError("knowledge item not found")
        self._revision(item, "update", changed_by_admin_id)
        if "question" in data and data["question"]:
            data["normalized_question"] = normalize_question(data["question"])
            data["embedding"] = self.embedding_provider.embed(data["normalized_question"])
            primary = next((p for p in self.repo.list_phrases(item.id) if p.is_primary), None)
            if primary:
                primary.text = data["question"]
                primary.normalized_text = data["normalized_question"]
                primary.embedding = data["embedding"]
        for key, value in data.items():
            if value is not None:
                setattr(item, key, value)
        self.audit.log("system", "knowledge_item.updated", item_id=item.id)
        return item

    def approve_item(self, item_id: int, changed_by_admin_id: int | None = None) -> KnowledgeItem:
        return self.update_item(
            item_id,
            changed_by_admin_id=changed_by_admin_id,
            status=KnowledgeStatus.APPROVED.value,
        )

    def archive_item(
        self,
        item_id: int,
        admin_id: int | None = None,
        reason: str | None = None,
    ) -> KnowledgeItem:
        item = self.update_item(
            item_id,
            changed_by_admin_id=admin_id,
            status=KnowledgeStatus.ARCHIVED.value,
        )
        item.archived_at = datetime.now(UTC)
        item.archived_by_admin_id = admin_id
        item.archive_reason = reason
        return item

    def restore_item(self, item_id: int, admin_id: int | None = None) -> KnowledgeItem:
        item = self.update_item(
            item_id,
            changed_by_admin_id=admin_id,
            status=KnowledgeStatus.APPROVED.value,
        )
        item.archived_at = None
        item.archived_by_admin_id = None
        item.archive_reason = None
        return item

    def add_phrase(self, item_id: int, text: str, admin_id: int | None = None) -> KnowledgePhrase:
        item = self.repo.get(item_id)
        if item is None:
            raise ValueError("knowledge item not found")
        normalized = normalize_question(text)
        if not normalized:
            raise ValueError("phrase cannot be empty")
        if any(p.normalized_text == normalized for p in self.repo.list_phrases(item_id)):
            raise ValueError("phrase already exists")
        self._revision(item, "phrase.add", admin_id)
        phrase = self.repo.create_phrase(
            knowledge_item_id=item.id,
            text=text,
            normalized_text=normalized,
            embedding=self.embedding_provider.embed(normalized),
            is_primary=False,
            embedding_model=self.embedding_provider.__class__.__name__,
        )
        self.audit.log(
            "admin",
            "knowledge_phrase.created",
            str(admin_id) if admin_id else None,
            phrase_id=phrase.id,
        )
        return phrase

    def update_phrase(
        self,
        item_id: int,
        phrase_id: int,
        text: str,
        admin_id: int | None = None,
    ) -> KnowledgePhrase:
        item = self.repo.get(item_id)
        phrase = self.repo.get_phrase(phrase_id)
        if item is None or phrase is None or phrase.knowledge_item_id != item_id:
            raise ValueError("phrase not found")
        normalized = normalize_question(text)
        if not normalized:
            raise ValueError("phrase cannot be empty")
        if any(
            p.id != phrase.id and p.normalized_text == normalized
            for p in self.repo.list_phrases(item_id)
        ):
            raise ValueError("phrase already exists")
        self._revision(item, "phrase.update", admin_id)
        phrase.text = text
        phrase.normalized_text = normalized
        phrase.embedding = self.embedding_provider.embed(normalized)
        if phrase.is_primary:
            item.question = text
            item.normalized_question = normalized
            item.embedding = phrase.embedding
        return phrase

    def delete_phrase(
        self,
        item_id: int,
        phrase_id: int,
        admin_id: int | None = None,
    ) -> None:
        item = self.repo.get(item_id)
        phrase = self.repo.get_phrase(phrase_id)
        if item is None or phrase is None or phrase.knowledge_item_id != item_id:
            raise ValueError("phrase not found")
        phrases = self.repo.list_phrases(item_id)
        if phrase.is_primary or len(phrases) <= 1:
            raise ValueError("primary or last phrase cannot be deleted")
        self._revision(item, "phrase.delete", admin_id)
        self.db.delete(phrase)

    def restore_revision(
        self,
        item_id: int,
        revision_id: int,
        admin_id: int | None = None,
    ) -> KnowledgeItem:
        item = self.repo.get(item_id)
        revision = self.repo.get_revision(revision_id)
        if item is None or revision is None or revision.knowledge_item_id != item_id:
            raise ValueError("revision not found")
        self._revision(item, "revision.restore", admin_id)
        snapshot = revision.snapshot
        phrases = snapshot.get("phrases") or [{"text": snapshot["question"], "is_primary": True}]
        for phrase in self.repo.list_phrases(item.id):
            self.db.delete(phrase)
        self.db.flush()
        primary_text = next((p["text"] for p in phrases if p.get("is_primary")), phrases[0]["text"])
        primary_normalized = normalize_question(primary_text)
        primary_embedding = self.embedding_provider.embed(primary_normalized)
        item.question = primary_text
        item.normalized_question = primary_normalized
        item.embedding = primary_embedding
        item.answer = snapshot["answer"]
        item.status = snapshot["status"]
        for phrase_data in phrases:
            normalized = normalize_question(phrase_data["text"])
            self.repo.create_phrase(
                knowledge_item_id=item.id,
                text=phrase_data["text"],
                normalized_text=normalized,
                embedding=self.embedding_provider.embed(normalized),
                is_primary=bool(phrase_data.get("is_primary")),
                embedding_model=self.embedding_provider.__class__.__name__,
            )
        if item.status != KnowledgeStatus.ARCHIVED.value:
            item.archived_at = None
            item.archived_by_admin_id = None
            item.archive_reason = None
        self.audit.log(
            "admin",
            "knowledge_item.revision_restored",
            str(admin_id) if admin_id else None,
            item_id=item.id,
            revision_id=revision.id,
        )
        return item

    def regenerate_embeddings(self, item_id: int) -> KnowledgeItem:
        item = self.repo.get(item_id)
        if item is None:
            raise ValueError("knowledge item not found")
        phrases = self.repo.list_phrases(item.id)
        if not phrases:
            raise ValueError("knowledge item has no search phrases")
        primary = next((phrase for phrase in phrases if phrase.is_primary), None)
        if primary is None:
            raise ValueError("knowledge item has no primary phrase")
        provider_name = self.embedding_provider.__class__.__name__
        for phrase in phrases:
            normalized = normalize_question(phrase.text)
            if not normalized:
                raise ValueError(f"knowledge phrase {phrase.id} is empty after normalization")
            phrase.normalized_text = normalized
            phrase.embedding = self.embedding_provider.embed(normalized)
            phrase.embedding_model = provider_name
        item.question = primary.text
        item.normalized_question = primary.normalized_text
        item.embedding = list(primary.embedding)
        self.audit.log(
            "system",
            "knowledge_item.embeddings_regenerated",
            item_id=item.id,
            phrase_count=len(phrases),
            embedding_model=provider_name,
        )
        return item

    def approve_candidate(self, candidate_id: int) -> AdminReplyCandidate:
        candidate = self.repo.get_candidate(candidate_id)
        if candidate is None:
            raise ValueError("candidate not found")

        event = None
        if candidate.question_event_id:
            event = self.repo.get_event_for_update(candidate.question_event_id)
            if event is None:
                raise ValueError("question event not found")

        candidate = self.repo.get_candidate_for_update(candidate_id)
        if candidate is None:
            raise ValueError("candidate not found")
        if candidate.status == AdminReplyCandidateStatus.APPROVED.value:
            return candidate
        if candidate.status != AdminReplyCandidateStatus.PENDING.value:
            raise ValueError("candidate already processed")

        if event is not None:
            if event.resolved_at is not None:
                raise ValueError("question already resolved")
        item = self.create_item(
            chat_id=candidate.chat_id,
            question=candidate.extracted_question,
            answer=candidate.extracted_answer,
            source_type=KnowledgeSourceType.ADMIN_REPLY.value,
            status=KnowledgeStatus.APPROVED.value,
            created_by_admin_id=candidate.admin_id,
        )
        candidate.status = AdminReplyCandidateStatus.APPROVED.value
        candidate.knowledge_item_id = item.id
        if event is not None:
            event.resolved_at = datetime.now(UTC)
            event.resolved_by_admin_id = candidate.admin_id
            for sibling in self.repo.list_pending_candidates_for_event(event.id, candidate.id):
                sibling.status = AdminReplyCandidateStatus.REJECTED.value
                self.audit.log(
                    "system",
                    "admin_reply_candidate.superseded",
                    candidate_id=sibling.id,
                    approved_candidate_id=candidate.id,
                )
        self.audit.log(
            "admin",
            "admin_reply_candidate.approved",
            str(candidate.admin_id),
            candidate_id=candidate.id,
        )
        return candidate

    def reject_candidate(self, candidate_id: int) -> AdminReplyCandidate:
        candidate = self.repo.get_candidate(candidate_id)
        if candidate is None:
            raise ValueError("candidate not found")

        event = None
        if candidate.question_event_id:
            event = self.repo.get_event_for_update(candidate.question_event_id)
            if event is None:
                raise ValueError("question event not found")

        candidate = self.repo.get_candidate_for_update(candidate_id)
        if candidate is None:
            raise ValueError("candidate not found")
        if candidate.status == AdminReplyCandidateStatus.REJECTED.value:
            return candidate
        if candidate.status != AdminReplyCandidateStatus.PENDING.value:
            raise ValueError("candidate already processed")

        if event is not None:
            if event.resolved_at is not None:
                raise ValueError("question already resolved")
        candidate.status = AdminReplyCandidateStatus.REJECTED.value
        self.audit.log(
            "admin",
            "admin_reply_candidate.rejected",
            str(candidate.admin_id),
            candidate_id=candidate.id,
        )
        return candidate
