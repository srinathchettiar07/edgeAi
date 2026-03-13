"""
FAISS vector index for semantic retrieval of past messages.

Persists the index and ID mapping to disk. Loads on startup,
updates incrementally as new messages are embedded.
"""

from __future__ import annotations

import os
import json

import faiss
import numpy as np

INDEX_DIR = os.environ.get("INDEX_DIR", os.path.join("vectorstore", "data"))
INDEX_PATH = os.path.join(INDEX_DIR, "messages.index")
IDMAP_PATH = os.path.join(INDEX_DIR, "id_map.json")


class FaissIndex:
    """Manages a FAISS flat-IP index with a mapping from vector position → message ID."""

    def __init__(self, dimension: int = 768):
        self._dimension = dimension
        self._index: faiss.IndexFlatIP | None = None
        # position in FAISS → SQLite message id
        self._id_map: list[int] = []

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load index from disk, or create a new empty one."""
        os.makedirs(INDEX_DIR, exist_ok=True)
        if os.path.exists(INDEX_PATH) and os.path.exists(IDMAP_PATH):
            self._index = faiss.read_index(INDEX_PATH)
            with open(IDMAP_PATH, "r") as f:
                self._id_map = json.load(f)
        else:
            self._index = faiss.IndexFlatIP(self._dimension)
            self._id_map = []

    def save(self) -> None:
        """Persist index and ID map to disk."""
        os.makedirs(INDEX_DIR, exist_ok=True)
        faiss.write_index(self._index, INDEX_PATH)
        with open(IDMAP_PATH, "w") as f:
            json.dump(self._id_map, f)

    @property
    def index(self) -> faiss.IndexFlatIP:
        if self._index is None:
            self.load()
        return self._index

    @property
    def size(self) -> int:
        return self.index.ntotal

    # ------------------------------------------------------------------
    # Insert
    # ------------------------------------------------------------------

    def add(self, message_id: int, vector: np.ndarray) -> None:
        """Add a single vector and map it to a message ID."""
        if message_id in self._id_map:
            return  # already indexed
        vec = np.expand_dims(vector, axis=0).astype(np.float32)
        self.index.add(vec)
        self._id_map.append(message_id)

    def add_batch(self, message_ids: list[int], vectors: np.ndarray) -> None:
        """Add multiple vectors at once."""
        new_ids = []
        new_vecs = []
        existing = set(self._id_map)
        for mid, vec in zip(message_ids, vectors):
            if mid not in existing:
                new_ids.append(mid)
                new_vecs.append(vec)
        if not new_ids:
            return
        batch = np.array(new_vecs, dtype=np.float32)
        self.index.add(batch)
        self._id_map.extend(new_ids)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 5,
        exclude_ids: set[int] | None = None,
    ) -> list[tuple[int, float]]:
        """
        Return up to top_k (message_id, score) pairs, most similar first.
        Optionally exclude specific message IDs from results.
        """
        if self.index.ntotal == 0:
            return []

        # Search more than top_k to account for exclusions
        search_k = min(top_k + len(exclude_ids or []) + 5, self.index.ntotal)
        vec = np.expand_dims(query_vector, axis=0).astype(np.float32)
        scores, indices = self.index.search(vec, search_k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self._id_map):
                continue
            msg_id = self._id_map[idx]
            if exclude_ids and msg_id in exclude_ids:
                continue
            results.append((msg_id, float(score)))
            if len(results) >= top_k:
                break
        return results
