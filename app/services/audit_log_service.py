from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


class AuditLogService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def log(
        self, actor_type: str, action: str, actor_id: str | None = None, **details: Any
    ) -> AuditLog:
        row = AuditLog(actor_type=actor_type, actor_id=actor_id, action=action, details=details)
        self.db.add(row)
        self.db.flush()
        return row
