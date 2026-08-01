import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import ClassVar

import feedparser
import httpx

from app.schemas import Article

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    category: str


FEEDS = (
    Feed("BBC News", "https://feeds.bbci.co.uk/news/world/rss.xml", "world"),
    Feed("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss", "india"),
    Feed("MIT Technology Review", "https://www.technologyreview.com/feed/", "ai"),
    Feed("TechCrunch", "https://techcrunch.com/feed/", "tech"),
    Feed("Lenny's Newsletter", "https://www.lennysnewsletter.com/feed", "product"),
    Feed("NASA Jet Propulsion Laboratory", "https://www.jpl.nasa.gov/feeds/news/", "astronomy"),
)


class NewsFetcher:
    async def fetch_all(self) -> list[Article]:
        async with httpx.AsyncClient(timeout=12, follow_redirects=True, headers={"User-Agent": "CassiniAI/1.0"}) as client:
            responses = await asyncio.gather(*(self._fetch(client, feed) for feed in FEEDS))
        return [article for group in responses for article in group]

    async def _fetch(self, client: httpx.AsyncClient, feed: Feed) -> list[Article]:
        try:
            response = await client.get(feed.url)
            response.raise_for_status()
            return ArticleNormalizer().normalize(feed, feedparser.parse(response.content).entries)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Could not fetch %s: %s", feed.name, exc)
            return []


class ArticleNormalizer:
    def normalize(self, feed: Feed, entries: list[object]) -> list[Article]:
        articles: list[Article] = []
        for entry in entries[:12]:
            title = getattr(entry, "title", "").strip()
            url = getattr(entry, "link", "").strip()
            if not title or not url:
                continue
            raw = re.sub(r"<[^>]+>", " ", getattr(entry, "summary", ""))
            summary = re.sub(r"\s+", " ", raw).strip() or title
            articles.append(Article(title=title, source=feed.name, url=url, category=feed.category,
                summary=summary[:500], published_at=self._date(getattr(entry, "published", None)), importance=0))
        return articles

    @staticmethod
    def _date(value: str | None) -> datetime:
        try:
            parsed = parsedate_to_datetime(value or "")
            return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except (TypeError, ValueError):
            return datetime.now(UTC)


class ArticleDeduplicator:
    def deduplicate(self, articles: list[Article]) -> list[Article]:
        seen: set[str] = set()
        unique: list[Article] = []
        for article in articles:
            key = re.sub(r"[^a-z0-9]", "", article.title.lower())[:100]
            if key and key not in seen:
                seen.add(key)
                unique.append(article)
        return unique


class ArticleRanker:
    keywords: ClassVar[dict[str, tuple[str, ...]]] = {"ai": ("openai", "model", "artificial intelligence", "nvidia"), "tech": ("launch", "security", "apple", "google"), "world": ("election", "war", "economy", "market"), "india": ("india", "government", "economy"), "product": ("product", "growth", "strategy", "customer"), "astronomy": ("space", "planet", "galaxy", "telescope", "mission", "cosmic", "asteroid")}

    def rank(self, articles: list[Article]) -> list[Article]:
        now = datetime.now(UTC)
        ranked: list[Article] = []
        for article in articles:
            text = f"{article.title} {article.summary}".lower()
            match_score = sum(word in text for word in self.keywords.get(article.category, ())) * 12
            age_hours = max(0, (now - article.published_at).total_seconds() / 3600)
            ranked.append(article.model_copy(update={"importance": min(100, int(55 + match_score + max(0, 24 - age_hours)))}))
        return sorted(ranked, key=lambda item: (item.importance, item.published_at), reverse=True)
