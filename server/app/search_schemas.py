import uuid
from typing import Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)
    mode: Literal["vector", "keyword", "hybrid"] = "vector"
    document_id: uuid.UUID | None = None


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    document_id: uuid.UUID | None = None
    answer_style: Literal["concise", "detailed"] = "concise"
    context_query: str | None = Field(default=None, max_length=1200)


class AnswerFeedbackRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    answer_excerpt: str = Field(min_length=1, max_length=1000)
    source_chunk_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    rating: Literal["helpful", "needs_work"]
    issue: Literal["wrong_source", "incomplete", "off_topic", "no_result", "other"] | None = None


class FeedbackResolution(BaseModel):
    status: Literal["reviewing", "resolved", "dismissed"]
    note: str = Field(min_length=3, max_length=1000)


