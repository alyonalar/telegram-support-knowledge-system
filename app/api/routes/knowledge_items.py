from fastapi import APIRouter, HTTPException

from app.api.deps import AdminToken, DbSession, EmbeddingDep
from app.repositories.knowledge import KnowledgeRepository
from app.schemas.knowledge import (
    KnowledgeItemCreate,
    KnowledgeItemRead,
    KnowledgeItemUpdate,
    KnowledgePhraseCreate,
    KnowledgePhraseRead,
    KnowledgeRevisionRead,
)
from app.services.knowledge_service import KnowledgeService

router = APIRouter(prefix="/knowledge-items", tags=["knowledge-items"])


@router.get("", response_model=list[KnowledgeItemRead])
def list_items(
    db: DbSession,
    _: AdminToken,
    chat_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
):
    return KnowledgeRepository(db).list(
        chat_id=chat_id, limit=min(max(limit, 1), 500), offset=max(offset, 0)
    )


@router.post("", response_model=KnowledgeItemRead)
def create_item(payload: KnowledgeItemCreate, db: DbSession, provider: EmbeddingDep, _: AdminToken):
    item = KnowledgeService(db, provider).create_item(**payload.model_dump())
    db.commit()
    return item


@router.get("/{item_id}", response_model=KnowledgeItemRead)
def get_item(item_id: int, db: DbSession, _: AdminToken):
    item = KnowledgeRepository(db).get(item_id)
    if item is None:
        raise HTTPException(404, "knowledge item not found")
    return item


@router.patch("/{item_id}", response_model=KnowledgeItemRead)
def update_item(
    item_id: int, payload: KnowledgeItemUpdate, db: DbSession, provider: EmbeddingDep, _: AdminToken
):
    item = KnowledgeService(db, provider).update_item(
        item_id, **payload.model_dump(exclude_unset=True)
    )
    db.commit()
    return item


@router.delete("/{item_id}")
def delete_item(item_id: int, db: DbSession, provider: EmbeddingDep, _: AdminToken):
    """Backward-compatible safe delete: archive instead of removing data."""
    try:
        item = KnowledgeService(db, provider).archive_item(
            item_id, reason="archived through DELETE endpoint"
        )
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    db.commit()
    return {"status": "archived", "id": item.id}


@router.post("/{item_id}/archive", response_model=KnowledgeItemRead)
def archive_item(item_id: int, db: DbSession, provider: EmbeddingDep, _: AdminToken):
    item = KnowledgeService(db, provider).archive_item(item_id)
    db.commit()
    return item


@router.post("/{item_id}/approve", response_model=KnowledgeItemRead)
def approve_item(item_id: int, db: DbSession, provider: EmbeddingDep, _: AdminToken):
    item = KnowledgeService(db, provider).approve_item(item_id)
    db.commit()
    return item


@router.post("/{item_id}/restore", response_model=KnowledgeItemRead)
def restore_item(item_id: int, db: DbSession, provider: EmbeddingDep, _: AdminToken):
    try:
        item = KnowledgeService(db, provider).restore_item(item_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    db.commit()
    return item


@router.get("/{item_id}/phrases", response_model=list[KnowledgePhraseRead])
def list_phrases(item_id: int, db: DbSession, _: AdminToken):
    if KnowledgeRepository(db).get(item_id) is None:
        raise HTTPException(404, "knowledge item not found")
    return KnowledgeRepository(db).list_phrases(item_id)


@router.post("/{item_id}/phrases", response_model=KnowledgePhraseRead)
def add_phrase(
    item_id: int,
    payload: KnowledgePhraseCreate,
    db: DbSession,
    provider: EmbeddingDep,
    _: AdminToken,
):
    try:
        phrase = KnowledgeService(db, provider).add_phrase(item_id, payload.text)
    except ValueError as exc:
        status_code = 409 if "exists" in str(exc) else 404
        raise HTTPException(status_code, str(exc)) from exc
    db.commit()
    return phrase


@router.patch("/{item_id}/phrases/{phrase_id}", response_model=KnowledgePhraseRead)
def update_phrase(
    item_id: int,
    phrase_id: int,
    payload: KnowledgePhraseCreate,
    db: DbSession,
    provider: EmbeddingDep,
    _: AdminToken,
):
    try:
        phrase = KnowledgeService(db, provider).update_phrase(item_id, phrase_id, payload.text)
    except ValueError as exc:
        raise HTTPException(409 if "exists" in str(exc) else 404, str(exc)) from exc
    db.commit()
    return phrase


@router.delete("/{item_id}/phrases/{phrase_id}")
def delete_phrase(
    item_id: int,
    phrase_id: int,
    db: DbSession,
    provider: EmbeddingDep,
    _: AdminToken,
):
    try:
        KnowledgeService(db, provider).delete_phrase(item_id, phrase_id)
    except ValueError as exc:
        status_code = 409 if "cannot" in str(exc) else 404
        raise HTTPException(status_code, str(exc)) from exc
    db.commit()
    return {"status": "deleted"}


@router.get("/{item_id}/revisions", response_model=list[KnowledgeRevisionRead])
def list_revisions(item_id: int, db: DbSession, _: AdminToken):
    if KnowledgeRepository(db).get(item_id) is None:
        raise HTTPException(404, "knowledge item not found")
    return KnowledgeRepository(db).list_revisions(item_id)


@router.post("/{item_id}/revisions/{revision_id}/restore", response_model=KnowledgeItemRead)
def restore_revision(
    item_id: int,
    revision_id: int,
    db: DbSession,
    provider: EmbeddingDep,
    _: AdminToken,
):
    try:
        item = KnowledgeService(db, provider).restore_revision(item_id, revision_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    db.commit()
    return item
