import json
import logging
from datetime import UTC, datetime
from typing import Protocol
from urllib.error import URLError
from urllib.request import Request, urlopen

from app.config import get_settings
from app.schemas import Article, Briefing

logger = logging.getLogger(__name__)


class SummaryProvider(Protocol):
    def create_briefing(self, articles: list[Article]) -> Briefing: ...


class DeterministicSummaryProvider:
    def create_briefing(self, articles: list[Article]) -> Briefing:
        priorities = [f"{article.title} — {article.source}" for article in articles[:5]]
        if not priorities:
            priorities = ["Your news sources are refreshing. Check back in a moment for your brief."]
        summary = "Today’s signal is concentrated in " + ", ".join(sorted({a.category for a in articles[:8]})) + ". " if articles else "Your briefing is ready once sources return. "
        summary += "These are the developments most likely to affect your decisions and conversations today."
        return Briefing(greeting="Good morning.", executive_summary=summary, priorities=priorities,
            generated_at=datetime.now(UTC), reading_time_minutes=2, article_count=len(articles))


class OpenAISummaryProvider:
    """OpenAI Chat Completions provider with a safe deterministic fallback."""

    def __init__(self, fallback: SummaryProvider) -> None:
        self.fallback = fallback
        self.settings = get_settings()

    def create_briefing(self, articles: list[Article]) -> Briefing:
        if not self.settings.openai_api_key:
            return self.fallback.create_briefing(articles)
        try:
            payload = {"model": self.settings.openai_model, "temperature": 0.2, "response_format": {"type": "json_object"}, "messages": [
                {"role": "system", "content": "You are Cassini, an executive chief of staff. Return strict JSON with executive_summary (under 80 words) and priorities (an array of at most 5 concise strings). Preserve source attribution."},
                {"role": "user", "content": json.dumps([{"title": a.title, "source": a.source, "category": a.category, "summary": a.summary} for a in articles[:20]])},
            ]}
            request = Request("https://api.openai.com/v1/chat/completions", data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {self.settings.openai_api_key}", "Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=15) as response:
                content = json.loads(json.loads(response.read())["choices"][0]["message"]["content"])
            return Briefing(greeting="Good morning.", executive_summary=str(content["executive_summary"]), priorities=[str(item) for item in content["priorities"]][:5], generated_at=datetime.now(UTC), reading_time_minutes=2, article_count=len(articles))
        except (KeyError, TypeError, ValueError, URLError, TimeoutError) as exc:
            logger.warning("OpenAI briefing failed; using deterministic provider: %s", exc)
            return self.fallback.create_briefing(articles)


class BriefingAgent:
    def __init__(self, provider: SummaryProvider | None = None) -> None:
        deterministic = DeterministicSummaryProvider()
        self.provider = provider or (OpenAISummaryProvider(deterministic) if get_settings().summary_provider == "openai" else deterministic)

    def generate(self, articles: list[Article]) -> Briefing:
        return self.provider.create_briefing(articles)
