import hashlib
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.models.knowledge import BackupRun
from app.services.backup_storage import replicate_backup
from app.workers.tasks import create_database_backup


def bootstrap_backup() -> Path:
    backup_dir = Path(settings.backup_dir).resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)
    output = backup_dir / f"support-pre_migration-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.dump"
    url = make_url(settings.database_url)
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    subprocess.run(
        [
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
        ],
        env=env,
        check=True,
    )
    subprocess.run(["pg_restore", "--list", str(output)], check=True, capture_output=True)
    if settings.backup_s3_bucket:
        checksum = hashlib.sha256(output.read_bytes()).hexdigest()
        remote_key = replicate_backup(output, checksum)
        print(f"Pre-migration backup replicated off-site: {remote_key}")
    return output


def main() -> None:
    tables = set(inspect(engine).get_table_names())
    backup_reference = "not required for an empty database"
    if tables and "backup_runs" not in tables:
        backup_reference = str(bootstrap_backup())
    elif "backup_runs" in tables:
        run_id = create_database_backup.run("pre_migration", None)
        if run_id is None:
            raise SystemExit("Could not acquire the backup lock; migration cancelled")
        with SessionLocal() as db:
            run = db.get(BackupRun, run_id)
            if run is None or run.status != "completed":
                error = (
                    (run.error_message or run.offsite_error or run.status)
                    if run
                    else "backup run not found"
                )
                raise SystemExit(f"Pre-migration backup failed; migration cancelled: {error}")
        backup_reference = f"backup run #{run_id}"
    command.upgrade(Config("alembic.ini"), "head")
    print(f"Migration completed; pre-migration backup: {backup_reference}")


if __name__ == "__main__":
    main()
