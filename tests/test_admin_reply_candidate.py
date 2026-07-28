from app.models.entities import Admin, Chat
from app.services.escalation_service import EscalationService
from app.services.knowledge_service import KnowledgeService


def test_approve_admin_reply_candidate(db, provider) -> None:
    admin = Admin(telegram_id=10, username="admin", full_name="Admin")
    chat = Chat(telegram_chat_id=1, title="chat", bot_username="support_bot")
    db.add_all([admin, chat])
    db.flush()
    candidate = EscalationService(db).create_candidate(
        chat.id, admin.id, 1, 2, "Когда доступ?", "После оплаты"
    )
    approved = KnowledgeService(db, provider).approve_candidate(candidate.id)
    assert approved.status == "approved"
    assert approved.knowledge_item_id is not None
