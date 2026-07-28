import re
from datetime import UTC, datetime, time, timedelta

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from app.bot.keyboards.review import review_keyboard
from app.core.config import settings
from app.core.database import SessionLocal
from app.integrations.embeddings import get_embedding_provider
from app.models.entities import AdminRole
from app.models.knowledge import BackupRun, KnowledgeStatus
from app.repositories.admins import AdminRepository
from app.repositories.chats import ChatRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.admin_service import AdminService
from app.services.analytics_service import AnalyticsService
from app.services.export_service import ExportService
from app.services.knowledge_service import KnowledgeService
from app.workers.tasks import create_database_backup

router = Router()


@router.message(Command("start"))
async def start(message: Message) -> None:
    if message.from_user and settings.owner_telegram_id == message.from_user.id:
        with SessionLocal() as db:
            AdminService(db).create_admin(
                message.from_user.id,
                message.from_user.username,
                message.from_user.full_name,
                role=AdminRole.OWNER.value,
            )
            db.commit()
    await message.answer(
        "Я помогаю администраторам отвечать на повторяющиеся вопросы в группах и каналах."
    )


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Тегните меня в вопросе, и я найду ответ в базе знаний или позову администратора."
    )


@router.message(Command("admin_help"))
async def admin_help(message: Message) -> None:
    await message.answer(
        "Ответьте reply на вопрос пользователя. Я предложу сохранить пару вопрос-ответ в базу."
    )


@router.message(Command("stats"))
async def stats(message: Message) -> None:
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat:
            await message.answer("Чат еще не настроен в системе.")
            return
        summary = AnalyticsService(db).summary(chat_id=chat.id)
    await message.answer(
        "Статистика:\n"
        f"Всего вопросов: {summary['total_questions']}\n"
        f"Закрыто ботом: {summary['answered_by_bot']}\n"
        f"Передано админу: {summary['escalated_to_admin']}\n"
        f"Автоматизация: {summary['automation_rate']}%"
    )


@router.message(Command("faq"))
async def faq(message: Message) -> None:
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat:
            await message.answer("Чат еще не настроен в системе.")
            return
        items = [
            item
            for item in KnowledgeRepository(db).list(chat_id=chat.id)
            if item.status == KnowledgeStatus.APPROVED.value
        ][:10]
    if not items:
        await message.answer("В FAQ пока нет тем.")
        return
    await message.answer("Доступные темы:\n" + "\n".join(f"- {item.question}" for item in items))


@router.message(Command("add_admin"))
async def add_admin(message: Message) -> None:
    if (
        not message.from_user
        or not message.reply_to_message
        or not message.reply_to_message.from_user
    ):
        await message.answer("Ответьте командой /add_admin на сообщение будущего администратора.")
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat:
            await message.answer("Чат еще не настроен в системе.")
            return
        if not AdminService(db).is_owner(message.from_user.id):
            await message.answer("Добавлять администраторов может только owner.")
            return
        user = message.reply_to_message.from_user
        admin = AdminService(db).create_admin(user.id, user.username, user.full_name)
        AdminService(db).add_admin_to_chat(chat.id, admin.id)
        db.commit()
    await message.answer(f"Администратор чата добавлен: {admin.full_name or admin.telegram_id}")


@router.message(Command("unanswered"))
async def unanswered(message: Message) -> None:
    if not message.from_user:
        return
    with SessionLocal() as db:
        parts = (message.text or "").split()
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        if len(parts) > 1 and parts[1].lower() == "all":
            if not admin or admin.role != AdminRole.OWNER.value or not admin.is_active:
                await message.answer("Просматривать все чаты может только owner.")
                return
            events = KnowledgeRepository(db).list_unresolved(None, 30)
            all_chats = True
        else:
            all_chats = False
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not all_chats and (
            not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id)
        ):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        if not all_chats:
            limit = 10
            if len(parts) > 1 and parts[1].isdigit():
                limit = min(max(int(parts[1]), 1), 30)
            events = KnowledgeRepository(db).list_unresolved(chat.id, limit)
    if not events:
        await message.answer("Неотвеченных вопросов нет.")
        return
    lines = ["Последние неотвеченные вопросы:"]
    for event in events:
        reason = (
            f" · уведомление: {event.notification_suppressed_reason}"
            if event.notification_suppressed_reason
            else ""
        )
        chat_label = f" chat={event.chat_id}" if all_chats else ""
        lines.append(f"\n#{event.id}{chat_label} {event.question_text[:300]}{reason}")
    await message.answer("".join(lines)[:4000])


def _parse_duration(value: str) -> timedelta | None:
    match = re.fullmatch(r"(\d+)(m|h|d)", value.lower())
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    return {
        "m": timedelta(minutes=amount),
        "h": timedelta(hours=amount),
        "d": timedelta(days=amount),
    }[unit]


@router.message(Command("mute"))
async def mute(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    duration = _parse_duration(parts[1]) if len(parts) > 1 else None
    if duration is None or duration > timedelta(days=7):
        await message.answer("Формат: /mute 30m, /mute 2h или /mute 1d (не больше 7 дней).")
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        chat.escalation_muted_until = datetime.now(UTC) + duration
        db.commit()
        until = chat.escalation_muted_until
    await message.answer(f"Упоминания администраторов отключены до {until:%Y-%m-%d %H:%M} UTC.")


@router.message(Command("unmute"))
async def unmute(message: Message) -> None:
    if not message.from_user:
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        chat.escalation_muted_until = None
        db.commit()
    await message.answer(
        "Временный mute отключён. Ночной режим 22:00–09:00 продолжает действовать."
    )


@router.message(Command("hours"))
async def hours(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminService(db).is_owner(message.from_user.id):
            await message.answer("Менять ночные часы может только owner.")
            return
        if len(parts) == 1:
            await message.answer(
                f"Ночной режим: {chat.quiet_hours_start:%H:%M}–"
                f"{chat.quiet_hours_end:%H:%M}, {chat.timezone}."
            )
            return
        if len(parts) != 3:
            await message.answer("Формат: /hours 22:00 09:00")
            return
        try:
            start = time.fromisoformat(parts[1])
            end = time.fromisoformat(parts[2])
        except ValueError:
            await message.answer("Время должно быть в формате HH:MM.")
            return
        chat.quiet_hours_start = start
        chat.quiet_hours_end = end
        db.commit()
    await message.answer(f"Ночной режим установлен: {start:%H:%M}–{end:%H:%M} ({chat.timezone}).")


@router.message(Command("threshold"))
async def threshold(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        if len(parts) == 1:
            await message.answer(f"Текущий threshold: {chat.confidence_threshold:.2f}")
            return
        if not AdminService(db).is_owner(message.from_user.id):
            await message.answer("Менять threshold может только owner.")
            return
        try:
            value = float(parts[1])
        except ValueError:
            value = -1
        if not 0 <= value <= 1:
            await message.answer("Threshold должен быть числом от 0 до 1.")
            return
        chat.confidence_threshold = value
        db.commit()
    await message.answer(f"Threshold установлен: {value:.2f}")


@router.message(Command("review"))
async def review(message: Message) -> None:
    if not message.from_user:
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        flags = KnowledgeRepository(db).list_open_reviews(chat.id)
        items = [(flag, KnowledgeRepository(db).get(flag.knowledge_item_id)) for flag in flags[:10]]
    if not items:
        await message.answer("Ответов, требующих проверки, нет.")
        return
    await message.answer(f"Ответов на проверку: {len(items)}")
    for flag, item in items:
        if item is not None:
            await message.answer(
                f"Knowledge item #{item.id}\nВопрос: {item.question[:500]}\n"
                f"Ответ: {item.answer[:1500]}\nНегативных оценок: {flag.negative_count}",
                reply_markup=review_keyboard(flag.id),
            )


@router.message(Command("export"))
async def export_knowledge(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    export_format = parts[1].lower() if len(parts) > 1 else "json"
    if export_format not in {"json", "csv"}:
        await message.answer("Формат: /export json или /export csv")
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        service = ExportService(db)
        content = (
            service.json_bytes(chat.id) if export_format == "json" else service.csv_bytes(chat.id)
        )
        filename = f"knowledge-chat-{chat.id}.{export_format}"
    try:
        await message.bot.send_document(
            message.from_user.id,
            BufferedInputFile(content, filename=filename),
            caption=f"Экспорт базы знаний: {chat.title or chat.telegram_chat_id}",
        )
        await message.answer("Экспорт отправлен вам в личные сообщения.")
    except Exception:
        await message.answer(
            "Не удалось отправить файл. Сначала откройте личный чат с ботом и нажмите /start."
        )


@router.message(Command("backup"))
async def backup(message: Message) -> None:
    if not message.from_user:
        return
    with SessionLocal() as db:
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        if not admin or admin.role != AdminRole.OWNER.value or not admin.is_active:
            await message.answer("Backup может запускать только owner.")
            return
        admin_id = admin.id
    task = create_database_backup.delay("manual", admin_id)
    await message.answer(f"Backup поставлен в очередь. Task ID: {task.id}")


@router.message(Command("backups"))
async def backups(message: Message) -> None:
    if not message.from_user:
        return
    with SessionLocal() as db:
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        if not admin or admin.role != AdminRole.OWNER.value or not admin.is_active:
            await message.answer("Список backup доступен только owner.")
            return
        runs = db.query(BackupRun).order_by(BackupRun.id.desc()).limit(10).all()
    if not runs:
        await message.answer("Backup ещё не создавались.")
        return
    await message.answer(
        "Последние backup:\n"
        + "\n".join(
            f"#{run.id} {run.backup_type}: {run.status}"
            + (f", {run.filename}, {run.size} байт" if run.filename else "")
            + (f", off-site: {run.offsite_status}" if run.offsite_status != "disabled" else "")
            for run in runs
        )
    )


@router.message(Command("notifications"))
async def notifications(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or parts[1].lower() not in {"on", "off"}:
        await message.answer("Формат: /notifications on или /notifications off")
        return
    enabled = parts[1].lower() == "on"
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        if (
            not chat
            or not admin
            or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id)
        ):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        AdminService(db).add_admin_to_chat(chat.id, admin.id, receive_escalations=enabled)
        db.commit()
    await message.answer("Уведомления включены." if enabled else "Уведомления отключены.")


@router.message(Command("add_phrase"))
async def add_phrase(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or not parts[1].isdigit():
        await message.answer("Формат: /add_phrase <knowledge_item_id> <формулировка>")
        return
    item_id = int(parts[1])
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        item = KnowledgeRepository(db).get(item_id)
        if (
            not chat
            or not admin
            or not item
            or item.chat_id != chat.id
            or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id)
        ):
            await message.answer("Knowledge item не найден или у вас нет доступа.")
            return
        try:
            phrase = KnowledgeService(db, get_embedding_provider()).add_phrase(
                item.id, parts[2], admin.id
            )
        except ValueError as exc:
            await message.answer(str(exc))
            return
        db.commit()
    await message.answer(f"Формулировка #{phrase.id} добавлена.")


@router.message(Command("archive"))
async def archive(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Формат: /archive <knowledge_item_id> [причина]")
        return
    with SessionLocal() as db:
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        item = KnowledgeRepository(db).get(int(parts[1]))
        if (
            not admin
            or admin.role != AdminRole.OWNER.value
            or not chat
            or not item
            or item.chat_id != chat.id
        ):
            await message.answer("Архивировать может только owner текущего чата.")
            return
        reason = parts[2] if len(parts) > 2 else "archived by owner"
        KnowledgeService(db, get_embedding_provider()).archive_item(item.id, admin.id, reason)
        db.commit()
    await message.answer("Ответ архивирован. Его можно восстановить командой /restore.")


@router.message(Command("restore"))
async def restore(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Формат: /restore <knowledge_item_id>")
        return
    with SessionLocal() as db:
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        item = KnowledgeRepository(db).get(int(parts[1]))
        if (
            not admin
            or admin.role != AdminRole.OWNER.value
            or not chat
            or not item
            or item.chat_id != chat.id
        ):
            await message.answer("Восстановить ответ может только owner текущего чата.")
            return
        KnowledgeService(db, get_embedding_provider()).restore_item(item.id, admin.id)
        db.commit()
    await message.answer("Ответ восстановлен и снова участвует в поиске.")


@router.message(Command("false_matches"))
async def false_matches(message: Message) -> None:
    if not message.from_user:
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        if not chat or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id):
            await message.answer("Команда доступна администраторам этого чата.")
            return
        rows = AnalyticsService(db).false_matches(chat.id, limit=10)
    if not rows:
        await message.answer("Ложных совпадений пока нет.")
        return
    await message.answer(
        "Последние отрицательные оценки:\n"
        + "\n\n".join(
            f"Event #{row['event_id']}, item #{row['knowledge_item_id']}, "
            f"score={row['similarity_score']}:\n{row['question'][:250]}"
            for row in rows
        )
    )


@router.message(Command("close"))
async def close_unanswered(message: Message) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Формат: /close <question_event_id>")
        return
    with SessionLocal() as db:
        chat = ChatRepository(db).get_by_telegram_id(message.chat.id)
        admin = AdminRepository(db).get_by_telegram_id(message.from_user.id)
        event = KnowledgeRepository(db).get_event(int(parts[1]))
        if (
            not chat
            or not admin
            or not event
            or event.chat_id != chat.id
            or not AdminRepository(db).is_chat_admin(chat.id, message.from_user.id)
        ):
            await message.answer("Вопрос не найден или у вас нет доступа.")
            return
        if event.resolved_at is not None:
            await message.answer("Вопрос уже закрыт.")
            return
        event.resolved_at = datetime.now(UTC)
        event.resolved_by_admin_id = admin.id
        db.commit()
    await message.answer("Вопрос закрыт без добавления ответа в базу знаний.")
