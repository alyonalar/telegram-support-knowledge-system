from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.keyboards.admin_reply import candidate_keyboard
from app.bot.states import CandidateEdit, KnowledgeEdit
from app.core.database import SessionLocal
from app.integrations.embeddings import get_embedding_provider
from app.models.knowledge import AdminReplyCandidateStatus
from app.repositories.admins import AdminRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.audit_log_service import AuditLogService
from app.services.knowledge_service import KnowledgeService

router = Router()


@router.message(Command("cancel"))
async def cancel_edit(message: Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        return
    await state.clear()
    await message.answer("Редактирование отменено.")


@router.message(CandidateEdit.waiting_for_answer, F.text)
async def receive_candidate_answer(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    answer = (message.text or "").strip()
    if not answer:
        await message.answer("Ответ не может быть пустым.")
        return
    data = await state.get_data()
    candidate_id = int(data.get("candidate_id", 0))
    with SessionLocal() as db:
        candidate = KnowledgeRepository(db).get_candidate(candidate_id)
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        if (
            candidate is None
            or admin is None
            or candidate.status != AdminReplyCandidateStatus.PENDING.value
            or not AdminRepository(db).is_chat_admin(candidate.chat_id, message.from_user.id)
        ):
            await state.clear()
            await message.answer("Редактирование больше недоступно.")
            return
        if admin.id != int(data.get("admin_id", 0)):
            await message.answer("Это редактирование начато другим администратором.")
            return
        candidate.extracted_answer = answer
        AuditLogService(db).log(
            "admin",
            "admin_reply_candidate.edited",
            str(admin.id),
            candidate_id=candidate.id,
        )
        db.commit()
        question = candidate.extracted_question
    await state.clear()
    await message.answer(
        f"Проверьте результат.\n\nВопрос:\n{question}\n\nОтвет:\n{answer}",
        reply_markup=candidate_keyboard(candidate_id),
    )


@router.message(KnowledgeEdit.waiting_for_answer, F.text)
async def receive_knowledge_answer(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    answer = (message.text or "").strip()
    if not answer:
        await message.answer("Ответ не может быть пустым.")
        return
    data = await state.get_data()
    with SessionLocal() as db:
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        flag = KnowledgeRepository(db).get_review(int(data.get("flag_id", 0)))
        if (
            admin is None
            or admin.id != int(data.get("admin_id", 0))
            or flag is None
            or flag.status != "open"
        ):
            await state.clear()
            await message.answer("Редактирование больше недоступно.")
            return
        item = KnowledgeService(db, get_embedding_provider()).update_item(
            int(data.get("item_id", 0)),
            changed_by_admin_id=admin.id,
            answer=answer,
        )
        item.review_status = "ok"
        flag.status = "resolved"
        flag.resolution = "edited"
        flag.resolved_by_admin_id = admin.id
        flag.resolved_at = datetime.now(UTC)
        db.commit()
    await state.clear()
    await message.answer("Ответ исправлен. Предыдущая версия сохранена в истории.")
