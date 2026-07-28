import asyncio

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import Message

from app.bot.keyboards.feedback import feedback_keyboard
from app.core.database import SessionLocal
from app.integrations.embeddings import get_embedding_provider
from app.repositories.chats import ChatRepository
from app.repositories.users import UserRepository
from app.services.escalation_service import EscalationService
from app.services.question_service import QuestionService
from app.services.text import normalize_question

router = Router()


def _message_author(message: Message) -> tuple[int, str | None, str | None] | None:
    if message.from_user:
        return message.from_user.id, message.from_user.username, message.from_user.full_name
    sender_chat = message.sender_chat or message.chat
    if sender_chat:
        return sender_chat.id, sender_chat.username, sender_chat.title
    return None


async def _safe_reply(message: Message, text: str, reply_markup=None) -> None:  # type: ignore[no-untyped-def]
    try:
        await message.reply(text, reply_markup=reply_markup)
    except TelegramBadRequest:
        await message.answer(text, reply_markup=reply_markup)


async def _handle_question(message: Message) -> None:
    author = _message_author(message)
    if author is None:
        return
    telegram_id, username, full_name = author
    text = message.text or ""
    replied_to_bot = bool(
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.is_bot
    )

    def process() -> tuple[str, int | None]:
        provider = get_embedding_provider()
        with SessionLocal() as db:
            chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
            if not chat or not chat.is_active:
                return "", None
            if f"@{chat.bot_username.lower()}" not in text.lower() and not replied_to_bot:
                return "", None
            clean_text = normalize_question(text, chat.bot_username)
            if not clean_text:
                return "", None
            user = UserRepository(db).get_or_create(telegram_id, username, full_name)
            question_service = QuestionService(db, provider)
            event, result = question_service.handle_question(
                chat=chat,
                user=user,
                telegram_message_id=message.message_id,
                text=clean_text,
            )
            if result:
                answer = result.item.answer
                feedback_event_id = event.id
            else:
                escalation = EscalationService(db)
                reason = escalation.suppression_reason(chat)
                if reason is None:
                    similar = question_service.search.find_similar_unresolved_event(
                        chat.id,
                        list(event.query_embedding or []),
                        chat.duplicate_question_threshold,
                        chat.escalation_cooldown_seconds,
                        event.id,
                    )
                    if similar is not None:
                        reason = "cooldown"
                event.notification_suppressed_reason = reason
                if reason:
                    answer = (
                        "Пока не нашла точный ответ. Вопрос сохранён, "
                        "администраторы увидят его в /unanswered."
                    )
                else:
                    mention = escalation.admin_mention(chat)
                    event.admin_notified = True
                    answer = f"Пока не нашла точный ответ, позову администратора. {mention}"
                feedback_event_id = None
            db.commit()
            return answer, feedback_event_id

    answer, feedback_event_id = await asyncio.to_thread(process)
    if not answer:
        return
    markup = feedback_keyboard(feedback_event_id) if feedback_event_id else None
    await _safe_reply(message, answer, reply_markup=markup)


@router.message(F.text.contains("@"))
@router.message(F.text, F.reply_to_message.from_user.is_bot)
async def handle_user_question(message: Message) -> None:
    await _handle_question(message)


@router.channel_post(F.text.contains("@"))
async def handle_channel_question(message: Message) -> None:
    await _handle_question(message)
