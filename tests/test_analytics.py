from app.models.entities import Chat, User
from app.models.knowledge import QuestionEvent, QuestionEventStatus
from app.services.analytics_service import AnalyticsService


def test_analytics_summary(db) -> None:
    chat = Chat(telegram_chat_id=1, title="chat", bot_username="support_bot")
    user = User(telegram_id=2, username="u", full_name="User")
    db.add_all([chat, user])
    db.flush()
    db.add_all(
        [
            QuestionEvent(
                chat_id=chat.id,
                user_id=user.id,
                telegram_message_id=1,
                question_text="q1",
                normalized_question="q1",
                status=QuestionEventStatus.ANSWERED.value,
            ),
            QuestionEvent(
                chat_id=chat.id,
                user_id=user.id,
                telegram_message_id=2,
                question_text="q2",
                normalized_question="q2",
                status=QuestionEventStatus.ESCALATED.value,
            ),
        ]
    )
    db.flush()
    summary = AnalyticsService(db).summary()
    assert summary["total_questions"] == 2
    assert summary["answered_by_bot"] == 1
    assert summary["automation_rate"] == 50.0
