import hashlib
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from boto3.exceptions import Boto3Error
from botocore.exceptions import BotoCoreError
from redis import Redis
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.database import SessionLocal
from app.integrations.embeddings import get_embedding_provider
from app.models.knowledge import BackupRun
from app.services.backup_storage import BackupReplicationError, replicate_backup
from app.services.knowledge_service import KnowledgeService
from app.workers.celery_app import celery_app


@celery_app.task
def regenerate_knowledge_embedding(item_id: int) -> None:
    with SessionLocal() as db:
        try:
            KnowledgeService(db, get_embedding_provider()).regenerate_embeddings(item_id)
        except ValueError as exc:
            if str(exc) == "knowledge item not found":
                return
            raise
        db.commit()


def _remove_expired_backups(directory: Path) -> None:
    now = datetime.now(UTC).timestamp()
    limits = {
        "daily": settings.backup_daily_retention * 86400,
        "weekly": settings.backup_weekly_retention * 7 * 86400,
    }
    for path in directory.glob("support-*.dump"):
        if "-manual-" in path.name or "-pre_migration-" in path.name:
            continue
        backup_type = "weekly" if "-weekly-" in path.name else "daily"
        if now - path.stat().st_mtime > limits[backup_type]:
            path.unlink(missing_ok=True)


@celery_app.task(name="app.workers.tasks.create_database_backup")
def create_database_backup(
    requested_type: str = "manual",
    created_by_admin_id: int | None = None,
) -> int | None:
    redis_client = Redis.from_url(settings.redis_url)
    lock = redis_client.lock("support:backup", timeout=60 * 60, blocking_timeout=1)
    if not lock.acquire(blocking=True):
        return None
    try:
        with SessionLocal() as db:
            backup_type = requested_type
            if requested_type == "scheduled":
                backup_type = "weekly" if datetime.now(UTC).weekday() == 0 else "daily"
            run = BackupRun(
                backup_type=backup_type,
                status="running",
                offsite_status="pending" if settings.backup_s3_bucket else "disabled",
                created_by_admin_id=created_by_admin_id,
                started_at=datetime.now(UTC),
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            backup_dir = Path(settings.backup_dir).resolve()
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            output = backup_dir / f"support-{backup_type}-{timestamp}.dump"
            url = make_url(settings.database_url)
            env = os.environ.copy()
            if url.password:
                env["PGPASSWORD"] = url.password
            command = [
                "pg_dump",
                "--format=custom",
                "--no-owner",
                "--no-acl",
                "--host",
                url.host or "localhost",
                "--port",
                str(url.port or 5432),
                "--username",
                url.username or "postgres",
                "--file",
                str(output),
                url.database or "postgres",
            ]
            try:
                subprocess.run(command, env=env, check=True, capture_output=True, text=True)
                subprocess.run(
                    ["pg_restore", "--list", str(output)], check=True, capture_output=True
                )
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                run.status = "completed"
                run.filename = output.name
                run.checksum = digest
                run.size = output.stat().st_size
                if settings.backup_s3_bucket:
                    try:
                        run.offsite_key = replicate_backup(output, digest)
                        run.offsite_status = "completed"
                    except (
                        BackupReplicationError,
                        Boto3Error,
                        BotoCoreError,
                        OSError,
                    ) as exc:
                        run.status = "completed_with_warning"
                        run.offsite_status = "failed"
                        run.offsite_error = str(exc)[:4000]
                _remove_expired_backups(backup_dir)
            except (OSError, subprocess.CalledProcessError) as exc:
                run.status = "failed"
                if settings.backup_s3_bucket:
                    run.offsite_status = "not_attempted"
                run.error_message = str(exc)[:4000]
                output.unlink(missing_ok=True)
            run.finished_at = datetime.now(UTC)
            db.commit()
            return run.id
    finally:
        try:
            lock.release()
        except Exception:
            pass
        redis_client.close()
