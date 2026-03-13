"""Pydantic models for database records."""

from pydantic import BaseModel


class ConversationOut(BaseModel):
    id: int
    title: str
    created_at: str


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    timestamp: str


class MemoryOut(BaseModel):
    id: int
    content: str
    importance_score: float
    created_at: str
