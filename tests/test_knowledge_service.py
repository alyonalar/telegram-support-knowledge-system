from app.models.entities import Chat
from app.models.knowledge import KnowledgeStatus
from app.services.knowledge_service import KnowledgeService


def test_create_knowledge_item(db, provider) -> None:
    chat = Chat(telegram_chat_id=1, title="chat", bot_username="support_bot")
    db.add(chat)
    db.flush()
    item = KnowledgeService(db, provider).create_item(
        chat.id, "Вопрос?", "Ответ", status=KnowledgeStatus.APPROVED.value
    )
    assert item.id is not None
    assert item.normalized_question == "вопрос"
    assert item.embedding
