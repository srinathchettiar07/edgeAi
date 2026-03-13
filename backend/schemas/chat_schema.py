from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    conversation_id: int | None = Field(
        default=None,
        description="Existing conversation ID. Omit to start a new conversation.",
    )
    message: str = Field(..., min_length=1, max_length=4000, description="User message")
    system: str = Field(
        default="You are a helpful AI assistant.",
        max_length=1000,
        description="Optional system prompt",
    )
    max_tokens: int = Field(default=512, ge=1, le=2048)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    stream: bool = Field(default=True, description="Stream tokens via SSE")
