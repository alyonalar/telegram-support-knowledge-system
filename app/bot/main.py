import asyncio

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage

from app.bot.handlers import admin_replies, callbacks, commands, editing, user_questions
from app.core.config import settings
from app.core.logging import configure_logging


async def main() -> None:
    configure_logging()
    if not settings.bot_token or settings.bot_token == "replace-me":
        raise RuntimeError("BOT_TOKEN is required")
    if settings.owner_telegram_id is None:
        raise RuntimeError("OWNER_TELEGRAM_ID is required")
    bot = Bot(settings.bot_token)
    storage = RedisStorage.from_url(settings.redis_url)
    dp = Dispatcher(storage=storage)
    dp.include_router(commands.router)
    dp.include_router(callbacks.router)
    dp.include_router(editing.router)
    dp.include_router(user_questions.router)
    dp.include_router(admin_replies.router)
    try:
        await dp.start_polling(bot)
    finally:
        await storage.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
