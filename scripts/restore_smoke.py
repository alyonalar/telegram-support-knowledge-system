import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.database import engine


def _postgres_args() -> tuple[list[str], dict[str, str]]:
    url = make_url(settings.database_url)
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    return (
        [
            "--host",
            url.host or "localhost",
            "--port",
            str(url.port or 5432),
            "--username",
            url.username or "postgres",
        ],
        env,
    )


def main() -> None:
    if os.getenv("ALLOW_DESTRUCTIVE_RESTORE_SMOKE") != "1":
        raise SystemExit("Set ALLOW_DESTRUCTIVE_RESTORE_SMOKE=1 for this destructive test")
    database = make_url(settings.database_url).database or ""
    if not any(marker in database.lower() for marker in ("test", "smoke")):
        raise SystemExit("Restore smoke test requires a database name containing 'test' or 'smoke'")

    marker_id = -int(datetime.now(UTC).strftime("%Y%m%d%H%M%S"))
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO chats (telegram_chat_id, title, bot_username)
                VALUES (:marker_id, 'restore-smoke-marker', 'restore_smoke_bot')
                """),
            {"marker_id": marker_id},
        )

    backup_dir = Path(settings.backup_dir).resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / "restore-smoke.dump"
    connection_args, env = _postgres_args()
    subprocess.run(
        [
            "pg_dump",
            "--format=custom",
            "--no-owner",
            "--no-acl",
            *connection_args,
            "--file",
            str(backup),
            database,
        ],
        env=env,
        check=True,
    )
    with engine.begin() as connection:
        connection.execute(
            text("DELETE FROM chats WHERE telegram_chat_id = :marker_id"),
            {"marker_id": marker_id},
        )

    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.restore_backup",
            str(backup),
            "--apply",
            "--confirm",
            "RESTORE",
        ],
        check=True,
    )
    with engine.connect() as connection:
        restored = connection.scalar(
            text("SELECT count(*) FROM chats WHERE telegram_chat_id = :marker_id"),
            {"marker_id": marker_id},
        )
    if restored != 1:
        raise SystemExit(f"Restore smoke test failed: expected marker once, found {restored}")
    print("Restore smoke test passed: deleted marker was restored exactly once.")


if __name__ == "__main__":
    main()
