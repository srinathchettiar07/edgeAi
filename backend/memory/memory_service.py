"""Global memory extraction and retrieval for cross-conversation recall."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

import faiss
import numpy as np

from database.queries import (
    add_memory,
    get_all_messages,
    get_memories_by_ids,
    get_memory_embeddings,
    memory_exists,
)
from embeddings.embed_service import EmbedService
from llm_service import LLMService

MEMORY_INDEX_DIR = os.environ.get("MEMORY_INDEX_DIR", os.path.join("memory", "data"))
MEMORY_INDEX_PATH = os.path.join(MEMORY_INDEX_DIR, "global_memory.index")
MEMORY_IDMAP_PATH = os.path.join(MEMORY_INDEX_DIR, "global_memory_id_map.json")
MEMORY_RETRIEVAL_TOP_K = 3
MEMORY_EXTRACTION_WINDOW = 8
MEMORY_MAX_FACTS = 3

EXTRACTION_SYSTEM_PROMPT = (
    "You extract durable long-term memory facts from conversations. "
    "Only keep facts that are likely useful in future conversations, such as user goals, "
    "project details, technical constraints, preferences, and persistent requirements. "
    "Ignore temporary requests, greetings, and assistant-only filler. "
    "Return at most 3 facts, one per line, with no numbering and no extra commentary."
)


@dataclass
class MemoryCandidate:
    content: str
    importance_score: float


class GlobalMemoryService:
    """Stores and retrieves cross-conversation memories using SQLite + FAISS."""

    def __init__(self, llm: LLMService, embed: EmbedService, dimension: int):
        self._llm = llm
        self._embed = embed
        self._dimension = dimension
        self._index: faiss.IndexFlatIP | None = None
        self._id_map: list[int] = []

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self) -> None:
        os.makedirs(MEMORY_INDEX_DIR, exist_ok=True)
        if os.path.exists(MEMORY_INDEX_PATH) and os.path.exists(MEMORY_IDMAP_PATH):
            self._index = faiss.read_index(MEMORY_INDEX_PATH)
            with open(MEMORY_IDMAP_PATH, "r", encoding="utf-8") as handle:
                self._id_map = json.load(handle)
        else:
            self._index = faiss.IndexFlatIP(self._dimension)
            self._id_map = []

    def save(self) -> None:
        os.makedirs(MEMORY_INDEX_DIR, exist_ok=True)
        faiss.write_index(self.index, MEMORY_INDEX_PATH)
        with open(MEMORY_IDMAP_PATH, "w", encoding="utf-8") as handle:
            json.dump(self._id_map, handle)

    @property
    def index(self) -> faiss.IndexFlatIP:
        if self._index is None:
            self.load()
        return self._index

    @property
    def size(self) -> int:
        return self.index.ntotal

    def rebuild_missing_entries(self) -> None:
        """Load memory vectors from SQLite that are missing from the FAISS index."""
        existing_ids = set(self._id_map)
        rows = get_memory_embeddings(exclude_ids=existing_ids)
        if not rows:
            return

        vectors = []
        ids = []
        for row in rows:
            vectors.append(np.frombuffer(row["embedding"], dtype=np.float32))
            ids.append(row["id"])

        batch = np.array(vectors, dtype=np.float32)
        self.index.add(batch)
        self._id_map.extend(ids)
        self.save()

    # ------------------------------------------------------------------
    # Extraction
    # ------------------------------------------------------------------

    def extract_and_store(self, conversation_id: int) -> list[str]:
        """Extract durable facts from a conversation tail and persist them."""
        messages = get_all_messages(conversation_id)
        if not messages:
            return []

        window = messages[-MEMORY_EXTRACTION_WINDOW:]
        dialogue = "\n".join(
            f"{msg['role'].capitalize()}: {msg['content']}" for msg in window
        )

        raw = self._llm.generate(
            dialogue,
            system=EXTRACTION_SYSTEM_PROMPT,
            max_tokens=160,
            temperature=0.2,
        )
        candidates = self._parse_candidates(raw)
        if not candidates:
            return []

        stored = []
        for candidate in candidates:
            if memory_exists(candidate.content):
                continue
            vector = self._embed.embed(candidate.content)
            memory_id = add_memory(
                candidate.content,
                vector.tobytes(),
                candidate.importance_score,
            )
            self.index.add(np.expand_dims(vector, axis=0).astype(np.float32))
            self._id_map.append(memory_id)
            stored.append(candidate.content)

        if stored:
            self.save()
        return stored

    def _parse_candidates(self, raw: str) -> list[MemoryCandidate]:
        candidates: list[MemoryCandidate] = []
        seen: set[str] = set()

        for line in raw.splitlines():
            content = line.strip().lstrip("-*").strip()
            if not content:
                continue
            if len(content) < 12:
                continue
            normalized = content.lower()
            if normalized in seen:
                continue
            seen.add(normalized)
            candidates.append(
                MemoryCandidate(
                    content=content[:300],
                    importance_score=self._score_importance(content),
                )
            )
            if len(candidates) >= MEMORY_MAX_FACTS:
                break

        return candidates

    def _score_importance(self, content: str) -> float:
        lower = content.lower()
        score = 0.55
        keywords = (
            "user",
            "project",
            "building",
            "device",
            "offline",
            "qwen",
            "requirement",
            "preference",
            "goal",
            "constraint",
        )
        for keyword in keywords:
            if keyword in lower:
                score += 0.05
        return min(score, 0.95)

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def retrieve(self, query: str, top_k: int = MEMORY_RETRIEVAL_TOP_K) -> list[dict]:
        """Return the most relevant global memories for a new user message."""
        if self.size == 0:
            return []

        query_vector = self._embed.embed(query)
        search_k = min(max(top_k * 2, top_k), self.size)
        scores, indices = self.index.search(
            np.expand_dims(query_vector, axis=0).astype(np.float32),
            search_k,
        )

        scored_ids: list[tuple[int, float]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self._id_map):
                continue
            scored_ids.append((self._id_map[idx], float(score)))

        memory_ids = [memory_id for memory_id, _ in scored_ids]
        memories = get_memories_by_ids(memory_ids)
        memory_map = {row["id"]: row for row in memories}

        reranked = []
        for memory_id, similarity in scored_ids:
            row = memory_map.get(memory_id)
            if row is None:
                continue
            rank_score = (similarity * 0.8) + (row["importance_score"] * 0.2)
            reranked.append((rank_score, row))

        reranked.sort(key=lambda item: item[0], reverse=True)
        return [row for _score, row in reranked[:top_k]]

    def format_for_prompt(self, query: str, top_k: int = MEMORY_RETRIEVAL_TOP_K) -> str:
        memories = self.retrieve(query, top_k=top_k)
        if not memories:
            return ""
        return "\n".join(f"- {row['content']}" for row in memories)
