from app.models.entities import Admin, Chat
from app.repositories.admins import AdminRepository
from app.services.admin_service import AdminService
from app.services.escalation_service import EscalationService


def test_chat_admin_membership(db) -> None:
    admin = Admin(telegram_id=10, username="admin", full_name="Admin")
    chat = Chat(telegram_chat_id=1, title="chat", bot_username="support_bot")
    db.add_all([admin, chat])
    db.flush()

    AdminService(db).add_admin_to_chat(chat.id, admin.id)

    assert AdminRepository(db).is_chat_admin(chat.id, admin.telegram_id)


def test_escalation_mentions_all_chat_admins(db) -> None:
    first = Admin(telegram_id=10, username="first_admin", full_name="First Admin")
    second = Admin(telegram_id=11, username="second_admin", full_name="Second Admin")
    chat = Chat(telegram_chat_id=1, title="chat", bot_username="support_bot")
    db.add_all([first, second, chat])
    db.flush()
    service = AdminService(db)
    service.add_admin_to_chat(chat.id, first.id)
    service.add_admin_to_chat(chat.id, second.id)

    assert EscalationService(db).admin_mention(chat) == "@first_admin @second_admin"
