from app.models.entities import Chat
from app.models.knowledge import KnowledgeStatus
from app.services.knowledge_service import KnowledgeService
from app.services.semantic_search_service import SemanticSearchService


def test_semantic_search_threshold(db, provider) -> None:
    chat = Chat(
        telegram_chat_id=1, title="chat", bot_username="support_bot", confidence_threshold=0.5
    )
    db.add(chat)
    db.flush()
    KnowledgeService(db, provider).create_item(
        chat.id,
        "когда откроется доступ",
        "после оплаты",
        status=KnowledgeStatus.APPROVED.value,
    )
    result = SemanticSearchService(db, provider).find_best(chat.id, "когда доступ откроется", 0.5)
    assert result is not None
    assert result.score >= 0.5


def test_semantic_search_returns_none_below_threshold(db, provider) -> None:
    chat = Chat(
        telegram_chat_id=1, title="chat", bot_username="support_bot", confidence_threshold=0.99
    )
    db.add(chat)
    db.flush()
    KnowledgeService(db, provider).create_item(chat.id, "пароль", "восстановите", status="approved")
    assert SemanticSearchService(db, provider).find_best(chat.id, "тарифы", 0.99) is None
