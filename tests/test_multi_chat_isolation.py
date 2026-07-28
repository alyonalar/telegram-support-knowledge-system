from app.models.entities import Chat
from app.services.knowledge_service import KnowledgeService
from app.services.semantic_search_service import SemanticSearchService


def test_semantic_search_does_not_cross_chat_boundaries(db, provider) -> None:
    first_chat = Chat(telegram_chat_id=1, title="first", bot_username="support_bot")
    second_chat = Chat(telegram_chat_id=2, title="second", bot_username="support_bot")
    db.add_all([first_chat, second_chat])
    db.flush()

    service = KnowledgeService(db, provider)
    first_item = service.create_item(
        first_chat.id,
        "Как оплатить курс? Где внести оплату?",
        "Ответ для первого чата",
        status="approved",
    )
    second_item = service.create_item(
        second_chat.id,
        "Как оплатить курс? Где внести оплату?",
        "Ответ для второго чата",
        status="approved",
    )

    search = SemanticSearchService(db, provider)

    first_result = search.find_best(first_chat.id, "как оплатить курс", 0.1)
    second_result = search.find_best(second_chat.id, "как оплатить курс", 0.1)

    assert first_result is not None
    assert second_result is not None
    assert first_result.item.id == first_item.id
    assert second_result.item.id == second_item.id
    assert first_result.item.answer == "Ответ для первого чата"
    assert second_result.item.answer == "Ответ для второго чата"
