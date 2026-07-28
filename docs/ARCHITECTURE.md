# Architecture

Telegram Support Knowledge System is intentionally organized as a production-like backend project. The code separates transport concerns, business logic, data access, integrations, and background processing.

## High-Level Flow

```mermaid
flowchart TD
    TG[Telegram Group] --> H[aiogram Handlers]
    H --> S[Service Layer]
    API[FastAPI Routes] --> S
    S --> R[Repositories]
    R --> DB[(PostgreSQL)]
    S --> EP[EmbeddingProvider]
    S --> AL[AuditLogService]
    W[Celery Worker] --> S
```

## Repository Pattern

Repositories live in `app/repositories` and encapsulate database access.

Responsibilities:

- Query SQLAlchemy models.
- Create and fetch rows.
- Keep persistence details out of routes, handlers, and services.

Examples:

- `AdminRepository`
- `ChatRepository`
- `UserRepository`
- `KnowledgeRepository`

This makes services easier to test and keeps SQLAlchemy-specific operations in one layer.

## Service Layer

Services live in `app/services` and contain business rules.

Examples:

- `QuestionService` decides whether a question is answered or escalated.
- `SemanticSearchService` calculates similarity and applies the confidence threshold.
- `KnowledgeService` creates, updates, approves, archives, and generates embeddings for knowledge items.
- `EscalationService` creates pending admin reply candidates.
- `AnalyticsService` aggregates support metrics.
- `AuditLogService` records important actions.

This design prevents business logic from leaking into FastAPI routes or Telegram handlers.

## Chat-Scoped Administrators

Administrators are stored globally in `admins`, but their permissions are assigned per chat through `chat_admins`.

This allows the bot to:

- Mention all active administrators of the current Telegram group or channel during escalation.
- Accept admin replies for knowledge base learning only from administrators assigned to that chat.
- Reuse the same administrator account across multiple chats later.

## Multi-Chat Isolation

The bot can run as one process and serve many Telegram groups and channels.

The isolation boundary is `chats.id`:

- `knowledge_items.chat_id` keeps knowledge bases separate.
- `question_events.chat_id` keeps analytics and event history separate.
- `admin_reply_candidates.chat_id` keeps learning candidates separate.
- `chat_admins.chat_id` keeps administrator permissions separate.
- `SemanticSearchService.find_best()` always receives the current `chat_id` and filters approved answers by it.

This prevents answers from one group or channel from being used in another one.

## Why Business Logic Is Not In Handlers

Telegram handlers and API routes are transport adapters. Their job is to parse input, call services, commit transactions, and return output.

Keeping business logic in services has practical benefits:

- The same logic can be reused by API, bot, worker, and tests.
- Tests can call services directly without Telegram or HTTP setup.
- Handlers stay small and easier to audit.
- Future frontend or webhook integrations can reuse the same services.

## Embedding Provider Abstraction

The project defines an `EmbeddingProvider` interface in `app/integrations/embeddings/base.py`.

Implementations:

- `FakeEmbeddingProvider` for tests and local development.
- `OpenAIEmbeddingProvider` for external embeddings.

Benefits:

- Providers can be swapped through configuration.
- Business logic does not depend on OpenAI-specific SDK code.
- Tests are deterministic and do not require network access.
- Future providers can be added without changing service APIs.

## Semantic Search And Threshold

Each chat has a `confidence_threshold`. The bot answers only when the best semantic match is at or above that threshold.

If the score is lower, the question is escalated. This conservative behavior is intentional: the bot should not invent answers or respond with low-confidence guesses.

Production search runs in PostgreSQL. It orders `knowledge_phrases` by pgvector cosine distance and
returns one nearest approved answer from the current chat. SQLite unit tests use the deterministic
Python cosine fallback; a PostgreSQL integration test verifies the real vector query and schema.

## Background Worker

Celery is configured in `app/workers`.

Current worker responsibility:

- Regenerate every searchable phrase embedding for a knowledge item asynchronously and synchronize
  its legacy canonical vector.
- Create manual and scheduled PostgreSQL backups.
- Validate backup archives, enforce local retention, and optionally replicate them with mandatory
  encryption to S3-compatible storage.

Celery Beat schedules the daily backup. Redis also stores aiogram FSM state for Telegram editing.

Why a worker exists in the architecture:

- Embedding generation may become slow with external providers.
- Bulk imports should not block API requests.
- Future analytics aggregation and topic clustering can run in background jobs.

## Dependency Injection

FastAPI dependencies live in `app/api/deps.py`.

They provide:

- Database sessions.
- Admin token validation.
- Embedding provider resolution.

This keeps route functions short and makes infrastructure dependencies explicit.

## Database And Migrations

SQLAlchemy models live in `app/models`. Alembic migrations live in `alembic/versions`.

The migrations create:

- Core tables.
- `vector` extension.
- pgvector HNSW index for separate knowledge phrase embeddings.
- Owner/admin permissions and chat-scoped notification subscriptions.
- Feedback, review flags, revisions, and backup run history.

## Design Tradeoffs

The MVP intentionally avoids:

- Full frontend development.
- A public end-user authentication system; the API remains owner-token protected.
- Multiple embedding providers beyond fake and OpenAI.
- Automatic deletion of negatively rated answers; owner review is required.

These choices keep the project focused on backend architecture and the core support automation workflow.
