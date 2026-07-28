from sqlalchemy.orm import Session

from app.models.entities import Admin, AdminRole
from app.repositories.admins import AdminRepository


class AdminService:
    def __init__(self, db: Session) -> None:
        self.repo = AdminRepository(db)

    def is_active_admin(self, telegram_id: int) -> bool:
        admin = self.repo.get_by_telegram_id(telegram_id)
        return bool(admin and admin.is_active)

    def create_admin(
        self,
        telegram_id: int,
        username: str | None = None,
        full_name: str | None = None,
        role: str = AdminRole.ADMIN.value,
    ) -> Admin:
        existing = self.repo.get_by_telegram_id(telegram_id)
        if existing:
            existing.is_active = True
            existing.username = username
            existing.full_name = full_name
            if role == AdminRole.OWNER.value:
                existing.role = role
            return existing
        return self.repo.create(
            telegram_id=telegram_id,
            username=username,
            full_name=full_name,
            role=role,
        )

    def is_chat_admin(self, chat_id: int, telegram_id: int) -> bool:
        return self.repo.is_chat_admin(chat_id, telegram_id)

    def add_admin_to_chat(
        self, chat_id: int, admin_id: int, receive_escalations: bool = True
    ):  # type: ignore[no-untyped-def]
        return self.repo.add_to_chat(chat_id, admin_id, receive_escalations)

    def is_owner(self, telegram_id: int) -> bool:
        admin = self.repo.get_by_telegram_id(telegram_id)
        return bool(admin and admin.is_active and admin.role == AdminRole.OWNER.value)

    def remove_admin_from_chat(self, chat_id: int, admin_id: int):  # type: ignore[no-untyped-def]
        return self.repo.remove_from_chat(chat_id, admin_id)
