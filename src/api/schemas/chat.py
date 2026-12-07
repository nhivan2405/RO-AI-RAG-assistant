"""Request and response schemas for grounded document chat."""
from datetime import datetime

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class ConversationResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class CitationResponse(BaseModel):
    citation_id: int
    document_id: str
    filename: str
    excerpt: str
    page: int | None
    section: str | None
    chunk_id: str | None


class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    citations: list[CitationResponse]
    retrieved_chunk_count: int = 0
    created_at: datetime


class ConversationHistoryResponse(BaseModel):
    conversation: ConversationResponse
    messages: list[MessageResponse]


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_ids: list[str] = Field(default_factory=list, max_length=20)
    conversation_id: str | None = None
    calculation_expression: str | None = Field(default=None, max_length=200)
    learning_intent: str | None = Field(
        default=None,
        pattern="^(qa|summary|explanation|quiz)$",
    )


class ChatResponse(BaseModel):
    conversation: ConversationResponse
    user_message: MessageResponse
    assistant_message: MessageResponse
