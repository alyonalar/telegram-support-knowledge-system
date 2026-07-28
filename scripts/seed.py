import app.models  # noqa: F401 - registers all SQLAlchemy models on Base.metadata
from app.core.database import Base, SessionLocal, engine
from app.integrations.embeddings import get_embedding_provider
from app.repositories.chats import ChatRepository
from app.services.admin_service import AdminService
from app.services.knowledge_service import KnowledgeService


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        admin = AdminService(db).create_admin(
            telegram_id=1001, username="support_admin", full_name="Support Admin"
        )
        chat = ChatRepository(db).get_by_telegram_id(-1001234567890)
        if chat is None:
            chat = ChatRepository(db).create(
                telegram_chat_id=-1001234567890,
                title="Demo Support Group",
                bot_username="support_bot",
                fallback_admin_id=admin.id,
                confidence_threshold=0.55,
            )
        AdminService(db).add_admin_to_chat(chat.id, admin.id)
        service = KnowledgeService(db, get_embedding_provider())
        if not service.repo.list(chat_id=chat.id):
            access = service.create_item(
                chat.id,
                "Когда откроется доступ?",
                "Доступ открывается после оплаты и проверки заявки.",
                status="approved",
                created_by_admin_id=admin.id,
            )
            for phrase in (
                "Когда откроется доступ к курсу?",
                "Где найти уроки?",
                "Почему у меня нет доступа?",
                "Как попасть на обучение?",
            ):
                service.add_phrase(access.id, phrase, admin.id)
            payment = service.create_item(
                chat.id,
                "Как оплатить курс?",
                "Оплатить курс можно по ссылке в личном кабинете или через администратора.",
                status="approved",
                created_by_admin_id=admin.id,
            )
            for phrase in ("Где внести оплату за курс?", "Как оплатить обучение?", "Куда платить?"):
                service.add_phrase(payment.id, phrase, admin.id)
            password = service.create_item(
                chat.id,
                "Как восстановить пароль?",
                "Используйте кнопку восстановления пароля на странице входа.",
                status="approved",
                created_by_admin_id=admin.id,
            )
            for phrase in ("Что делать, если забыл пароль?", "Как вернуть доступ к аккаунту?"):
                service.add_phrase(password.id, phrase, admin.id)
            pricing = service.create_item(
                chat.id,
                "Где посмотреть тарифы?",
                "Актуальные тарифы доступны на странице /pricing.",
                status="approved",
                created_by_admin_id=admin.id,
            )
            for phrase in ("Какие есть тарифы?", "Сколько стоит обучение?"):
                service.add_phrase(pricing.id, phrase, admin.id)
        db.commit()
    print("Seed data created")


if __name__ == "__main__":
    main()
