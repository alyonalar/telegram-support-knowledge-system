# API Reference

The Admin API is implemented with FastAPI. Swagger UI is available at `/docs`.

All protected endpoints require the header:

```text
X-Admin-Token: <OWNER_API_TOKEN>
```

The examples below assume `OWNER_API_TOKEN` has been exported in the shell.

Base URL for local Docker development:

```text
http://localhost:8000
```

## Health

### `GET /health`

Purpose: Check that the API process is running.

Request: No body.

Response:

```json
{
  "status": "ok"
}
```

Example:

```bash
curl http://localhost:8000/health
```

## Knowledge Items

### `GET /knowledge-items`

Purpose: List knowledge base items. Optional `chat_id` filters items by chat.

Request: Query parameters: `chat_id` optional integer.

Response: Array of knowledge items.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" "http://localhost:8000/knowledge-items?chat_id=1"
```

### `POST /knowledge-items`

Purpose: Create a new knowledge item. The service normalizes the question and generates an embedding.

Request:

```json
{
  "chat_id": 1,
  "question": "When will access be opened?",
  "answer": "Access is opened after payment and request verification.",
  "source_type": "manual",
  "status": "draft",
  "created_by_admin_id": 1
}
```

Response:

```json
{
  "id": 1,
  "chat_id": 1,
  "question": "When will access be opened?",
  "normalized_question": "when will access be opened",
  "answer": "Access is opened after payment and request verification.",
  "source_type": "manual",
  "status": "draft",
  "created_by_admin_id": 1,
  "usage_count": 0,
  "created_at": "2026-06-29T10:00:00Z",
  "updated_at": "2026-06-29T10:00:00Z"
}
```

Example:

```bash
curl -X POST http://localhost:8000/knowledge-items \
  -H "X-Admin-Token: $OWNER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"chat_id":1,"question":"When will access be opened?","answer":"After payment.","status":"approved"}'
```

### `GET /knowledge-items/{id}`

Purpose: Get one knowledge item by ID.

Request: Path parameter `id`.

Response: One knowledge item.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/knowledge-items/1
```

### `PATCH /knowledge-items/{id}`

Purpose: Update a knowledge item. If `question` changes, normalized text and embedding are regenerated.

Request:

```json
{
  "question": "How do I get access?",
  "answer": "Access appears after payment.",
  "status": "approved"
}
```

Response: Updated knowledge item.

Example:

```bash
curl -X PATCH http://localhost:8000/knowledge-items/1 \
  -H "X-Admin-Token: $OWNER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status":"approved"}'
```

### `DELETE /knowledge-items/{id}`

Purpose: Delete a knowledge item.

Request: Path parameter `id`.

Response:

```json
{
  "status": "deleted"
}
```

Example:

```bash
curl -X DELETE -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/knowledge-items/1
```

### `POST /knowledge-items/{id}/archive`

Purpose: Mark a knowledge item as archived.

Request: Path parameter `id`.

Response: Updated knowledge item with `status=archived`.

Example:

```bash
curl -X POST -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/knowledge-items/1/archive
```

### `POST /knowledge-items/{id}/approve`

Purpose: Mark a knowledge item as approved and available for search.

Request: Path parameter `id`.

Response: Updated knowledge item with `status=approved`.

Example:

```bash
curl -X POST -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/knowledge-items/1/approve
```

## Questions

### `GET /questions/events`

Purpose: List recorded question events. Optional `chat_id` filters events by group/channel.

Request: No body.

Response: Array of question events.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/questions/events
```

### `GET /questions/unanswered`

Purpose: List escalated question events that have not been resolved. Optional `chat_id` filters events
by group/channel.

Request: No body.

Response: Array of question events.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/questions/unanswered
```

### `GET /questions/escalated`

Purpose: List question events escalated to administrators. Optional `chat_id` filters events by group/channel.

Request: No body.

Response: Array of question events.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/questions/escalated
```

## Analytics

### `GET /analytics/summary`

Purpose: Return total questions, bot-answered questions, escalations, and automation rate. Optional `chat_id` returns metrics for one group/channel.

Request: No body.

Response:

```json
{
  "total_questions": 100,
  "answered_by_bot": 72,
  "escalated_to_admin": 28,
  "automation_rate": 72.0
}
```

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/analytics/summary
```

### `GET /analytics/top-questions`

Purpose: Return top repeated normalized questions. Optional `chat_id` filters results by group/channel.

Request: No body.

Response:

```json
[
  {"question": "how do i pay for the course", "count": 12}
]
```

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/analytics/top-questions
```

### `GET /analytics/bot-effectiveness`

Purpose: Return the same effectiveness summary as `/analytics/summary` for dashboard usage. Optional `chat_id` filters metrics by group/channel.

Request: No body.

Response: Summary object.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/analytics/bot-effectiveness
```

### `GET /analytics/no-match-topics`

Purpose: Return top questions that were escalated or had no match. Optional `chat_id` filters results by group/channel.

Request: No body.

Response:

```json
[
  {"question": "where is my certificate", "count": 5}
]
```

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/analytics/no-match-topics
```

### `GET /analytics/top-knowledge-items`

Purpose: Return most used knowledge items ordered by `usage_count`. Optional `chat_id` filters results by group/channel.

Request: No body.

Response: Array of knowledge items.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/analytics/top-knowledge-items
```

## Admins

### `GET /admins`

Purpose: List administrators.

Request: No body.

Response: Array of admins.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/admins
```

### `POST /admins`

Purpose: Create or reactivate an administrator by Telegram ID.

Request:

```json
{
  "telegram_id": 1001,
  "username": "support_admin",
  "full_name": "Support Admin"
}
```

Response: Admin object.

Example:

```bash
curl -X POST http://localhost:8000/admins \
  -H "X-Admin-Token: $OWNER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"telegram_id":1001,"username":"support_admin","full_name":"Support Admin"}'
```

### `PATCH /admins/{id}`

Purpose: Update administrator profile fields or activity status.

Request:

```json
{
  "username": "new_admin",
  "full_name": "New Admin",
  "is_active": true
}
```

Response: Updated admin object.

Example:

```bash
curl -X PATCH http://localhost:8000/admins/1 \
  -H "X-Admin-Token: $OWNER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"is_active":true}'
```

### `DELETE /admins/{id}`

Purpose: Deactivate an administrator.

Request: Path parameter `id`.

Response:

```json
{
  "status": "deactivated"
}
```

Example:

```bash
curl -X DELETE -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/admins/1
```

## Chats

### `GET /chats`

Purpose: List configured Telegram chats.

Request: No body.

Response: Array of chats.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/chats
```

### `POST /chats`

Purpose: Register a Telegram group or channel and its bot settings.

Request:

```json
{
  "telegram_chat_id": -1001234567890,
  "title": "Demo Support Group",
  "bot_username": "support_bot",
  "fallback_admin_id": 1,
  "confidence_threshold": 0.55
}
```

Response: Chat object.

Example:

```bash
curl -X POST http://localhost:8000/chats \
  -H "X-Admin-Token: $OWNER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"telegram_chat_id":-1001234567890,"title":"Demo Support Group","bot_username":"support_bot","fallback_admin_id":1,"confidence_threshold":0.55}'
```

### `PATCH /chats/{id}`

Purpose: Update chat settings, fallback admin, or confidence threshold.

Request:

```json
{
  "title": "Support Group",
  "bot_username": "support_bot",
  "fallback_admin_id": 1,
  "confidence_threshold": 0.85,
  "is_active": true
}
```

Response: Updated chat object.

Example:

```bash
curl -X PATCH http://localhost:8000/chats/1 \
  -H "X-Admin-Token: $OWNER_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"confidence_threshold":0.85}'
```

### `GET /chats/{id}/admins`

Purpose: List active administrators assigned to a chat.

Request: Path parameter `id`.

Response: Array of admin objects.

Example:

```bash
curl -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/chats/1/admins
```

### `POST /chats/{id}/admins/{admin_id}`

Purpose: Assign an existing administrator to a chat. Only assigned chat admins can approve admin replies for that chat.

Request: Path parameters `id` and `admin_id`.

Response: Admin object.

Example:

```bash
curl -X POST -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/chats/1/admins/1
```

### `DELETE /chats/{id}/admins/{admin_id}`

Purpose: Deactivate an administrator assignment for a chat.

Request: Path parameters `id` and `admin_id`.

Response:

```json
{
  "status": "deactivated"
}
```

Example:

```bash
curl -X DELETE -H "X-Admin-Token: $OWNER_API_TOKEN" http://localhost:8000/chats/1/admins/1
```

## Additional lifecycle and operations endpoints

These endpoints use the same `X-Admin-Token` authentication. Interactive request and response
schemas are available in Swagger at `/docs`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health/ready` | Verify that the API can query PostgreSQL |
| `POST` | `/knowledge-items/{id}/restore` | Restore a soft-archived knowledge item |
| `GET` | `/knowledge-items/{id}/phrases` | List independently searchable question phrases |
| `POST` | `/knowledge-items/{id}/phrases` | Add a question phrase |
| `PATCH` | `/knowledge-items/{id}/phrases/{phrase_id}` | Edit and re-embed a phrase |
| `DELETE` | `/knowledge-items/{id}/phrases/{phrase_id}` | Delete a non-primary phrase |
| `GET` | `/knowledge-items/{id}/revisions` | List version snapshots |
| `POST` | `/knowledge-items/{id}/revisions/{revision_id}/restore` | Restore a version snapshot |
| `GET` | `/analytics/false-matches` | Inspect negatively rated automatic matches |
| `PATCH` | `/chats/{id}/admins/{admin_id}/settings` | Change escalation notification settings |
| `POST` | `/operations/backups` | Queue a manual PostgreSQL backup |
| `GET` | `/operations/backups` | List local and off-site backup results |
