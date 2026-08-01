from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Article(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    title: str
    source: str
    url: str
    category: str
    summary: str
    published_at: datetime
    importance: int = Field(ge=0, le=100)


class Briefing(BaseModel):
    greeting: str
    executive_summary: str
    priorities: list[str]
    generated_at: datetime
    reading_time_minutes: int
    article_count: int


class RefreshResponse(BaseModel):
    briefing: Briefing
    articles_collected: int


class HealthResponse(BaseModel):
    status: str
    version: str


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4_000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1_000)
    conversation_history: list[ChatMessage] = Field(default_factory=list, max_length=8)


class ChatSource(BaseModel):
    title: str
    source: str
    url: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[ChatSource]
