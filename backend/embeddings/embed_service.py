"""
Local embedding service using sentence-transformers.

Loads nomic-embed-text and generates 768-dim embeddings entirely on-device.
"""

from __future__ import annotations

import os
import numpy as np
from sentence_transformers import SentenceTransformer

MODEL_NAME = os.environ.get("EMBED_MODEL", "nomic-ai/nomic-embed-text-v1.5")


class EmbedService:
    """Manages embedding model lifecycle and vector generation."""

    def __init__(self, model_name: str = MODEL_NAME):
        self._model_name = model_name
        self._model: SentenceTransformer | None = None

    def load(self) -> None:
        """Load the embedding model. Call once at startup."""
        if self._model is not None:
            return
        self._model = SentenceTransformer(
            self._model_name, trust_remote_code=True
        )
        # Warm up with a dummy embed
        self._model.encode(["warmup"], normalize_embeddings=True)

    def unload(self) -> None:
        self._model = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            self.load()
        return self._model

    @property
    def dimension(self) -> int:
        """Return the embedding dimension (768 for nomic-embed-text)."""
        return self.model.get_sentence_embedding_dimension()

    def embed(self, text: str) -> np.ndarray:
        """Generate a normalized embedding for a single string."""
        prefix = "search_query: " if not text.startswith("search_") else ""
        vec = self.model.encode(
            [prefix + text],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vec[0].astype(np.float32)

    def embed_batch(self, texts: list[str], prefix: str = "search_document: ") -> np.ndarray:
        """Generate normalized embeddings for a batch of strings."""
        prefixed = [prefix + t for t in texts]
        vecs = self.model.encode(
            prefixed,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=64,
        )
        return vecs.astype(np.float32)
