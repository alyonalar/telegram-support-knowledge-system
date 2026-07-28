from datetime import UTC, datetime

import pytest

from app.models.entities import Admin, AdminRole, Chat, User
from app.models.knowledge import QuestionEvent
from app.repositories.admins import AdminRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.admin_service import AdminService
from app.services.escalation_service import EscalationService
from app.services.export_service import ExportService
from app.services.feedback_service import FeedbackService
from app.services.knowledge_service import KnowledgeService
from app.services.semantic_search_service import SemanticSearchService


def test_owner_has_global_access_but_regular_admin_is_chat_scoped(db) -> None:
    owner = Admin(telegram_id=1, username="owner", role=AdminRole.OWNER.value)
    regular = Admin(telegram_id=2, username="regular")
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    db.add_all([owner, regular, chat])
    db.flush()

    assert AdminRepository(db).is_chat_admin(chat.id, owner.telegram_id)
    assert not AdminRepository(db).is_chat_admin(chat.id, regular.telegram_id)
    AdminService(db).add_admin_to_chat(chat.id, regular.id)
    assert AdminRepository(db).is_chat_admin(chat.id, regular.telegram_id)


def test_owner_is_mentioned_only_when_subscribed(db) -> None:
    owner = Admin(telegram_id=1, username="owner", role=AdminRole.OWNER.value)
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    db.add_all([owner, chat])
    db.flush()

    assert EscalationService(db).admin_mention(chat) == "администратор"
    AdminService(db).add_admin_to_chat(chat.id, owner.id, receive_escalations=True)
    assert EscalationService(db).admin_mention(chat) == "@owner"


def test_quiet_hours_are_22_to_09_in_kazakhstan(db) -> None:
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    db.add(chat)
    db.flush()
    service = EscalationService(db)

    assert (
        service.suppression_reason(chat, datetime(2026, 7, 20, 18, 0, tzinfo=UTC)) == "quiet_hours"
    )
    assert service.suppression_reason(chat, datetime(2026, 7, 20, 5, 0, tzinfo=UTC)) is None


def test_phrase_search_archive_restore_and_revision(db, provider) -> None:
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    owner = Admin(telegram_id=1, username="owner", role=AdminRole.OWNER.value)
    db.add_all([chat, owner])
    db.flush()
    service = KnowledgeService(db, provider)
    item = service.create_item(chat.id, "Как оплатить?", "По ссылке", status="approved")
    phrase = service.add_phrase(item.id, "Где ссылка для платежа?", owner.id)

    result = SemanticSearchService(db, provider).find_best(chat.id, "где ссылка для платежа", 0.5)
    assert result is not None
    assert result.phrase.id == phrase.id

    service.archive_item(item.id, owner.id, "review")
    assert service.repo.list_revisions(item.id)
    assert SemanticSearchService(db, provider).find_best(chat.id, "как оплатить", 0.1) is None
    service.restore_item(item.id, owner.id)
    assert SemanticSearchService(db, provider).find_best(chat.id, "как оплатить", 0.1)


def test_candidate_approval_is_idempotent(db, provider) -> None:
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    admin = Admin(telegram_id=1, username="admin")
    user = User(telegram_id=2, username="user")
    db.add_all([chat, admin, user])
    db.flush()
    event = QuestionEvent(
        chat_id=chat.id,
        user_id=user.id,
        telegram_message_id=10,
        question_text="Когда запись?",
        normalized_question="когда запись",
        status="escalated",
    )
    db.add(event)
    db.flush()
    candidate = EscalationService(db).create_candidate(
        chat.id,
        admin.id,
        10,
        11,
        "Когда запись?",
        "Завтра",
        event.id,
    )
    service = KnowledgeService(db, provider)
    first = service.approve_candidate(candidate.id)
    item_id = first.knowledge_item_id
    second = service.approve_candidate(candidate.id)

    assert second.knowledge_item_id == item_id
    assert len(KnowledgeRepository(db).list(chat.id)) == 1
    with pytest.raises(ValueError, match="already processed"):
        service.reject_candidate(candidate.id)


def test_one_candidate_approval_supersedes_other_admin_replies(db, provider) -> None:
    chat = Chat(telegram_chat_id=-2, title="chat", bot_username="bot")
    admins = [
        Admin(telegram_id=101, username="first"),
        Admin(telegram_id=102, username="second"),
    ]
    user = User(telegram_id=103, username="user")
    db.add_all([chat, *admins, user])
    db.flush()
    event = QuestionEvent(
        chat_id=chat.id,
        user_id=user.id,
        telegram_message_id=20,
        question_text="Когда вебинар?",
        normalized_question="когда вебинар",
        status="escalated",
    )
    db.add(event)
    db.flush()
    escalation = EscalationService(db)
    first = escalation.create_candidate(
        chat.id, admins[0].id, 20, 21, "Когда вебинар?", "Завтра", event.id
    )
    second = escalation.create_candidate(
        chat.id, admins[1].id, 20, 22, "Когда вебинар?", "Послезавтра", event.id
    )

    KnowledgeService(db, provider).approve_candidate(first.id)
    db.flush()

    assert first.status == "approved"
    assert second.status == "rejected"
    assert event.resolved_at is not None
    assert len(KnowledgeRepository(db).list(chat.id)) == 1
    with pytest.raises(ValueError, match="already processed"):
        KnowledgeService(db, provider).approve_candidate(second.id)


def test_rejecting_candidate_keeps_question_unanswered(db, provider) -> None:
    chat = Chat(telegram_chat_id=-3, title="chat", bot_username="bot")
    admin = Admin(telegram_id=201, username="admin")
    user = User(telegram_id=202, username="user")
    db.add_all([chat, admin, user])
    db.flush()
    event = QuestionEvent(
        chat_id=chat.id,
        user_id=user.id,
        telegram_message_id=30,
        question_text="Когда вебинар?",
        normalized_question="когда вебинар",
        status="escalated",
    )
    db.add(event)
    db.flush()
    candidate = EscalationService(db).create_candidate(
        chat.id, admin.id, 30, 31, "Когда вебинар?", "Не знаю", event.id
    )

    KnowledgeService(db, provider).reject_candidate(candidate.id)
    db.flush()

    assert candidate.status == "rejected"
    assert event.resolved_at is None
    assert KnowledgeRepository(db).list_unresolved(chat.id) == [event]


def test_regenerate_embeddings_updates_every_search_phrase(db, provider) -> None:
    chat = Chat(telegram_chat_id=-4, title="chat", bot_username="bot")
    db.add(chat)
    db.flush()
    service = KnowledgeService(db, provider)
    item = service.create_item(
        chat.id, "Как оплатить курс?", "Через личный кабинет", status="approved"
    )
    service.add_phrase(item.id, "Где ссылка для оплаты?")
    phrases = KnowledgeRepository(db).list_phrases(item.id)
    for phrase in phrases:
        phrase.embedding = [0.0] * provider.dimensions
        phrase.embedding_model = "OldProvider"
    item.embedding = [0.0] * provider.dimensions

    service.regenerate_embeddings(item.id)
    db.flush()

    refreshed = KnowledgeRepository(db).list_phrases(item.id)
    assert all(any(value != 0 for value in phrase.embedding) for phrase in refreshed)
    assert all(phrase.embedding_model == "FakeEmbeddingProvider" for phrase in refreshed)
    primary = next(phrase for phrase in refreshed if phrase.is_primary)
    assert list(item.embedding) == list(primary.embedding)


def test_negative_feedback_creates_review_without_archiving(db, provider, monkeypatch) -> None:
    monkeypatch.setattr("app.services.feedback_service.settings.review_negative_threshold", 2)
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    db.add(chat)
    db.flush()
    item = KnowledgeService(db, provider).create_item(
        chat.id, "Где запись?", "В кабинете", status="approved"
    )
    users = [User(telegram_id=10 + index, username=f"u{index}") for index in range(2)]
    db.add_all(users)
    db.flush()
    events = [
        QuestionEvent(
            chat_id=chat.id,
            user_id=user.id,
            telegram_message_id=20 + index,
            question_text="Где запись?",
            normalized_question="где запись",
            matched_knowledge_item_id=item.id,
            status="answered",
        )
        for index, user in enumerate(users)
    ]
    db.add_all(events)
    db.flush()

    first = FeedbackService(db).record(events[0].id, users[0].telegram_id, False)
    second = FeedbackService(db).record(events[1].id, users[1].telegram_id, False)

    assert not first.review_created
    assert second.review_created
    assert item.review_status == "needs_review"
    assert item.status == "approved"
    assert len(KnowledgeRepository(db).list_open_reviews(chat.id)) == 1


def test_export_contains_separate_phrases(db, provider) -> None:
    chat = Chat(telegram_chat_id=-1, title="chat", bot_username="bot")
    db.add(chat)
    db.flush()
    service = KnowledgeService(db, provider)
    item = service.create_item(chat.id, "Главный вопрос", "Ответ", status="approved")
    service.add_phrase(item.id, "Другой вариант")

    exported = ExportService(db).json_bytes(chat.id).decode("utf-8")
    assert "Главный вопрос" in exported
    assert "Другой вариант" in exported
