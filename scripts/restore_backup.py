import argparse
import hashlib
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import settings
from app.services.backup_storage import replicate_backup


def command_args(executable: str, backup: Path) -> tuple[list[str], dict[str, str]]:
    url = make_url(settings.database_url)
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    args = [
        executable,
        "--host",
        url.host or "localhost",
        "--port",
        str(url.port or 5432),
        "--username",
        url.username or "postgres",
    ]
    if executable == "pg_restore":
        args.extend(
            [
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-acl",
                "--dbname",
                url.database or "postgres",
                str(backup),
            ]
        )
    return args, env


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate or restore a PostgreSQL custom-format backup"
    )
    parser.add_argument("backup", type=Path)
    parser.add_argument(
        "--apply", action="store_true", help="Actually replace objects in the configured database"
    )
    parser.add_argument("--confirm", help="Required value: RESTORE")
    args = parser.parse_args()
    backup = args.backup.resolve()
    if not backup.is_file():
        raise SystemExit(f"Backup does not exist: {backup}")
    subprocess.run(["pg_restore", "--list", str(backup)], check=True)
    checksum = hashlib.sha256(backup.read_bytes()).hexdigest()
    print(f"Backup is readable. SHA-256: {checksum}")
    if not args.apply:
        print("Validation only. Use --apply --confirm RESTORE to restore.")
        return
    if args.confirm != "RESTORE":
        raise SystemExit("Restore cancelled: pass --confirm RESTORE")
    url = make_url(settings.database_url)
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    connection_args = [
        "--host",
        url.host or "localhost",
        "--port",
        str(url.port or 5432),
        "--username",
        url.username or "postgres",
    ]
    check_database = f"support_restore_check_{datetime.now(UTC):%Y%m%d%H%M%S}"
    subprocess.run(["createdb", *connection_args, check_database], env=env, check=True)
    try:
        subprocess.run(
            [
                "pg_restore",
                *connection_args,
                "--no-owner",
                "--no-acl",
                "--dbname",
                check_database,
                str(backup),
            ],
            env=env,
            check=True,
        )
        subprocess.run(
            [
                "psql",
                *connection_args,
                "--dbname",
                check_database,
                "--command",
                "SELECT count(*) AS knowledge_items FROM knowledge_items;",
            ],
            env=env,
            check=True,
        )
        print("Temporary restore validation completed.")
    finally:
        subprocess.run(
            ["dropdb", *connection_args, "--if-exists", check_database],
            env=env,
            check=False,
        )
    backup_dir = Path(settings.backup_dir).resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)
    before_restore = backup_dir / f"support-before-restore-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.dump"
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
            str(before_restore),
            url.database or "postgres",
        ],
        env=env,
        check=True,
    )
    subprocess.run(["pg_restore", "--list", str(before_restore)], check=True)
    print(f"Current database saved to {before_restore}")
    if settings.backup_s3_bucket:
        before_restore_checksum = hashlib.sha256(before_restore.read_bytes()).hexdigest()
        remote_key = replicate_backup(before_restore, before_restore_checksum)
        print(f"Current database replicated off-site: {remote_key}")
    command, env = command_args("pg_restore", backup)
    subprocess.run(command, env=env, check=True)
    print("Restore completed. Run migrations and application checks before reopening access.")


if __name__ == "__main__":
    main()
