from app.models.entities import Admin, Chat
from app.services.escalation_service import EscalationService


def test_escalation_candidate_created(db) -> None:
    admin = Admin(telegram_id=10, username="admin", full_name="Admin")
    chat = Chat(telegram_chat_id=1, title="chat", bot_username="support_bot")
    db.add_all([admin, chat])
    db.flush()
    candidate = EscalationService(db).create_candidate(
        chat.id, admin.id, 1, 2, "question", "answer"
    )
    assert candidate.status == "pending"
    assert candidate.extracted_answer == "answer"
