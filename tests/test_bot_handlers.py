from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot.handlers import callbacks, editing
from app.bot.states import CandidateEdit
from app.models.entities import Admin, Chat, ChatAdmin, User
from app.models.knowledge import (
    AdminReplyCandidate,
    AdminReplyCandidateStatus,
    AnswerFeedback,
    QuestionEvent,
)
from app.services.knowledge_service import KnowledgeService


def _session_factory(db):
    return lambda: nullcontext(db)


def _query(data: str, telegram_id: int):
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=telegram_id),
        message=SimpleNamespace(answer=AsyncMock(), edit_text=AsyncMock()),
        answer=AsyncMock(),
    )


def _candidate(db):
    chat = Chat(telegram_chat_id=-1001, title="Students", bot_username="support_bot")
    admin = Admin(telegram_id=101, username="admin")
    db.add_all([chat, admin])
    db.flush()
    db.add(ChatAdmin(chat_id=chat.id, admin_id=admin.id))
    candidate = AdminReplyCandidate(
        chat_id=chat.id,
        admin_id=admin.id,
        original_message_id=10,
        reply_message_id=11,
        extracted_question="When is the webinar?",
        extracted_answer="Tomorrow at 18:00.",
    )
    db.add(candidate)
    db.flush()
    return chat, admin, candidate


@pytest.mark.asyncio
async def test_candidate_edit_callback_starts_fsm_for_candidate_author(db, monkeypatch) -> None:
    _, admin, candidate = _candidate(db)
    monkeypatch.setattr(callbacks, "SessionLocal", _session_factory(db))
    query = _query(f"candidate:edit:{candidate.id}", admin.telegram_id)
    state = SimpleNamespace(set_state=AsyncMock(), set_data=AsyncMock())

    await callbacks.candidate_callback(query, state)

    state.set_state.assert_awaited_once_with(CandidateEdit.waiting_for_answer)
    state.set_data.assert_awaited_once_with(
        {"candidate_id": candidate.id, "chat_id": candidate.chat_id, "admin_id": admin.id}
    )
    query.message.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_candidate_callback_rejects_another_regular_admin(db, monkeypatch) -> None:
    chat, _, candidate = _candidate(db)
    other = Admin(telegram_id=202, username="other")
    db.add(other)
    db.flush()
    db.add(ChatAdmin(chat_id=chat.id, admin_id=other.id))
    db.flush()
    monkeypatch.setattr(callbacks, "SessionLocal", _session_factory(db))
    query = _query(f"candidate:approve:{candidate.id}", other.telegram_id)

    await callbacks.candidate_callback(query, SimpleNamespace())

    db.refresh(candidate)
    assert candidate.status == AdminReplyCandidateStatus.PENDING.value
    query.answer.assert_awaited_once()
    assert query.answer.await_args.kwargs["show_alert"] is True


@pytest.mark.asyncio
async def test_candidate_fsm_updates_candidate_and_shows_confirmation(db, monkeypatch) -> None:
    _, admin, candidate = _candidate(db)
    monkeypatch.setattr(editing, "SessionLocal", _session_factory(db))
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=admin.telegram_id),
        text="The webinar starts tomorrow at 19:00.",
        answer=AsyncMock(),
    )
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"candidate_id": candidate.id, "admin_id": admin.id}),
        clear=AsyncMock(),
    )

    await editing.receive_candidate_answer(message, state)

    db.refresh(candidate)
    assert candidate.extracted_answer == "The webinar starts tomorrow at 19:00."
    state.clear.assert_awaited_once()
    markup = message.answer.await_args.kwargs["reply_markup"]
    callback_data = [button.callback_data for row in markup.inline_keyboard for button in row]
    assert callback_data == [
        f"candidate:approve:{candidate.id}",
        f"candidate:edit:{candidate.id}",
        f"candidate:reject:{candidate.id}",
    ]


@pytest.mark.asyncio
async def test_feedback_callback_accepts_only_the_original_question_author(
    db, provider, monkeypatch
) -> None:
    chat = Chat(telegram_chat_id=-1002, title="Students", bot_username="support_bot")
    author = User(telegram_id=301, username="student")
    db.add_all([chat, author])
    db.flush()
    item = KnowledgeService(db, provider).create_item(
        chat.id, "Where is the recording?", "It is in your account.", status="approved"
    )
    event = QuestionEvent(
        chat_id=chat.id,
        user_id=author.id,
        telegram_message_id=20,
        question_text="Where is the recording?",
        normalized_question="where is the recording",
        matched_knowledge_item_id=item.id,
        status="answered",
    )
    db.add(event)
    db.flush()
    monkeypatch.setattr(callbacks, "SessionLocal", _session_factory(db))

    stranger_query = _query(f"feedback:no:{event.id}", 999)
    await callbacks.feedback_callback(stranger_query)
    assert db.query(AnswerFeedback).count() == 0
    assert stranger_query.answer.await_args.kwargs["show_alert"] is True

    author_query = _query(f"feedback:no:{event.id}", author.telegram_id)
    await callbacks.feedback_callback(author_query)
    feedback = db.query(AnswerFeedback).one()
    assert feedback.question_event_id == event.id
    assert feedback.is_helpful is False
    author_query.answer.assert_awaited_once()
