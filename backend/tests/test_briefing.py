from datetime import UTC, datetime

from app.schemas import Article
from app.services.briefing import BriefingAgent, ChatAgent
from app.services.news import ArticleDeduplicator, ArticleRanker


def article(title: str) -> Article:
    return Article(title=title, source="Source", url=f"https://example.com/{title}", category="ai", summary="OpenAI model launch", published_at=datetime.now(UTC), importance=0)


def test_pipeline_deduplicates_ranks_and_briefs() -> None:
    articles = ArticleDeduplicator().deduplicate([article("OpenAI releases model"), article("OpenAI releases model")])
    ranked = ArticleRanker().rank(articles)
    briefing = BriefingAgent().generate(ranked)
    assert len(ranked) == 1
    assert ranked[0].importance > 0
    assert briefing.article_count == 1


def test_chat_fallback_returns_grounded_sources() -> None:
    response = ChatAgent().answer("What is the latest AI update?", [], [article("OpenAI releases model")])
    assert response.sources[0].source == "Source"
    assert "OpenAI releases model" in response.answer
