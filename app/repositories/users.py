from app.models.entities import User
from app.repositories.base import Repository


class UserRepository(Repository):
    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_or_create(self, telegram_id: int, username: str | None, full_name: str | None) -> User:
        row = self.db.query(User).filter(User.telegram_id == telegram_id).first()
        if row:
            return row
        row = User(telegram_id=telegram_id, username=username, full_name=full_name)
        self.db.add(row)
        self.db.flush()
        return row
