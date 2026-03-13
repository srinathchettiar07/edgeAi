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

import logging

from llm_service import LLMService, build_history_block

logger = logging.getLogger(__name__)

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

    # Keep only the mandatory recent context window (last 2 turns = 4 messages).
    mandatory_recent = recent_messages[-4:]

    # --- 1. Mandatory blocks: system + recent turns + user + generation reserve ---
    system_block = f"<|im_start|>system\n{system}<|im_end|>\n"
    user_block = f"<|im_start|>user\n{user_message}<|im_end|>\n<|im_start|>assistant\n"
    history_block = build_history_block(mandatory_recent)

    mandatory_tokens = (
        llm.count_tokens(system_block)
        + llm.count_tokens(history_block)
        + llm.count_tokens(user_block)
        + GENERATION_RESERVE
    )

    remaining = MAX_CONTEXT - mandatory_tokens

    # If mandatory context alone exceeds budget, keep all 4 recent messages but
    # progressively trim optional blocks to empty (handled below via remaining <= 0).

    # --- 2. Optional blocks in strict trim order ---
    # Priority order for trimming when budget is tight:
    # 1) semantic retrieval, 2) conversation summary, 3) global memory.
    # Build order in prompt remains: system -> recent -> global -> summary -> retrieval -> user.

    def _fit_block(header: str, content: str, cap: int, budget: int) -> tuple[str, int]:
        if not content or budget <= 0 or cap <= 0:
            return "", budget
        max_allowed = min(cap, budget)
        candidate = f"<|im_start|>system\n{header}\n{content}<|im_end|>\n"
        if llm.count_tokens(candidate) <= max_allowed:
            return candidate, budget - llm.count_tokens(candidate)

        lines = content.split("\n")
        kept: list[str] = []
        for line in lines:
            test = f"<|im_start|>system\n{header}\n" + "\n".join(kept + [line]) + "<|im_end|>\n"
            if llm.count_tokens(test) <= max_allowed:
                kept.append(line)
            else:
                break
        if not kept:
            return "", budget
        block = f"<|im_start|>system\n{header}\n" + "\n".join(kept) + "<|im_end|>\n"
        return block, budget - llm.count_tokens(block)

    retrieved_block = ""
    summary_block = ""
    global_memory_block = ""

    # Allocate from lowest priority to highest optional priority so higher-priority
    # optional context is preserved under pressure.
    if remaining > 0:
        retrieved_block, remaining = _fit_block(
            "Relevant past messages:",
            retrieved,
            RETRIEVAL_BUDGET,
            remaining,
        )
    if remaining > 0:
        summary_block, remaining = _fit_block(
            "Conversation summary:",
            summary,
            SUMMARY_BUDGET,
            remaining,
        )
    if remaining > 0:
        global_memory_block, remaining = _fit_block(
            "Global memory:",
            global_memory,
            GLOBAL_MEMORY_BUDGET,
            remaining,
        )

    # --- 3. Assemble final prompt in required order ---
    prompt = (
        system_block
        + history_block
        + global_memory_block
        + summary_block
        + retrieved_block
        + user_block
    )

    logger.debug(
        "Prompt build stats: recent_injected=%d mandatory_recent_target=4 final_tokens=%d remaining_budget=%d",
        len(mandatory_recent),
        llm.count_tokens(prompt),
        remaining,
    )
    return prompt


def count_conversation_tokens(llm: LLMService, messages: list[dict]) -> int:
    """Count total tokens across a list of messages."""
    total = 0
    for msg in messages:
        turn = f"<|im_start|>{msg['role']}\n{msg['content']}<|im_end|>\n"
        total += llm.count_tokens(turn)
    return total
