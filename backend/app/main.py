import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import get_session, initialize_database
from app.models import ArticleRecord
from app.schemas import (
    Article,
    Briefing,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    RefreshResponse,
)
from app.services.briefing import BriefingAgent, ChatAgent
from app.services.news import ArticleDeduplicator, ArticleRanker, NewsFetcher

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="Cassini AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://kavitagurung.github.io"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def records_to_articles(records: list[ArticleRecord]) -> list[Article]:
    return [Article.model_validate(record) for record in records]


def current_articles(session: Session) -> list[Article]:
    records = session.scalars(select(ArticleRecord).order_by(ArticleRecord.importance.desc(), ArticleRecord.published_at.desc())).all()
    return records_to_articles(list(records))


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=app.version)


@app.get("/api/articles", response_model=list[Article])
def articles(session: Annotated[Session, Depends(get_session)], category: str | None = Query(default=None)) -> list[Article]:
    statement = select(ArticleRecord).order_by(ArticleRecord.importance.desc(), ArticleRecord.published_at.desc())
    if category:
        statement = statement.where(ArticleRecord.category == category.lower())
    return records_to_articles(list(session.scalars(statement).all()))


@app.get("/api/briefing", response_model=Briefing)
def briefing(session: Annotated[Session, Depends(get_session)]) -> Briefing:
    return BriefingAgent().generate(current_articles(session))


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest, session: Annotated[Session, Depends(get_session)]) -> ChatResponse:
    return ChatAgent().answer(request.message, request.conversation_history, current_articles(session))


@app.post("/api/briefing/refresh", response_model=RefreshResponse)
async def refresh(session: Annotated[Session, Depends(get_session)]) -> RefreshResponse:
    fetched = await NewsFetcher().fetch_all()
    ranked = ArticleRanker().rank(ArticleDeduplicator().deduplicate(fetched))
    if not ranked:
        raise HTTPException(status_code=503, detail="No news sources are currently reachable. Try again shortly.")
    session.execute(delete(ArticleRecord))
    session.add_all([ArticleRecord(title=a.title, source=a.source, url=a.url, category=a.category, summary=a.summary,
        published_at=a.published_at, importance=a.importance, fetched_at=datetime.now(UTC)) for a in ranked])
    session.commit()
    return RefreshResponse(briefing=BriefingAgent().generate(ranked), articles_collected=len(ranked))
