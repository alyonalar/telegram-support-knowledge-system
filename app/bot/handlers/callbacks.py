from datetime import UTC, datetime

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.bot.states import CandidateEdit, KnowledgeEdit
from app.core.database import SessionLocal
from app.integrations.embeddings import get_embedding_provider
from app.models.entities import AdminRole
from app.models.knowledge import AdminReplyCandidateStatus
from app.repositories.admins import AdminRepository
from app.repositories.chats import ChatRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.escalation_service import EscalationService
from app.services.feedback_service import FeedbackService
from app.services.knowledge_service import KnowledgeService

router = Router()


@router.callback_query(lambda query: query.data and query.data.startswith("feedback:"))
async def feedback_callback(query: CallbackQuery) -> None:
    if not query.data or not query.from_user:
        return
    try:
        _, raw_value, raw_id = query.data.split(":", 2)
        event_id = int(raw_id)
        if raw_value not in {"yes", "no"}:
            raise ValueError
    except (TypeError, ValueError):
        await query.answer("Некорректная кнопка.", show_alert=True)
        return
    with SessionLocal() as db:
        try:
            result = FeedbackService(db).record(event_id, query.from_user.id, raw_value == "yes")
        except (PermissionError, ValueError) as exc:
            await query.answer(str(exc), show_alert=True)
            return
        review_mention = ""
        if result.review_created:
            event = KnowledgeRepository(db).get_event(event_id)
            chat = ChatRepository(db).get(event.chat_id) if event else None
            if chat and EscalationService(db).suppression_reason(chat) is None:
                review_mention = " " + EscalationService(db).admin_mention(chat)
        db.commit()
    await query.answer("Спасибо, оценка сохранена.")
    if result.review_created and query.message:
        await query.message.answer(
            "Ответ получил несколько отрицательных оценок и передан администраторам на проверку."
            + review_mention
        )


@router.callback_query(lambda query: query.data and query.data.startswith("review:"))
async def review_callback(query: CallbackQuery, state: FSMContext) -> None:
    if not query.data or not query.from_user:
        return
    try:
        _, action, raw_id = query.data.split(":", 2)
        flag_id = int(raw_id)
        if action not in {"keep", "edit", "archive"}:
            raise ValueError
    except (TypeError, ValueError):
        await query.answer("Некорректная кнопка.", show_alert=True)
        return
    with SessionLocal() as db:
        admin = AdminRepository(db).get_by_telegram_id(query.from_user.id)
        flag = KnowledgeRepository(db).get_review(flag_id)
        if not admin or admin.role != AdminRole.OWNER.value or not admin.is_active:
            await query.answer("Решение может принять только owner.", show_alert=True)
            return
        if flag is None or flag.status != "open":
            await query.answer("Проверка уже закрыта.", show_alert=True)
            return
        item = KnowledgeRepository(db).get(flag.knowledge_item_id)
        if item is None:
            await query.answer("Ответ не найден.", show_alert=True)
            return
        if action == "edit":
            await state.set_state(KnowledgeEdit.waiting_for_answer)
            await state.set_data({"item_id": item.id, "flag_id": flag.id, "admin_id": admin.id})
            await query.answer()
            if query.message:
                await query.message.answer(
                    "Пришлите исправленный ответ одним сообщением или используйте /cancel.\n\n"
                    f"Текущий ответ:\n{item.answer}"
                )
            return
        if action == "archive":
            KnowledgeService(db, get_embedding_provider()).archive_item(
                item.id, admin.id, "negative feedback review"
            )
            flag.resolution = "archived"
            text = "Ответ архивирован и больше не участвует в поиске."
        else:
            item.review_status = "ok"
            flag.resolution = "kept"
            text = "Ответ оставлен без изменений."
        flag.status = "resolved"
        flag.resolved_by_admin_id = admin.id
        flag.resolved_at = datetime.now(UTC)
        db.commit()
    if query.message:
        await query.message.edit_text(text)
    await query.answer()


@router.callback_query(lambda query: query.data and query.data.startswith("candidate:"))
async def candidate_callback(query: CallbackQuery, state: FSMContext) -> None:
    if not query.data or not query.from_user:
        return
    try:
        _, action, raw_id = query.data.split(":", 2)
        candidate_id = int(raw_id)
    except (TypeError, ValueError):
        await query.answer("Некорректная кнопка.", show_alert=True)
        return
    with SessionLocal() as db:
        candidate = KnowledgeRepository(db).get_candidate(candidate_id)
        admin = AdminRepository(db).get_by_telegram_id(query.from_user.id)
        if candidate is None or admin is None or not admin.is_active:
            await query.answer("Ответ не найден или у вас нет доступа.", show_alert=True)
            return
        if not AdminRepository(db).is_chat_admin(candidate.chat_id, query.from_user.id):
            await query.answer("Вы не администратор этого чата.", show_alert=True)
            return
        if admin.role != AdminRole.OWNER.value and candidate.admin_id != admin.id:
            await query.answer(
                "Редактировать этот ответ может его автор или owner.", show_alert=True
            )
            return
        if candidate.status != AdminReplyCandidateStatus.PENDING.value:
            await query.answer("Этот ответ уже обработан.", show_alert=True)
            return
        if action == "edit":
            await state.set_state(CandidateEdit.waiting_for_answer)
            await state.set_data(
                {
                    "candidate_id": candidate.id,
                    "chat_id": candidate.chat_id,
                    "admin_id": admin.id,
                }
            )
            await query.answer()
            if query.message:
                await query.message.answer(
                    "Пришлите исправленный ответ одним сообщением. "
                    "Для отмены используйте /cancel.\n\n"
                    f"Текущий ответ:\n{candidate.extracted_answer}"
                )
            return
        if action not in {"approve", "reject"}:
            await query.answer("Неизвестное действие.", show_alert=True)
            return
        service = KnowledgeService(db, get_embedding_provider())
        try:
            if action == "approve":
                service.approve_candidate(candidate_id)
                text = "Ответ сохранён в базу знаний."
            else:
                service.reject_candidate(candidate_id)
                text = "Ответ не сохранён. Вопрос остаётся в /unanswered."
        except ValueError as exc:
            await query.answer(str(exc), show_alert=True)
            return
        db.commit()
    if query.message:
        await query.message.edit_text(text)
    await query.answer()
