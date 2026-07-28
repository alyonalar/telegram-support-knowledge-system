from fastapi import APIRouter

from app.api.deps import AdminToken, DbSession
from app.models.knowledge import BackupRun
from app.workers.tasks import create_database_backup

router = APIRouter(prefix="/operations", tags=["operations"])


@router.post("/backups")
def create_backup(_: AdminToken) -> dict[str, str]:
    task = create_database_backup.delay("manual", None)
    return {"status": "queued", "task_id": task.id}


@router.get("/backups")
def list_backups(db: DbSession, _: AdminToken) -> list[dict]:
    runs = db.query(BackupRun).order_by(BackupRun.id.desc()).limit(50).all()
    return [
        {
            "id": run.id,
            "type": run.backup_type,
            "status": run.status,
            "filename": run.filename,
            "checksum": run.checksum,
            "size": run.size,
            "created_at": run.created_at,
            "finished_at": run.finished_at,
            "error": run.error_message,
            "offsite_status": run.offsite_status,
            "offsite_key": run.offsite_key,
            "offsite_error": run.offsite_error,
        }
        for run in runs
    ]
