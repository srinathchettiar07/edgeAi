import json
import logging

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from schemas.chat_schema import ChatRequest
from database.queries import (
    create_conversation,
    get_conversation,
    get_recent_messages,
    add_message,
    update_conversation_title,
    get_messages_by_ids,
    list_memories,
)
from memory.context_builder import build_prompt
from memory.summarizer import maybe_summarize

router = APIRouter()
logger = logging.getLogger(__name__)

RETRIEVAL_TOP_K = 5


def _retrieve_context(request: Request, query: str, exclude_msg_ids: set[int]) -> str:
    """Embed the query, search FAISS, fetch matching messages, format as text."""
    embed_svc = getattr(request.app.state, "embed", None)
    faiss_idx = getattr(request.app.state, "faiss", None)
    if embed_svc is None or faiss_idx is None or faiss_idx.size == 0:
        return ""

    query_vec = embed_svc.embed(query)
    results = faiss_idx.search(query_vec, top_k=RETRIEVAL_TOP_K, exclude_ids=exclude_msg_ids)
    if not results:
        logger.debug("Semantic retrieval: results=0")
        return ""

    msg_ids = [mid for mid, _score in results]
    messages = get_messages_by_ids(msg_ids)

    lines = []
    for msg in messages:
        role = msg["role"].capitalize()
        lines.append(f"{role}: {msg['content']}")
    logger.debug("Semantic retrieval: results=%d returned_messages=%d", len(results), len(messages))
    return "\n".join(lines)


def _index_message(request: Request, message_id: int, content: str) -> None:
    """Embed a message and add it to the FAISS index (non-blocking best-effort)."""
    embed_svc = getattr(request.app.state, "embed", None)
    faiss_idx = getattr(request.app.state, "faiss", None)
    if embed_svc is None or faiss_idx is None:
        return
    vec = embed_svc.embed(content)
    faiss_idx.add(message_id, vec)
    faiss_idx.save()


@router.post("/chat")
async def chat(body: ChatRequest, request: Request):
    """Send a prompt to the local LLM with context-managed memory."""
    service = request.app.state.llm
    memory_svc = getattr(request.app.state, "memory", None)

    # --- resolve or create conversation ---
    if body.conversation_id is not None:
        conv = get_conversation(body.conversation_id)
        if conv is None:
            return {"error": "Conversation not found"}, 404
        conv_id = body.conversation_id
    else:
        conv_id = create_conversation(title=body.message[:50])

    # --- store user message ---
    user_msg_id = add_message(conv_id, "user", body.message)

    # --- embed and index the user message ---
    _index_message(request, user_msg_id, body.message)

    # --- gather memory components ---
    recent = get_recent_messages(conv_id, limit=5)
    history_msgs = (recent[:-1] if recent else [])[-4:]       # last 4 messages before current user message
    recent_ids = {m["id"] for m in recent}
    global_memory_text = memory_svc.format_for_prompt(body.message) if memory_svc else ""
    retrieved_text = _retrieve_context(request, body.message, exclude_msg_ids=recent_ids)

    memory_items_count = len([line for line in global_memory_text.splitlines() if line.strip()]) if global_memory_text else 0
    retrieval_lines_count = len([line for line in retrieved_text.splitlines() if line.strip()]) if retrieved_text else 0
    logger.debug(
        "Context inputs: recent_messages=%d memory_items=%d retrieval_lines=%d",
        len(history_msgs),
        memory_items_count,
        retrieval_lines_count,
    )

    conv = get_conversation(conv_id)
    summary = (conv or {}).get("summary") or ""

    # --- build token-managed prompt ---
    prompt = build_prompt(
        service,
        system=body.system,
        user_message=body.message,
        global_memory=global_memory_text,
        summary=summary,
        retrieved=retrieved_text,
        recent_messages=history_msgs,
    )

    if body.stream:
        return StreamingResponse(
            _token_stream(service, body, conv_id, prompt, request),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    # Non-streaming
    text = service.generate_raw(
        prompt,
        max_tokens=body.max_tokens,
        temperature=body.temperature,
    )
    asst_msg_id = add_message(conv_id, "assistant", text)
    _index_message(request, asst_msg_id, text)
    _maybe_update_title(conv_id)
    maybe_summarize(service, conv_id)
    if memory_svc is not None:
        memory_svc.extract_and_store(conv_id)
    return {"conversation_id": conv_id, "response": text}


async def _token_stream(
    service, body: ChatRequest, conv_id: int,
    prompt: str, request: Request,
):
    """Yield SSE events for each token, then persist the full response."""
    full_response = []

    for token in service.stream_raw(
        prompt,
        max_tokens=body.max_tokens,
        temperature=body.temperature,
    ):
        full_response.append(token)
        payload = json.dumps({"token": token, "conversation_id": conv_id})
        yield f"data: {payload}\n\n"

    # persist assistant response after streaming completes
    assistant_text = "".join(full_response).strip()
    if assistant_text:
        asst_msg_id = add_message(conv_id, "assistant", assistant_text)
        _index_message(request, asst_msg_id, assistant_text)
    _maybe_update_title(conv_id)
    maybe_summarize(service, conv_id)
    memory_svc = getattr(request.app.state, "memory", None)
    if memory_svc is not None:
        memory_svc.extract_and_store(conv_id)

    yield "data: [DONE]\n\n"


def _maybe_update_title(conv_id: int) -> None:
    """Set conversation title to the first user message if still default."""
    conv = get_conversation(conv_id)
    if conv and conv["title"] == "New Chat":
        msgs = get_recent_messages(conv_id, limit=1)
        if msgs:
            update_conversation_title(conv_id, msgs[0]["content"][:50])


# ------------------------------------------------------------------
# Conversation management endpoints
# ------------------------------------------------------------------

@router.get("/conversations")
async def list_all_conversations():
    from database.queries import list_conversations
    return list_conversations()


@router.get("/conversations/{conversation_id}/messages")
async def get_messages(conversation_id: int):
    from database.queries import get_all_messages
    msgs = get_all_messages(conversation_id)
    if not msgs:
        return {"error": "No messages found"}, 404
    return msgs


@router.get("/memory")
async def get_memory_entries(limit: int = 50):
    """Inspect the stored global memory entries."""
    rows = list_memories()
    return rows[: max(1, min(limit, 200))]


@router.get("/memory/search")
async def search_memory(query: str, request: Request, top_k: int = 3):
    """Inspect which global memories would be retrieved for a query."""
    memory_svc = getattr(request.app.state, "memory", None)
    if memory_svc is None:
        return {"query": query, "matches": []}
    matches = memory_svc.retrieve(query, top_k=max(1, min(top_k, 10)))
    return {"query": query, "matches": matches}
