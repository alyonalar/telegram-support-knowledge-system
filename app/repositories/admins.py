from __future__ import annotations

from app.models.entities import Admin, AdminRole, ChatAdmin
from app.repositories.base import Repository


class AdminRepository(Repository):
    def list(self) -> list[Admin]:
        return self.db.query(Admin).order_by(Admin.id).all()

    def get(self, admin_id: int) -> Admin | None:
        return self.db.get(Admin, admin_id)

    def get_by_telegram_id(self, telegram_id: int) -> Admin | None:
        return self.db.query(Admin).filter(Admin.telegram_id == telegram_id).first()

    def create(self, **data) -> Admin:  # type: ignore[no-untyped-def]
        row = Admin(**data)
        self.db.add(row)
        self.db.flush()
        return row

    def list_chat_admins(self, chat_id: int, notifications_only: bool = False) -> list[Admin]:
        query = (
            self.db.query(Admin)
            .join(ChatAdmin, ChatAdmin.admin_id == Admin.id)
            .filter(
                ChatAdmin.chat_id == chat_id,
                ChatAdmin.is_active.is_(True),
                Admin.is_active.is_(True),
            )
        )
        if notifications_only:
            query = query.filter(ChatAdmin.receive_escalations.is_(True))
        return query.order_by(Admin.id).all()

    def is_chat_admin(self, chat_id: int, telegram_id: int) -> bool:
        admin = self.get_by_telegram_id(telegram_id)
        if admin and admin.is_active and admin.role == AdminRole.OWNER.value:
            return True
        return (
            self.db.query(ChatAdmin)
            .join(Admin, Admin.id == ChatAdmin.admin_id)
            .filter(
                ChatAdmin.chat_id == chat_id,
                ChatAdmin.is_active.is_(True),
                Admin.telegram_id == telegram_id,
                Admin.is_active.is_(True),
            )
            .first()
            is not None
        )

    def add_to_chat(
        self, chat_id: int, admin_id: int, receive_escalations: bool = True
    ) -> ChatAdmin:
        row = (
            self.db.query(ChatAdmin)
            .filter(ChatAdmin.chat_id == chat_id, ChatAdmin.admin_id == admin_id)
            .first()
        )
        if row:
            row.is_active = True
            row.receive_escalations = receive_escalations
            self.db.flush()
            return row
        row = ChatAdmin(
            chat_id=chat_id,
            admin_id=admin_id,
            receive_escalations=receive_escalations,
        )
        self.db.add(row)
        self.db.flush()
        return row

    def get_chat_assignment(self, chat_id: int, admin_id: int) -> ChatAdmin | None:
        return (
            self.db.query(ChatAdmin)
            .filter(ChatAdmin.chat_id == chat_id, ChatAdmin.admin_id == admin_id)
            .first()
        )

    def remove_from_chat(self, chat_id: int, admin_id: int) -> ChatAdmin | None:
        row = (
            self.db.query(ChatAdmin)
            .filter(ChatAdmin.chat_id == chat_id, ChatAdmin.admin_id == admin_id)
            .first()
        )
        if row:
            row.is_active = False
            self.db.flush()
        return row
