from __future__ import annotations

from app.models.entities import Chat
from app.repositories.base import Repository


class ChatRepository(Repository):
    def list(self) -> list[Chat]:
        return self.db.query(Chat).order_by(Chat.id).all()

    def get(self, chat_id: int) -> Chat | None:
        return self.db.get(Chat, chat_id)

    def get_by_telegram_id(self, telegram_chat_id: int) -> Chat | None:
        return self.db.query(Chat).filter(Chat.telegram_chat_id == telegram_chat_id).first()

    def create(self, **data) -> Chat:  # type: ignore[no-untyped-def]
        row = Chat(**data)
        self.db.add(row)
        self.db.flush()
        return row
