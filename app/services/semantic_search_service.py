import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pgvector.sqlalchemy import Vector
from sqlalchemy import cast, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.embeddings.base import EmbeddingProvider
from app.models.knowledge import KnowledgeItem, KnowledgePhrase, KnowledgeStatus
from app.services.text import normalize_question


@dataclass(frozen=True)
class SearchResult:
    item: KnowledgeItem
    score: float
    phrase: KnowledgePhrase | None = None


@dataclass(frozen=True)
class SearchOutcome:
    result: SearchResult | None
    query_embedding: list[float]
    nearest: SearchResult | None


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if left is None or right is None:
        return 0.0
    left_values = list(left)
    right_values = list(right)
    if not left_values or not right_values:
        return 0.0
    size = min(len(left_values), len(right_values))
    dot = sum(left_values[i] * right_values[i] for i in range(size))
    left_norm = math.sqrt(sum(value * value for value in left_values[:size]))
    right_norm = math.sqrt(sum(value * value for value in right_values[:size]))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


class SemanticSearchService:
    def __init__(self, db: Session, embedding_provider: EmbeddingProvider) -> None:
        self.db = db
        self.embedding_provider = embedding_provider

    def search(self, chat_id: int, question: str, threshold: float) -> SearchOutcome:
        normalized = normalize_question(question)
        query_embedding = self.embedding_provider.embed(normalized)
        if self.db.get_bind().dialect.name == "postgresql":
            distance = cast(
                KnowledgePhrase.embedding, Vector(settings.embedding_dimensions)
            ).cosine_distance(query_embedding)
            row = (
                self.db.query(KnowledgePhrase, KnowledgeItem, distance.label("distance"))
                .join(KnowledgeItem, KnowledgeItem.id == KnowledgePhrase.knowledge_item_id)
                .filter(
                    KnowledgeItem.chat_id == chat_id,
                    KnowledgeItem.status == KnowledgeStatus.APPROVED.value,
                )
                .order_by(distance)
                .limit(1)
                .first()
            )
            nearest = None
            if row:
                phrase, item, raw_distance = row
                nearest = SearchResult(
                    item=item,
                    phrase=phrase,
                    score=max(-1.0, min(1.0, 1.0 - float(raw_distance))),
                )
        else:
            phrases = (
                self.db.query(KnowledgePhrase)
                .join(KnowledgeItem, KnowledgeItem.id == KnowledgePhrase.knowledge_item_id)
                .filter(
                    KnowledgeItem.chat_id == chat_id,
                    KnowledgeItem.status == KnowledgeStatus.APPROVED.value,
                )
                .all()
            )
            nearest = None
            for phrase in phrases:
                score = cosine_similarity(query_embedding, phrase.embedding)
                if nearest is None or score > nearest.score:
                    nearest = SearchResult(item=phrase.item, phrase=phrase, score=score)
        result = nearest if nearest and nearest.score >= threshold else None
        return SearchOutcome(result=result, query_embedding=query_embedding, nearest=nearest)

    def find_best(self, chat_id: int, question: str, threshold: float) -> SearchResult | None:
        return self.search(chat_id, question, threshold).result

    def find_similar_unresolved_event(
        self,
        chat_id: int,
        query_embedding: list[float],
        threshold: float,
        cooldown_seconds: int,
        exclude_event_id: int,
    ):  # type: ignore[no-untyped-def]
        from app.models.knowledge import QuestionEvent

        if self.db.get_bind().dialect.name == "postgresql":
            # Serialize the decision per chat so simultaneous questions produce one mention.
            self.db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": chat_id})

        filters = (
            QuestionEvent.chat_id == chat_id,
            QuestionEvent.id != exclude_event_id,
            QuestionEvent.status == "escalated",
            QuestionEvent.resolved_at.is_(None),
            QuestionEvent.admin_notified.is_(True),
            QuestionEvent.query_embedding.is_not(None),
            QuestionEvent.created_at >= datetime.now(UTC) - timedelta(seconds=cooldown_seconds),
        )
        if self.db.get_bind().dialect.name == "postgresql":
            distance = cast(
                QuestionEvent.query_embedding, Vector(settings.embedding_dimensions)
            ).cosine_distance(query_embedding)
            row = (
                self.db.query(QuestionEvent, distance.label("distance"))
                .filter(*filters)
                .order_by(distance)
                .first()
            )
            if row and 1.0 - float(row[1]) >= threshold:
                return row[0]
            return None
        candidates = (
            self.db.query(QuestionEvent)
            .filter(*filters)
            .order_by(QuestionEvent.id.desc())
            .limit(100)
            .all()
        )
        best = None
        best_score = threshold
        for event in candidates:
            score = cosine_similarity(query_embedding, event.query_embedding)
            if score >= best_score:
                best = event
                best_score = score
        return best
