from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.integrations.embeddings import get_embedding_provider
from app.integrations.embeddings.base import EmbeddingProvider

DbSession = Annotated[Session, Depends(get_db)]


def require_admin_token(x_admin_token: Annotated[str | None, Header()] = None) -> None:
    expected = settings.owner_api_token or settings.admin_secret_token
    if not expected or expected == "change-me" or x_admin_token != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid admin token")


def embedding_provider() -> EmbeddingProvider:
    return get_embedding_provider()


EmbeddingDep = Annotated[EmbeddingProvider, Depends(embedding_provider)]
AdminToken = Annotated[None, Depends(require_admin_token)]
