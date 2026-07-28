from aiogram import F, Router
from aiogram.types import Message

from app.bot.keyboards.admin_reply import candidate_keyboard
from app.core.database import SessionLocal
from app.repositories.admins import AdminRepository
from app.repositories.chats import ChatRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.escalation_service import EscalationService
from app.services.text import normalize_question

router = Router()


@router.message(F.text, F.reply_to_message)
async def handle_admin_reply(message: Message) -> None:
    if (
        not message.from_user
        or not message.reply_to_message
        or not message.reply_to_message.from_user
    ):
        return
    if message.reply_to_message.from_user.is_bot:
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        if (
            not chat
            or not admin
            or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id)
        ):
            return
        event = KnowledgeRepository(db).get_event_by_message(
            chat.id, message.reply_to_message.message_id
        )
        if event is None or event.status != "escalated" or event.resolved_at is not None:
            return
        candidate = EscalationService(db).create_candidate(
            chat_id=chat.id,
            admin_id=admin.id,
            original_message_id=message.reply_to_message.message_id,
            reply_message_id=message.message_id,
            question=normalize_question(message.reply_to_message.text or "", chat.bot_username),
            answer=message.text or "",
            question_event_id=event.id,
        )
        db.commit()
    await message.reply(
        "Сохранить этот ответ в базу знаний?", reply_markup=candidate_keyboard(candidate.id)
    )
