"""Configurable embeddings for policy indexing and retrieval."""

import hashlib
import math
import re
from typing import Protocol

from finguard.config import Settings, get_settings
from openai import OpenAI


class EmbeddingProvider(Protocol):
    name: str
    model: str

    def embed(self, text: str) -> list[float]: ...

    def embed_many(self, texts: list[str]) -> list[list[float]]: ...


class EmbeddingError(RuntimeError):
    pass


class MockEmbeddingProvider:
    name = "mock"

    def __init__(self, model: str, dimensions: int = 1536) -> None:
        self.model = model
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in re.findall(r"[\w.-]+", text.casefold()):
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += 1.0 if digest[4] & 1 else -1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]


class OpenAIEmbeddingProvider:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise EmbeddingError("OPENAI_API_KEY is required for OpenAI embeddings")
        self.client = OpenAI(api_key=settings.openai_api_key, timeout=20, max_retries=1)
        self.model = settings.embedding_model
        self.dimensions = settings.embedding_dimensions

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        try:
            result = self.client.embeddings.create(model=self.model, input=texts)
        except Exception as exc:
            raise EmbeddingError("Embedding provider request failed") from exc
        vectors = [item.embedding for item in sorted(result.data, key=lambda item: item.index)]
        if len(vectors) != len(texts) or any(len(vector) != self.dimensions for vector in vectors):
            raise EmbeddingError("Embedding provider returned an unexpected vector size")
        return vectors


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    current = settings or get_settings()
    if current.embedding_provider == "openai":
        return OpenAIEmbeddingProvider(current)
    return MockEmbeddingProvider(current.embedding_model, current.embedding_dimensions)
