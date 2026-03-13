"""
Context window manager for the 2048-token LLM.

Assembles the final prompt from five memory tiers:
  1. System prompt
    2. Global memory          (cross-conversation memory)
    3. Conversation summary   (long-term memory)
    4. Retrieved context      (semantic memory / FAISS)
    5. Recent messages        (short-term memory)
    6. Current user message

Each tier has a token budget.  The builder fills tiers in priority
order and trims content that would exceed the context window.
"""

from __future__ import annotations

from llm_service import LLMService, build_history_block

# --- Token budget allocation (out of 2048) ----------------------
MAX_CONTEXT = 2048
GENERATION_RESERVE = 150       # headroom for the model's reply
SYSTEM_BUDGET = 80             # system prompt
GLOBAL_MEMORY_BUDGET = 220     # cross-conversation memory
SUMMARY_BUDGET = 200           # conversation summary
RETRIEVAL_BUDGET = 300         # FAISS-retrieved messages
# The rest goes to recent history + user message
# ----------------------------------------------------------------


def build_prompt(
    llm: LLMService,
    *,
    system: str,
    user_message: str,
    global_memory: str = "",
    summary: str = "",
    retrieved: str = "",
    recent_messages: list[dict] | None = None,
) -> str:
    """
    Assemble a prompt that fits within MAX_CONTEXT tokens.

    Returns the fully-formatted ChatML string ready for inference.
    """
    recent_messages = recent_messages or []

    # --- 1. Fixed costs: system prompt + user message + generation ---
    system_block = f"<|im_start|>system\n{system}<|im_end|>\n"
    user_block = f"<|im_start|>user\n{user_message}<|im_end|>\n<|im_start|>assistant\n"

    fixed_tokens = (
        llm.count_tokens(system_block)
        + llm.count_tokens(user_block)
        + GENERATION_RESERVE
    )

    remaining = MAX_CONTEXT - fixed_tokens

    # --- 2. Global memory (cross-conversation) ---
    global_memory_block = ""
    if global_memory:
        candidate = f"<|im_start|>system\nGlobal memory:\n{global_memory}<|im_end|>\n"
        t = llm.count_tokens(candidate)
        if t <= min(GLOBAL_MEMORY_BUDGET, remaining):
            global_memory_block = candidate
            remaining -= t

    # --- 3. Conversation summary (long-term memory) ---
    summary_block = ""
    if summary:
        candidate = f"<|im_start|>system\nConversation summary:\n{summary}<|im_end|>\n"
        t = llm.count_tokens(candidate)
        if t <= min(SUMMARY_BUDGET, remaining):
            summary_block = candidate
            remaining -= t

    # --- 4. Retrieved semantic context ---
    retrieved_block = ""
    if retrieved:
        candidate = f"<|im_start|>system\nRelevant past messages:\n{retrieved}<|im_end|>\n"
        t = llm.count_tokens(candidate)
        if t <= min(RETRIEVAL_BUDGET, remaining):
            retrieved_block = candidate
            remaining -= t
        else:
            # Trim to fit: take lines until budget is hit
            lines = retrieved.split("\n")
            trimmed = []
            for line in lines:
                test = f"<|im_start|>system\nRelevant past messages:\n" + "\n".join(trimmed + [line]) + "<|im_end|>\n"
                if llm.count_tokens(test) <= min(RETRIEVAL_BUDGET, remaining):
                    trimmed.append(line)
                else:
                    break
            if trimmed:
                retrieved_block = f"<|im_start|>system\nRelevant past messages:\n" + "\n".join(trimmed) + "<|im_end|>\n"
                remaining -= llm.count_tokens(retrieved_block)

    # --- 5. Recent messages (short-term memory) ---
    # Walk backwards from most recent, fitting as many turns as possible
    history_block = ""
    if recent_messages:
        included = []
        for msg in reversed(recent_messages):
            turn = f"<|im_start|>{msg['role']}\n{msg['content']}<|im_end|>\n"
            t = llm.count_tokens(turn)
            if t <= remaining:
                included.insert(0, msg)
                remaining -= t
            else:
                break
        history_block = build_history_block(included)

    # --- 6. Assemble final prompt ---
    prompt = (
        system_block
        + global_memory_block
        + summary_block
        + retrieved_block
        + history_block
        + user_block
    )
    return prompt


def count_conversation_tokens(llm: LLMService, messages: list[dict]) -> int:
    """Count total tokens across a list of messages."""
    total = 0
    for msg in messages:
        turn = f"<|im_start|>{msg['role']}\n{msg['content']}<|im_end|>\n"
        total += llm.count_tokens(turn)
    return total
