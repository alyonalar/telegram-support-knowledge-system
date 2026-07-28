from app.core.config import settings
from app.integrations.embeddings.base import EmbeddingProvider
from app.integrations.embeddings.fake_provider import FakeEmbeddingProvider
from app.integrations.embeddings.openai_provider import OpenAIEmbeddingProvider


def get_embedding_provider() -> EmbeddingProvider:
    if settings.embedding_provider.lower() == "openai":
        return OpenAIEmbeddingProvider()
    return FakeEmbeddingProvider(dimensions=settings.embedding_dimensions)
