import random
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal, engine
from app.integrations.embeddings import get_embedding_provider
from app.models.entities import Admin, Chat, User
from app.models.knowledge import AdminReplyCandidate, KnowledgeItem, QuestionEvent
from app.services.knowledge_service import KnowledgeService
from app.services.semantic_search_service import SemanticSearchService


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="requires PostgreSQL")
def test_pgvector_search_and_operational_schema() -> None:
    with SessionLocal() as db:
        chat = Chat(
            telegram_chat_id=-random.randint(10_000_000, 99_999_999),
            title="pgvector integration",
            bot_username="support_bot",
        )
        db.add(chat)
        db.flush()
        provider = get_embedding_provider()
        item = KnowledgeService(db, provider).create_item(
            chat.id,
            "Как получить запись вебинара?",
            "Запись появится в личном кабинете.",
            status="approved",
        )
        result = SemanticSearchService(db, provider).find_best(
            chat.id,
            "где получить запись вебинара",
            0.2,
        )

        assert result is not None
        assert result.item.id == item.id
        user = User(telegram_id=random.randint(100_000_000, 999_999_999), username="student")
        db.add(user)
        db.flush()
        event = QuestionEvent(
            chat_id=chat.id,
            user_id=user.id,
            telegram_message_id=random.randint(100_000, 999_999),
            question_text="Когда будет запись трансляции?",
            normalized_question="когда будет запись трансляции",
            status="escalated",
            query_embedding=provider.embed("когда будет запись трансляции"),
            admin_notified=True,
        )
        db.add(event)
        db.flush()
        similar = SemanticSearchService(db, provider).find_similar_unresolved_event(
            chat.id,
            provider.embed("когда появится запись трансляции"),
            threshold=0.2,
            cooldown_seconds=600,
            exclude_event_id=0,
        )
        assert similar is not None
        assert similar.id == event.id
        tables = set(inspect(db.get_bind()).get_table_names())
        assert {
            "knowledge_phrases",
            "knowledge_item_revisions",
            "answer_feedback",
            "knowledge_review_flags",
            "backup_runs",
        } <= tables
        db.rollback()


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="requires PostgreSQL")
def test_database_rejects_two_approved_candidates_for_one_event() -> None:
    with SessionLocal() as db:
        chat = Chat(
            telegram_chat_id=-random.randint(100_000_000, 999_999_999),
            title="candidate guard",
            bot_username="support_bot",
        )
        admins = [
            Admin(telegram_id=random.randint(1_000_000_000, 1_999_999_999), username="first"),
            Admin(telegram_id=random.randint(2_000_000_000, 2_999_999_999), username="second"),
        ]
        user = User(telegram_id=random.randint(3_000_000_000, 3_999_999_999), username="student")
        db.add_all([chat, *admins, user])
        db.flush()
        event = QuestionEvent(
            chat_id=chat.id,
            user_id=user.id,
            telegram_message_id=random.randint(1_000_000, 9_999_999),
            question_text="Когда вебинар?",
            normalized_question="когда вебинар",
            status="escalated",
        )
        db.add(event)
        db.flush()
        db.add_all(
            [
                AdminReplyCandidate(
                    chat_id=chat.id,
                    question_event_id=event.id,
                    admin_id=admin.id,
                    original_message_id=event.telegram_message_id,
                    reply_message_id=event.telegram_message_id + index + 1,
                    extracted_question=event.question_text,
                    extracted_answer=f"Ответ {index}",
                    status="approved",
                )
                for index, admin in enumerate(admins)
            ]
        )

        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="requires PostgreSQL")
def test_concurrent_admin_approvals_create_one_knowledge_item() -> None:
    with SessionLocal() as db:
        chat = Chat(
            telegram_chat_id=-random.randint(1_000_000_000, 1_999_999_999),
            title="concurrent candidate guard",
            bot_username="support_bot",
        )
        admins = [
            Admin(telegram_id=random.randint(4_000_000_000, 4_999_999_999), username="first"),
            Admin(telegram_id=random.randint(5_000_000_000, 5_999_999_999), username="second"),
        ]
        user = User(telegram_id=random.randint(6_000_000_000, 6_999_999_999), username="student")
        db.add_all([chat, *admins, user])
        db.flush()
        event = QuestionEvent(
            chat_id=chat.id,
            user_id=user.id,
            telegram_message_id=random.randint(10_000_000, 99_999_999),
            question_text="Когда вебинар?",
            normalized_question="когда вебинар",
            status="escalated",
        )
        db.add(event)
        db.flush()
        candidates = [
            AdminReplyCandidate(
                chat_id=chat.id,
                question_event_id=event.id,
                admin_id=admin.id,
                original_message_id=event.telegram_message_id,
                reply_message_id=event.telegram_message_id + index + 1,
                extracted_question=event.question_text,
                extracted_answer=f"Ответ {index}",
                status="pending",
            )
            for index, admin in enumerate(admins)
        ]
        db.add_all(candidates)
        db.commit()
        chat_id = chat.id
        event_id = event.id
        candidate_ids = [candidate.id for candidate in candidates]

    barrier = Barrier(2)

    def approve(candidate_id: int) -> str:
        with SessionLocal() as db:
            barrier.wait()
            try:
                KnowledgeService(db, get_embedding_provider()).approve_candidate(candidate_id)
                db.commit()
                return "approved"
            except ValueError as exc:
                db.rollback()
                return str(exc)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(approve, candidate_ids))

    assert results.count("approved") == 1
    assert results.count("candidate already processed") == 1
    with SessionLocal() as db:
        event = db.get(QuestionEvent, event_id)
        statuses = {
            db.get(AdminReplyCandidate, candidate_id).status for candidate_id in candidate_ids
        }
        assert event is not None
        assert event.resolved_at is not None
        assert statuses == {"approved", "rejected"}
        assert db.query(KnowledgeItem).filter(KnowledgeItem.chat_id == chat_id).count() == 1
