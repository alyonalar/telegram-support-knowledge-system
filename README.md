# Telegram Support Knowledge System

[![CI](https://github.com/alyonalar/telegram-support-knowledge-system/actions/workflows/ci.yml/badge.svg)](https://github.com/alyonalar/telegram-support-knowledge-system/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)](https://docs.docker.com/compose/)

A Telegram bot that helps administrators of student groups answer recurring questions. It searches a chat-specific knowledge base, replies when a match is confident, and sends unfamiliar questions to the administrators who can turn their replies into new knowledge.

I built it for a Telegram community I administer: one owner, several trusted administrators, multiple groups or channels, and a few thousand potential members. The scope is intentionally practical and focuses on permissions, search quality, concurrent chat workflows, data safety, and recovery.

Part of my [Engineering Portfolio](https://github.com/alyonalar/engineering-portfolio).

## What the bot does

1. A student mentions the bot in a registered group or channel.
2. The bot normalizes the question and searches only that chat's knowledge base.
3. A confident match produces an automatic answer with **Helpful / Not helpful** feedback buttons.
4. An unknown question is recorded and escalated to the chat's administrators.
5. An administrator replies in Telegram and can approve, reject, or edit the proposed answer before saving it.
6. Approved answers and their alternative question phrases become available to future searches.

```mermaid
flowchart LR
    Q["Question in Telegram"] --> S["pgvector cosine search"]
    S -->|"above chat threshold"| A["Automatic answer + feedback"]
    S -->|"below threshold"| E["Unanswered queue + admin escalation"]
    E --> R["Admin reply"]
    R --> C["Approve, edit, or reject"]
    C --> K["Versioned knowledge item"]
    A -->|"repeated negative feedback"| V["Owner review queue"]
```

## Main features

- Multi-chat architecture with strict knowledge-base and analytics isolation by `chat_id`.
- `owner` and `admin` roles. The owner has global management access; regular administrators are limited to their assigned chats.
- Separate notification subscriptions, so the owner can manage every chat without being mentioned in all of them.
- PostgreSQL cosine-distance search over `knowledge_phrases` with an HNSW pgvector index.
- A separate canonical question and multiple independently searchable alternative phrases per answer.
- Per-chat confidence thresholds and a false-match log based on negative feedback.
- Question lifecycle tracking: answered, escalated, suppressed, resolved, and linked to the resulting knowledge item.
- Secure, idempotent Telegram callbacks and Redis-backed FSM editing before an answer is saved.
- Concurrent admin confirmations are serialized per question; only one reply can become its knowledge item.
- Version history, soft archive, restore, and owner review actions for knowledge items.
- `/unanswered` queue and manual resolution of questions that do not belong in the knowledge base.
- Administrator mention controls: temporary mute, configurable quiet hours, and a similarity cooldown for repeated questions.
- Default quiet hours of 22:00–09:00 in `Asia/Qyzylorda`; questions are still recorded while mentions are suppressed.
- User feedback does not delete an answer automatically. Repeated negative ratings create a review task for the owner, who can keep, edit, or archive it.
- JSON and CSV knowledge-base export.
- Manual and scheduled PostgreSQL backups with validation, checksums, retention, and run history.
- Optional encrypted replication of verified backups to S3-compatible off-site storage.
- Guarded migration and restore commands that create safety backups before changing existing data.
- Token-protected FastAPI administration API, Swagger UI, input validation, pagination, conflict handling, and readiness checks.

## Technology stack

- Python 3.12, FastAPI, Pydantic
- aiogram 3 with Redis FSM storage
- PostgreSQL 16, SQLAlchemy 2.0, Alembic, pgvector
- Redis, Celery worker, Celery Beat
- OpenAI embeddings or a deterministic local `FakeEmbeddingProvider`
- Docker Compose
- `uv.lock` for reproducible dependency resolution
- pytest, Ruff, Black

## Project structure

```text
app/
|-- api/             FastAPI routes and dependencies
|-- bot/             aiogram handlers, keyboards, and FSM states
|-- core/            configuration, database, and logging
|-- integrations/    embedding provider adapters
|-- models/          SQLAlchemy entities
|-- repositories/    database access
|-- schemas/         API request and response models
|-- services/        application rules and workflows
`-- workers/         Celery configuration and backup tasks

alembic/              database migrations
scripts/              safe migration, restore, and seed commands
tests/                unit and PostgreSQL integration tests
docs/                 API, architecture, database, and operations notes
```

The application keeps Telegram handlers relatively small: repositories own queries, services contain business rules, and both the API and the bot reuse the same service layer. See [architecture notes](docs/ARCHITECTURE.md), [database documentation](docs/DATABASE.md), [API notes](docs/API.md), and the [operations guide](docs/OPERATIONS.md).

## Quick start

Requirements: Docker with Docker Compose and a Telegram bot token from `@BotFather`.

1. Copy the example configuration:

   ```bash
   cp .env.example .env
   ```

2. Set at least these values in `.env`:

   ```env
   BOT_TOKEN=your-telegram-bot-token
   OWNER_TELEGRAM_ID=your-numeric-telegram-user-id
   OWNER_API_TOKEN=generate-a-long-random-token
   EMBEDDING_PROVIDER=fake
   ```

   `FakeEmbeddingProvider` keeps local development free and deterministic. For real semantic quality, set `EMBEDDING_PROVIDER=openai` and provide `OPENAI_API_KEY`.

3. Build the images and run the guarded migration:

   ```bash
   docker compose build
   docker compose run --rm worker python -m scripts.safe_migrate
   ```

4. Start the application:

   ```bash
   docker compose up -d api bot worker beat
   ```

5. Open `http://localhost:8000/docs`. Protected API routes expect the owner token in the `X-Admin-Token` header.

6. Open a private chat with the bot and send `/start`. When the Telegram ID matches `OWNER_TELEGRAM_ID`, the account is created or promoted to owner.

7. Register a Telegram chat through the API, add the bot to it, and enable notifications with `/notifications on` if the owner should receive escalation mentions there.

The bot must be able to read group messages. For a group, disable BotFather Privacy Mode; for a channel, add the bot as an administrator. Channel posts support search and escalation, while reply-based knowledge capture is intended for groups.

## Useful Telegram commands

| Command | Access | Purpose |
| --- | --- | --- |
| `/unanswered [limit]` | chat admin | Show unresolved questions in the current chat |
| `/unanswered all` | owner | Show unresolved questions across all chats |
| `/close <event_id>` | chat admin | Resolve a question without saving an answer |
| `/mute 2h` / `/unmute` | chat admin | Temporarily suppress administrator mentions |
| `/hours 22:00 09:00` | owner | Configure quiet hours for the current chat |
| `/threshold 0.62` | owner | Set the current chat's confidence threshold |
| `/review` | chat admin | Show answers flagged by negative feedback |
| `/false_matches` | chat admin | Inspect recent negatively rated matches |
| `/add_phrase <item_id> <text>` | chat admin | Add an alternative question phrase |
| `/archive <item_id> [reason]` | owner | Soft-archive a knowledge item |
| `/restore <item_id>` | owner | Restore an archived item |
| `/export csv` or `/export json` | chat admin | Send an export in a private message |
| `/backup` / `/backups` | owner | Start a backup or inspect recent runs |
| `/add_admin` as a reply | owner | Assign a Telegram user to the current chat |
| `/notifications on\|off` | chat admin | Enable or disable personal escalation mentions |

## Backups and recovery

Celery Beat schedules a PostgreSQL custom-format dump every day at 06:00 Kazakhstan time. Daily backups are kept for 14 days and Monday backups for 8 weeks by default; manual and pre-migration backups are retained. Every completed dump is checked with `pg_restore --list` and recorded with its size and SHA-256 checksum. When `BACKUP_S3_BUCKET` is configured, the verified file is also uploaded to S3-compatible storage with mandatory AES-256 or KMS encryption and checked by size and checksum metadata.

Validate a dump without changing the database:

```bash
docker compose run --rm worker \
  python -m scripts.restore_backup /backups/support-manual-YYYYMMDDTHHMMSSZ.dump
```

An actual restore requires the explicit `--apply --confirm RESTORE` flags. It first restores into a temporary database, verifies the data, and creates another backup of the current database. Full recovery instructions are in [docs/OPERATIONS.md](docs/OPERATIONS.md).

The Docker volume protects against accidental deletion inside the application, but not against loss of the host machine. Configure the optional S3-compatible replication described in [docs/OPERATIONS.md](docs/OPERATIONS.md) before relying on backups for recovery.

## Tests and quality

Run the normal test suite:

```bash
docker compose run --rm worker pytest -q
```

SQLite is used for fast service-level tests. The PostgreSQL integration test is skipped unless `DATABASE_URL` points to a PostgreSQL database with the current migrations; it verifies the operational schema and real pgvector queries.

```bash
docker compose run --rm worker ruff check .
docker compose run --rm worker black --check .
docker compose run --rm worker python -m compileall -q app tests scripts
```

The test suite covers chat isolation, role boundaries, callback authorization and idempotency, FSM editing, quiet hours, cooldown search, feedback review, archive/restore revisions, exports, and PostgreSQL/pgvector integration. GitHub Actions also builds the runtime image and performs a destructive dump/delete/restore smoke test against a disposable PostgreSQL database.

## Scope and limitations

- The target is a personal student community, not an internet-scale platform. pgvector keeps search inside PostgreSQL and avoids loading an entire chat's knowledge base into Python while leaving enough room for growth.
- Negative feedback opens a review task instead of automatically deleting knowledge. A wrong user rating cannot silently remove a useful answer.
- The owner is globally authorized but receives notifications only after opting in for a chat. This separates management rights from on-call responsibility.
- The administration API uses one owner token rather than a full user-facing authentication system. This is appropriate for the current single-owner setup, but not for a public multi-tenant product.
- Off-site backup replication is opt-in. Bucket lifecycle rules, credentials, access monitoring, and periodic recovery drills remain deployment responsibilities.
- There is no separate frontend; Swagger and Telegram commands are the administration interfaces.
- The fake embedding provider is intended for development and tests, not for evaluating real semantic-search quality.

## Documentation

- [API reference](docs/API.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database schema](docs/DATABASE.md)
- [Operations and recovery](docs/OPERATIONS.md)
