import json
import logging
from datetime import UTC, datetime
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import get_settings
from app.schemas import Article, Briefing, ChatMessage, ChatResponse, ChatSource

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


class GeminiSummaryProvider:
    """Google Gemini provider with a safe deterministic fallback."""

    def __init__(self, fallback: SummaryProvider) -> None:
        self.fallback = fallback
        self.settings = get_settings()

    def create_briefing(self, articles: list[Article]) -> Briefing:
        if not self.settings.gemini_api_key:
            return self.fallback.create_briefing(articles)
        try:
            prompt = (
                "Return strict JSON with executive_summary (under 80 words) and priorities "
                "(an array of at most 5 concise strings). You are Cassini, an executive "
                "chief of staff. Preserve source attribution.\n\nNews context:\n"
                + json.dumps([{"title": a.title, "source": a.source, "category": a.category, "summary": a.summary} for a in articles[:20]])
            )
            content = self._generate(prompt, response_mime_type="application/json")
            briefing = json.loads(content)
            return Briefing(greeting="Good morning.", executive_summary=str(briefing["executive_summary"]), priorities=[str(item) for item in briefing["priorities"]][:5], generated_at=datetime.now(UTC), reading_time_minutes=2, article_count=len(articles))
        except (KeyError, TypeError, ValueError, URLError, TimeoutError) as exc:
            logger.warning("Gemini briefing failed; using deterministic provider: %s", exc)
            return self.fallback.create_briefing(articles)

    def _generate(self, prompt: str, *, response_mime_type: str | None = None) -> str:
        generation_config = {"temperature": 0.2}
        if response_mime_type:
            generation_config["response_mime_type"] = response_mime_type
        payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": generation_config}
        model = self._available_model()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        request = Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": self.settings.gemini_api_key}, method="POST")
        try:
            with urlopen(request, timeout=20) as response:
                result = json.loads(response.read())
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise ValueError(f"Gemini API returned {exc.code}: {detail}") from exc
        return str(result["candidates"][0]["content"]["parts"][0]["text"]).strip()

    def _available_model(self) -> str:
        """Use the configured model when available, otherwise select a supported Flash model."""
        request = Request(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": self.settings.gemini_api_key},
            method="GET",
        )
        try:
            with urlopen(request, timeout=15) as response:
                models = json.loads(response.read()).get("models", [])
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise ValueError(f"Could not list Gemini models ({exc.code}): {detail}") from exc
        available = {
            str(model.get("name", "")).removeprefix("models/")
            for model in models
            if "generateContent" in model.get("supportedGenerationMethods", [])
        }
        candidates = (self.settings.gemini_model, "gemini-2.5-flash", "gemini-3.5-flash", "gemini-3.6-flash")
        selected = next((model for model in candidates if model in available), None)
        if not selected:
            raise ValueError("No Gemini model supporting generateContent is available for this API key")
        return selected


class BriefingAgent:
    def __init__(self, provider: SummaryProvider | None = None) -> None:
        deterministic = DeterministicSummaryProvider()
        settings = get_settings()
        selected_provider = {
            "openai": OpenAISummaryProvider(deterministic),
            "gemini": GeminiSummaryProvider(deterministic),
        }.get(settings.summary_provider, deterministic)
        self.provider = provider or selected_provider

    def generate(self, articles: list[Article]) -> Briefing:
        return self.provider.create_briefing(articles)


class ChatAgent:
    """Grounded Q&A over Cassini's already-ranked news signals."""

    def answer(self, message: str, history: list[ChatMessage], articles: list[Article]) -> ChatResponse:
        relevant = self._relevant_articles(message, articles)
        sources = [ChatSource(title=article.title, source=article.source, url=article.url) for article in relevant]
        settings = get_settings()
        if settings.summary_provider == "gemini" and settings.gemini_api_key:
            return self._answer_with_gemini(message, history, relevant, sources)
        if settings.summary_provider != "openai" or not settings.openai_api_key:
            return ChatResponse(answer=self._fallback_answer(relevant), sources=sources)
        try:
            context = [{"title": item.title, "source": item.source, "category": item.category, "summary": item.summary, "url": item.url} for item in relevant]
            messages = [{"role": "system", "content": "You are Cassini, an executive chief of staff. Answer only from the supplied news context. Be concise, practical, and honest when evidence is missing. Cite sources by name in prose; do not invent facts or links."}]
            messages.extend({"role": item.role, "content": item.content} for item in history)
            messages.append({"role": "user", "content": f"Question: {message}\n\nNews context:\n{json.dumps(context)}"})
            payload = {"model": settings.openai_model, "temperature": 0.2, "messages": messages}
            request = Request("https://api.openai.com/v1/chat/completions", data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}, method="POST")
            with urlopen(request, timeout=20) as response:
                answer = str(json.loads(response.read())["choices"][0]["message"]["content"]).strip()
            return ChatResponse(answer=answer, sources=sources)
        except (KeyError, TypeError, ValueError, URLError, TimeoutError) as exc:
            logger.warning("OpenAI chat failed; using deterministic provider: %s", exc)
            return ChatResponse(answer=self._fallback_answer(relevant), sources=sources)

    @staticmethod
    def _answer_with_gemini(message: str, history: list[ChatMessage], relevant: list[Article], sources: list[ChatSource]) -> ChatResponse:
        try:
            context = [{"title": item.title, "source": item.source, "category": item.category, "summary": item.summary, "url": item.url} for item in relevant]
            previous_messages = "\n".join(f"{item.role}: {item.content}" for item in history)
            prompt = (
                "You are Cassini, an executive chief of staff. Answer only from the supplied "
                "news context. Be concise, practical, and honest when evidence is missing. "
                "Cite source names in prose; do not invent facts or links.\n\n"
                f"Previous conversation:\n{previous_messages or '(none)'}\n\nQuestion: {message}\n\nNews context:\n{json.dumps(context)}"
            )
            answer = GeminiSummaryProvider(DeterministicSummaryProvider())._generate(prompt)
            return ChatResponse(answer=answer, sources=sources)
        except (KeyError, TypeError, ValueError, URLError, TimeoutError) as exc:
            logger.warning("Gemini chat failed; using deterministic provider: %s", exc)
            return ChatResponse(answer=ChatAgent._fallback_answer(relevant), sources=sources)

    @staticmethod
    def _relevant_articles(message: str, articles: list[Article]) -> list[Article]:
        words = {word for word in message.lower().split() if len(word) > 3}
        scored = sorted(articles, key=lambda item: (sum(word in f"{item.title} {item.summary}".lower() for word in words), item.importance), reverse=True)
        return scored[:5]

    @staticmethod
    def _fallback_answer(articles: list[Article]) -> str:
        if not articles:
            return "I don’t have a current briefing yet. Generate a briefing first, then ask me about the stories that matter today."
        highlights = "; ".join(f"{item.title} ({item.source})" for item in articles[:3])
        return f"Here are the most relevant signals I found: {highlights}. Enable the OpenAI provider for a more conversational analysis."
