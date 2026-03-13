"""
Conversation summarizer for long-term memory.

When a conversation exceeds a message threshold, the older messages
are compressed into a summary using the LLM itself.  The summary
is stored in the conversations table and injected into future prompts.
"""

from __future__ import annotations

from llm_service import LLMService
from database.queries import (
    get_all_messages,
    get_conversation,
    update_conversation_summary,
    message_count,
)

# Summarise when conversation has more than this many messages
SUMMARIZE_THRESHOLD = 12

# How many recent messages to keep out of the summary (they go into
# the "recent messages" slot instead).
RECENT_KEEP = 6

SUMMARIZE_PROMPT = (
    "Summarize the following conversation in 2-3 sentences. "
    "Focus on the main topics discussed and any key facts. "
    "Be concise.\n\n"
)


def maybe_summarize(llm: LLMService, conversation_id: int) -> str | None:
    """
    Check if the conversation needs summarisation.

    Returns the new summary string, or None if no summarisation was needed.
    """
    count = message_count(conversation_id)
    if count < SUMMARIZE_THRESHOLD:
        return None

    conv = get_conversation(conversation_id)
    if conv is None:
        return None

    all_msgs = get_all_messages(conversation_id)
    # Messages to summarise = everything except the most recent RECENT_KEEP
    older = all_msgs[:-RECENT_KEEP] if len(all_msgs) > RECENT_KEEP else []
    if not older:
        return None

    existing_summary = conv.get("summary") or ""

    # Build the text to summarise
    lines = []
    if existing_summary:
        lines.append(f"Previous summary: {existing_summary}")
        lines.append("")
    for msg in older:
        role = msg["role"].capitalize()
        lines.append(f"{role}: {msg['content']}")

    text_block = "\n".join(lines)

    # Use the LLM to generate a summary
    summary = llm.generate(
        SUMMARIZE_PROMPT + text_block,
        system="You are a summarization assistant. Output only the summary, nothing else.",
        max_tokens=150,
        temperature=0.3,
    )

    summary = summary.strip()
    if summary:
        update_conversation_summary(conversation_id, summary)

    return summary
