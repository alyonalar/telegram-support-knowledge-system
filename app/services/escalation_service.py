from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.models.entities import Chat
from app.models.knowledge import AdminReplyCandidate, AdminReplyCandidateStatus
from app.repositories.admins import AdminRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.audit_log_service import AuditLogService


class EscalationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = KnowledgeRepository(db)
        self.audit = AuditLogService(db)

    def admin_mention(self, chat: Chat) -> str:
        admins = AdminRepository(self.db).list_chat_admins(chat.id, notifications_only=True)
        mentions = [f"@{admin.username}" for admin in admins if admin.username]
        if mentions:
            return " ".join(mentions)
        if chat.fallback_admin and chat.fallback_admin.username:
            return f"@{chat.fallback_admin.username}"
        return "администратор"

    def suppression_reason(self, chat: Chat, now: datetime | None = None) -> str | None:
        current = now or datetime.now(UTC)
        if chat.escalation_muted_until:
            muted_until = chat.escalation_muted_until
            if muted_until.tzinfo is None:
                muted_until = muted_until.replace(tzinfo=UTC)
            if muted_until > current:
                return "muted"
        try:
            local = current.astimezone(ZoneInfo(chat.timezone))
        except ZoneInfoNotFoundError:
            local = current.astimezone(ZoneInfo("Asia/Qyzylorda"))
        start = chat.quiet_hours_start
        end = chat.quiet_hours_end
        if start <= end:
            quiet = start <= local.time() < end
        else:
            quiet = local.time() >= start or local.time() < end
        return "quiet_hours" if quiet else None

    def create_candidate(
        self,
        chat_id: int,
        admin_id: int,
        original_message_id: int,
        reply_message_id: int,
        question: str,
        answer: str,
        question_event_id: int | None = None,
    ) -> AdminReplyCandidate:
        existing = self.repo.get_candidate_by_reply(chat_id, reply_message_id)
        if existing:
            return existing
        candidate = self.repo.create_candidate(
            chat_id=chat_id,
            question_event_id=question_event_id,
            admin_id=admin_id,
            original_message_id=original_message_id,
            reply_message_id=reply_message_id,
            extracted_question=question,
            extracted_answer=answer,
            status=AdminReplyCandidateStatus.PENDING.value,
        )
        self.audit.log(
            "admin", "admin_reply_candidate.created", str(admin_id), candidate_id=candidate.id
        )
        return candidate
