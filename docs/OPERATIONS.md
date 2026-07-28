# Operations

## Owner bootstrap

Set the owner's Telegram user ID and a strong API token in `.env`:

```env
OWNER_TELEGRAM_ID=123456789
OWNER_API_TOKEN=replace-with-a-long-random-token
```

The owner must open a private chat with the bot and run `/start`. This creates or promotes the
matching administrator record. The configured owner has administrative access to every registered
chat, but receives escalation mentions only in chats where notifications are enabled.

Use `/notifications on` or `/notifications off` inside a registered group to change that subscription.

## Telegram administration

- `/unanswered [limit]` lists unresolved questions in the current chat.
- `/unanswered all` lists unresolved questions from every chat for the owner.
- `/close <event_id>` resolves a question without adding it to the knowledge base.
- `/mute 2h` temporarily suppresses administrator mentions.
- `/unmute` clears a temporary mute.
- `/hours` shows quiet hours; `/hours 22:00 09:00` changes them (owner only).
- `/threshold` shows the current search threshold; `/threshold 0.62` changes it (owner only).
- `/add_phrase <item_id> <text>` adds a separate search phrase.
- `/review` lists answers flagged by negative feedback.
- `/false_matches` shows recent negatively rated automatic matches.
- `/archive <item_id> [reason]` archives an answer (owner only).
- `/restore <item_id>` restores an archived answer (owner only).
- `/export csv` and `/export json` send a knowledge-base export in a private chat.
- `/backup` queues a PostgreSQL backup (owner only).
- `/backups` shows recent backup runs (owner only).

Quiet hours default to 22:00–09:00 in `Asia/Qyzylorda`. Questions are still recorded during quiet
hours and remain visible in `/unanswered`, but administrators are not mentioned.

## Backups

Celery Beat queues a PostgreSQL custom-format backup every day at 06:00 Kazakhstan time. Monday's
scheduled backup is retained as a weekly backup. Defaults:

- daily backups: 14 days;
- weekly backups: 8 weeks;
- manual backups: retained until removed by the owner.

Backups are written to the Docker `backups` volume, checked with `pg_restore --list`, and recorded in
`backup_runs` with their size and SHA-256 checksum.

### Encrypted off-site replication

Set `BACKUP_S3_BUCKET` to copy each successfully validated dump to AWS S3, Backblaze B2, Cloudflare
R2, MinIO, or another S3-compatible provider:

```env
BACKUP_S3_BUCKET=my-private-backup-bucket
BACKUP_S3_PREFIX=telegram-support
BACKUP_S3_REGION=eu-central-1
BACKUP_S3_ENDPOINT_URL=
BACKUP_S3_ACCESS_KEY_ID=
BACKUP_S3_SECRET_ACCESS_KEY=
BACKUP_S3_SSE=AES256
BACKUP_S3_KMS_KEY_ID=
```

For AWS, leave the endpoint empty. For another provider, set its HTTPS S3 endpoint. Credentials may
come from these variables or the normal AWS credential chain, such as an IAM role. Never commit them
to Git.

`AES256` enables provider-managed encryption at rest. Set `BACKUP_S3_SSE=aws:kms` and provide
`BACKUP_S3_KMS_KEY_ID` when a customer-managed AWS KMS key is required. Uploads use TLS, attach the
local SHA-256 as object metadata, and are verified with a remote `HEAD` request for both size and
checksum. A remote failure preserves the local dump and marks the run as `completed_with_warning`
with `offsite_status=failed`.

When off-site replication is configured, guarded migrations and destructive restores also upload and
verify their safety dump before continuing. A failed upload cancels the destructive operation.

The application does not delete remote objects. Configure versioning and a lifecycle policy on the
bucket, restrict credentials to the backup prefix, and periodically test recovery from the off-site
copy.

The application image pins the PostgreSQL 16 client tools to the PostgreSQL 16 server used by Compose.
Rebuild the worker image after changing either server version; a dump produced by a newer client may
contain settings that an older server cannot restore.

Validate a backup without modifying the database:

```bash
docker compose run --rm worker \
  python -m scripts.restore_backup /backups/support-manual-YYYYMMDDTHHMMSSZ.dump
```

Before an actual restore, stop the API, bot, worker, and beat. The restore command first restores the
dump into a temporary database, creates a fresh backup of the current database, and only then replaces
objects in the configured database:

```bash
docker compose run --rm worker \
  python -m scripts.restore_backup /backups/support-manual-YYYYMMDDTHHMMSSZ.dump \
  --apply --confirm RESTORE
```

After restoring, run `alembic upgrade head` and the health/integration checks before restarting access.

For normal upgrades, use the guarded migration command. It cancels the migration if the
pre-migration backup cannot be created and validated:

```bash
docker compose run --rm worker python -m scripts.safe_migrate
```

## Reproducible dependencies and images

`uv.lock` records exact direct and transitive dependency versions with artifact hashes. After an
intentional dependency change in `pyproject.toml`, regenerate it with uv 0.11.32 and commit both
files:

```bash
uv lock
```

Docker Compose uses the `development` image target, which contains pytest, Black, and Ruff. A
deployment image should use the final `runtime` target:

```bash
docker build --target runtime -t telegram-support:runtime .
```

The runtime target retains the PostgreSQL 16 client required for recovery, but excludes uv, pytest,
Black, Ruff, curl, and compiler toolchains.
