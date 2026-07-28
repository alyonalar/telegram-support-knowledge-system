# Database Schema

The project uses SQLAlchemy 2.0 models and Alembic migrations. In production, embeddings are stored in PostgreSQL with pgvector support. In local tests, the model type falls back to JSON so the service layer can be tested without PostgreSQL.

## Entity Relationship Diagram

```mermaid
erDiagram
    ADMINS ||--o{ CHATS : fallback_admin
    ADMINS ||--o{ CHAT_ADMINS : assigned
    ADMINS ||--o{ KNOWLEDGE_ITEMS : creates
    ADMINS ||--o{ ADMIN_REPLY_CANDIDATES : writes
    CHATS ||--o{ CHAT_ADMINS : has
    CHATS ||--o{ KNOWLEDGE_ITEMS : owns
    CHATS ||--o{ QUESTION_EVENTS : receives
    CHATS ||--o{ ADMIN_REPLY_CANDIDATES : contains
    USERS ||--o{ QUESTION_EVENTS : asks
    KNOWLEDGE_ITEMS ||--o{ QUESTION_EVENTS : matches
    KNOWLEDGE_ITEMS ||--o{ ADMIN_REPLY_CANDIDATES : created_from
```

## `admins`

Purpose: Stores Telegram users who can manage support replies and add knowledge items through the bot workflow.

Main fields:

- `id` - internal primary key.
- `telegram_id` - Telegram user ID, unique.
- `username` - Telegram username.
- `full_name` - display name.
- `is_active` - admin status flag.
- `created_at` - creation timestamp.

Relations:

- Referenced by `chats.fallback_admin_id`.
- Referenced by `knowledge_items.created_by_admin_id`.
- Referenced by `admin_reply_candidates.admin_id`.

## `users`

Purpose: Stores Telegram users who ask questions in supported chats.

Main fields:

- `id` - internal primary key.
- `telegram_id` - Telegram user ID, unique.
- `username` - Telegram username.
- `full_name` - display name.
- `created_at` - creation timestamp.

Relations:

- Referenced by `question_events.user_id`.

## `chats`

Purpose: Stores Telegram group or channel settings and semantic search configuration.

Main fields:

- `id` - internal primary key.
- `telegram_chat_id` - Telegram chat ID, unique.
- `title` - chat title.
- `bot_username` - bot username used to detect mentions.
- `fallback_admin_id` - admin to mention during escalation.
- `confidence_threshold` - minimum semantic similarity required for automatic answers.
- `is_active` - enables or disables bot behavior for the chat.
- `created_at` - creation timestamp.

Relations:

- Owns `knowledge_items`.
- Owns `question_events`.
- Owns `admin_reply_candidates`.

## `chat_admins`

Purpose: Stores which administrators are assigned to a specific Telegram chat.

Main fields:

- `id` - internal primary key.
- `chat_id` - assigned chat.
- `admin_id` - assigned administrator.
- `is_active` - assignment status flag.
- `created_at` - creation timestamp.

Relations:

- Belongs to `chats`.
- Belongs to `admins`.
- Unique pair: `chat_id`, `admin_id`.

Bot behavior:

- During escalation, the bot mentions all active admins assigned to the chat.
- Admin replies are accepted for knowledge base learning only from admins assigned to that chat.

## `knowledge_items`

Purpose: Stores approved, draft, and archived support knowledge entries.

Main fields:

- `id` - internal primary key.
- `chat_id` - owning chat.
- `question` - canonical display question retained for API compatibility.
- `normalized_question` - normalized canonical question.
- `answer` - approved support answer.
- `embedding` - canonical vector retained for compatibility; search uses `knowledge_phrases`.
- `source_type` - `manual`, `admin_reply`, or `import`.
- `status` - `draft`, `approved`, or `archived`.
- `created_by_admin_id` - admin who created or approved the item.
- `usage_count` - number of automatic bot uses.
- `created_at` - creation timestamp.
- `updated_at` - update timestamp.

Relations:

- Belongs to `chats`.
- Can be referenced by `question_events.matched_knowledge_item_id`.
- Can be referenced by `admin_reply_candidates.knowledge_item_id`.

Indexes:

- `normalized_question` index.

## `knowledge_phrases`

Purpose: Stores one primary and any number of alternate formulations for a knowledge item.

Each phrase has normalized text, its own embedding, an embedding-model marker, and an HNSW cosine
index. Production search joins phrases to approved knowledge items and filters by `chat_id` before
returning an answer.

## Safety and operations tables

- `knowledge_item_revisions` stores snapshots before answer, phrase, archive, and restore changes.
- `answer_feedback` stores one helpful/not-helpful decision per answered question event.
- `knowledge_review_flags` sends repeatedly negative answers to owner review without auto-archiving.
- `backup_runs` records scheduled/manual PostgreSQL backup status, size, filename, checksum, and the
  result of encrypted off-site replication.

## `question_events`

Purpose: Stores every analyzed user question and the resulting bot decision.

Main fields:

- `id` - internal primary key.
- `chat_id` - chat where the question was asked.
- `user_id` - user who asked the question.
- `telegram_message_id` - Telegram message ID.
- `question_text` - original question text used by the bot.
- `normalized_question` - normalized text.
- `matched_knowledge_item_id` - matched knowledge item when available.
- `similarity_score` - semantic match score.
- `status` - `answered` or `escalated`; unresolved state is represented by `resolved_at IS NULL`.
- `query_embedding` - vector used for duplicate-escalation cooldown.
- `resolved_at` and `resolved_by_admin_id` - resolution lifecycle.
- `admin_notified` and `notification_suppressed_reason` - mute/quiet-hours/cooldown decision.
- `created_at` - creation timestamp.

Relations:

- Belongs to `chats`.
- Belongs to `users`.
- Optionally references `knowledge_items`.

## `admin_reply_candidates`

Purpose: Stores admin replies that may become new knowledge items after confirmation.

Main fields:

- `id` - internal primary key.
- `chat_id` - chat where the reply happened.
- `question_event_id` - escalated question that produced the reply.
- `admin_id` - admin who wrote the reply.
- `original_message_id` - original user message ID.
- `reply_message_id` - admin reply message ID.
- `extracted_question` - question extracted from the replied message.
- `extracted_answer` - admin answer text.
- `status` - `pending`, `approved`, or `rejected`.
- `knowledge_item_id` - created knowledge item after approval.
- `created_at` - creation timestamp.
- `updated_at` - update timestamp.

Relations:

- Belongs to `chats`.
- Belongs to `admins`.
- Optionally references `knowledge_items` after approval.

A partial unique index allows at most one `approved` candidate for each `question_event_id`. Service
transactions also lock the question event before processing a candidate, so simultaneous approvals by
different administrators are serialized; pending sibling candidates are rejected after the winner is
saved.

## `audit_logs`

Purpose: Stores important system and admin actions for traceability.

Main fields:

- `id` - internal primary key.
- `actor_type` - source of action, for example `bot`, `admin`, or `system`.
- `actor_id` - optional actor identifier.
- `action` - event name.
- `details` - JSON payload with contextual details.
- `created_at` - creation timestamp.

Relations:

- No strict foreign keys. This keeps audit logging flexible and resilient to future schema changes.
