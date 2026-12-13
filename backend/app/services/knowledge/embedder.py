"""Local sentence-transformers embedding wrapper, deterministic test fallback, and re-indexing."""

import asyncio
import hashlib
import math
import re
import uuid
from functools import lru_cache
from typing import Any, Callable, Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ValidationError
from app.core.logging import get_logger
from app.models.knowledge import DocumentChunk, Source

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

SUPPORTED_EMBEDDING_MODELS: dict[str, dict[str, Any]] = {
    "BAAI/bge-small-en-v1.5": {
        "dimension": 384,
        "query_prefix": "Represent this sentence for searching relevant passages: ",
        "normalize": True,
    },
    "sentence-transformers/all-MiniLM-L6-v2": {
        "dimension": 384,
        "query_prefix": "",
        "normalize": True,
    },
    "text-embedding-004": {
        "dimension": 384,
        "query_prefix": "",
        "normalize": True,
    },
    "gemini-embedding-001": {
        "dimension": 384,
        "query_prefix": "",
        "normalize": True,
    },
}


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        # Return deterministic unit vector along axis 0 if all zeros
        out = [0.0] * len(vec)
        if out:
            out[0] = 1.0
        return out
    return [v / norm for v in vec]


def _deterministic_embed(text: str, dimension: int) -> list[float]:
    """Generate a deterministic L2-normalized embedding preserving lexical overlap for offline tests."""
    vec = [0.0] * dimension
    lowered = (text or "").lower().strip()
    tokens = _TOKEN_RE.findall(lowered)

    if not tokens:
        digest = hashlib.sha256(lowered.encode("utf-8")).digest()
        for i in range(dimension):
            byte_val = digest[i % len(digest)]
            vec[i] = (byte_val / 127.5) - 1.0
        return _l2_normalize(vec)

    # Feature-hash unigrams and bigrams so semantically/lexically related passages score higher
    features: list[str] = list(tokens)
    features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))

    for feat in features:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dimension
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.5 if "_" in feat else 1.0
        vec[idx] += sign * weight

    return _l2_normalize(vec)


class LocalEmbedder:
    """Wrapper around sentence-transformers with model checks and offline deterministic mode."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        *,
        provider: Optional[str] = None,
        batch_size: Optional[int] = None,
        dimension: Optional[int] = None,
        deterministic: bool = False,
        model_loader: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self.provider = (provider or settings.EMBEDDING_PROVIDER or "local").strip().lower()
        default_model = (
            settings.GEMINI_EMBEDDING_MODEL
            if self.provider == "gemini"
            else settings.EMBEDDING_MODEL
        )
        self.model_name = model_name or default_model
        self.batch_size = max(1, batch_size or settings.EMBEDDING_BATCH_SIZE)
        self.deterministic = deterministic
        self._model_loader = model_loader
        self._model_instance: Optional[Any] = None
        self._gemini_client: Optional[Any] = None

        spec = SUPPORTED_EMBEDDING_MODELS.get(self.model_name)
        expected_dim = spec["dimension"] if spec else settings.EMBEDDING_DIMENSION
        self.dimension = dimension or expected_dim
        if self.dimension != settings.EMBEDDING_DIMENSION:
            raise ValidationError(
                f"Embedding dimension {self.dimension} does not match configured schema vector({settings.EMBEDDING_DIMENSION})"
            )
        self.query_prefix: str = spec["query_prefix"] if spec else ""
        self.normalize: bool = bool(spec["normalize"]) if spec else True

    def get_model_metadata(self) -> dict[str, Any]:
        """Return model compatibility and runtime configuration metadata."""
        return {
            "model_name": self.model_name,
            "dimension": self.dimension,
            "batch_size": self.batch_size,
            "supported": self.model_name in SUPPORTED_EMBEDDING_MODELS,
            "deterministic": self.deterministic,
            "loaded": self._model_instance is not None,
        }

    def validate_vector(self, vector: Sequence[float]) -> list[float]:
        """Ensure vector matches the configured pgvector dimension."""
        if len(vector) != self.dimension:
            raise ValidationError(
                f"Expected {self.dimension}-dim embedding from '{self.model_name}', got {len(vector)}"
            )
        return [float(x) for x in vector]

    def _get_or_load_model(self) -> Any:
        if self._model_instance is None:
            if self._model_loader is not None:
                self._model_instance = self._model_loader(self.model_name)
            else:
                from sentence_transformers import SentenceTransformer

                self._model_instance = SentenceTransformer(self.model_name)

            # Verify model's reported dimension when exposed by SentenceTransformer
            dim_getter = getattr(self._model_instance, "get_sentence_embedding_dimension", None)
            if callable(dim_getter):
                reported_dim = dim_getter()
                if reported_dim is not None and int(reported_dim) != self.dimension:
                    raise ValidationError(
                        f"Loaded model '{self.model_name}' produces {reported_dim}-dim vectors, expected {self.dimension}"
                    )
        return self._model_instance

    def _embed_with_gemini(
        self, texts: Sequence[str], *, task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        if not settings.GEMINI_API_KEY:
            raise ValidationError(
                "GEMINI_API_KEY must be set when EMBEDDING_PROVIDER=gemini"
            )
        if self._gemini_client is None:
            from google import genai

            self._gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)

        all_vectors: list[list[float]] = []
        items = list(texts)
        for start in range(0, len(items), self.batch_size):
            batch = items[start : start + self.batch_size]
            resp = self._gemini_client.models.embed_content(
                model=self.model_name,
                contents=batch,
                config={
                    "output_dimensionality": self.dimension,
                    "task_type": task_type,
                },
            )
            embeddings = getattr(resp, "embeddings", None) or []
            for emb in embeddings:
                vec = list(getattr(emb, "values", []) or [])
                validated = self.validate_vector(vec)
                if self.normalize:
                    validated = _l2_normalize(validated)
                all_vectors.append(validated)
        return all_vectors

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate normalized embeddings for a sequence of document texts in batches."""
        items = list(texts)
        if not items:
            return []

        if self.deterministic:
            return [_deterministic_embed(t, self.dimension) for t in items]

        if self.provider == "gemini":
            return self._embed_with_gemini(items, task_type="RETRIEVAL_DOCUMENT")

        model = self._get_or_load_model()
        all_vectors: list[list[float]] = []

        for start in range(0, len(items), self.batch_size):
            batch = items[start : start + self.batch_size]
            encoded = model.encode(
                batch,
                batch_size=self.batch_size,
                normalize_embeddings=self.normalize,
                show_progress_bar=False,
            )
            if hasattr(encoded, "tolist"):
                encoded_list = encoded.tolist()
            else:
                encoded_list = [list(row) for row in encoded]

            for vec in encoded_list:
                validated = self.validate_vector(vec)
                if self.normalize:
                    validated = _l2_normalize(validated)
                all_vectors.append(validated)

        return all_vectors

    def embed_query(self, query: str) -> list[float]:
        """Generate a normalized embedding for a search query (applying model prefix if configured)."""
        if self.provider == "gemini" and not self.deterministic:
            vectors = self._embed_with_gemini([query], task_type="RETRIEVAL_QUERY")
            return vectors[0] if vectors else [0.0] * self.dimension
        prefixed = f"{self.query_prefix}{query}" if (self.query_prefix and not self.deterministic) else query
        vectors = self.embed_texts([prefixed])
        return vectors[0] if vectors else [0.0] * self.dimension

    async def aembed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Async wrapper running batch embedding off the event loop."""
        return await asyncio.to_thread(self.embed_texts, texts)

    async def aembed_query(self, query: str) -> list[float]:
        """Async wrapper running query embedding off the event loop."""
        return await asyncio.to_thread(self.embed_query, query)


@lru_cache(maxsize=4)
def get_embedder(
    model_name: Optional[str] = None,
    *,
    deterministic: Optional[bool] = None,
) -> LocalEmbedder:
    """Return a cached LocalEmbedder instance for the active or specified model."""
    use_deterministic = (
        settings.EMBEDDING_OFFLINE_DETERMINISTIC if deterministic is None else deterministic
    )
    return LocalEmbedder(model_name=model_name, deterministic=use_deterministic)


async def reindex_chunks(
    db: AsyncSession,
    *,
    embedder: Optional[LocalEmbedder] = None,
    source_id: Optional[uuid.UUID] = None,
    collection_id: Optional[uuid.UUID] = None,
    force: bool = False,
    batch_size: int = 64,
) -> dict[str, Any]:
    """Re-embed DocumentChunk rows when embedding model changes or when forced."""
    active_embedder = embedder or get_embedder()

    stmt = select(DocumentChunk).join(Source, DocumentChunk.source_id == Source.id)
    if source_id is not None:
        stmt = stmt.where(DocumentChunk.source_id == source_id)
    if collection_id is not None:
        stmt = stmt.where(Source.collection_id == collection_id)
    stmt = stmt.order_by(DocumentChunk.source_id, DocumentChunk.chunk_index)

    result = await db.execute(stmt)
    chunks = list(result.scalars().all())

    to_update: list[DocumentChunk] = []
    skipped = 0
    for chunk in chunks:
        needs_update = (
            force
            or chunk.embedding is None
            or chunk.embedding_model != active_embedder.model_name
        )
        if needs_update:
            to_update.append(chunk)
        else:
            skipped += 1

    updated_sources: set[uuid.UUID] = set()
    for start in range(0, len(to_update), max(1, batch_size)):
        batch = to_update[start : start + max(1, batch_size)]
        vectors = await active_embedder.aembed_texts([c.content for c in batch])
        for chunk, vec in zip(batch, vectors):
            chunk.embedding = vec
            chunk.embedding_model = active_embedder.model_name
            chunk.search_tsv = func.to_tsvector("english", chunk.content)
            updated_sources.add(chunk.source_id)

    if to_update:
        await db.commit()

    return {
        "model": active_embedder.model_name,
        "dimension": active_embedder.dimension,
        "total_inspected": len(chunks),
        "reindexed_chunks": len(to_update),
        "skipped_chunks": skipped,
        "sources_updated": len(updated_sources),
    }
