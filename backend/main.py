import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from llm_service import LLMConfig, LLMService
from database.db import init_db
from database.queries import get_messages_for_embedding
from embeddings.embed_service import EmbedService
from memory.memory_service import GlobalMemoryService
from vectorstore.faiss_index import FaissIndex
from routes.chat import router as chat_router
from routes.sync import router as sync_router


MODEL_PATH = os.environ.get(
    "MODEL_PATH",
    os.path.join("models", "qwen2.5-1.5b-instruct-q4_k_m.gguf"),
)


def _reindex_existing_messages(embed_svc: EmbedService, faiss_idx: FaissIndex) -> None:
    """Embed any messages not yet in the FAISS index."""
    existing_ids = set(faiss_idx._id_map)
    messages = get_messages_for_embedding(exclude_ids=existing_ids)
    if not messages:
        print(f"Vector index up to date ({faiss_idx.size} vectors).")
        return

    print(f"Indexing {len(messages)} new messages...")
    ids = [m["id"] for m in messages]
    texts = [m["content"] for m in messages]
    vectors = embed_svc.embed_batch(texts)
    faiss_idx.add_batch(ids, vectors)
    faiss_idx.save()
    print(f"Vector index now contains {faiss_idx.size} vectors.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB, embedding model, FAISS index, and LLM at startup."""
    # 1. Database
    init_db()
    print("Database initialized.")

    # 2. Embedding model
    embed_svc = EmbedService()
    print("Loading embedding model...")
    embed_svc.load()
    print(f"Embedding model loaded (dim={embed_svc.dimension}).")
    app.state.embed = embed_svc

    # 3. FAISS index
    faiss_idx = FaissIndex(dimension=embed_svc.dimension)
    faiss_idx.load()
    app.state.faiss = faiss_idx
    _reindex_existing_messages(embed_svc, faiss_idx)
    print("FAISS index ready.")

    # 4. LLM
    config = LLMConfig(model_path=MODEL_PATH)
    service = LLMService(config=config)
    print(f"Loading LLM: {MODEL_PATH}")
    service.load()
    print("LLM loaded.")
    app.state.llm = service

    # 5. Global memory index
    memory_svc = GlobalMemoryService(
        llm=service,
        embed=embed_svc,
        dimension=embed_svc.dimension,
    )
    memory_svc.load()
    memory_svc.rebuild_missing_entries()
    app.state.memory = memory_svc
    print(f"Global memory ready ({memory_svc.size} memories).")

    yield

    service.unload()
    print("LLM unloaded.")


app = FastAPI(
    title="Edge AI Local LLM",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(sync_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
