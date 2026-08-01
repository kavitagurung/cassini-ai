# Cassini AI

Cassini AI is a focused executive briefing agent: it fetches selected RSS sources, removes duplicated stories, ranks their importance, and gives you a concise morning brief with source attribution.

## Architecture

The FastAPI backend uses a modular pipeline: `NewsFetcher` → `ArticleNormalizer` → `ArticleDeduplicator` → `ArticleRanker` → `BriefingAgent`. Articles are stored in SQLite through SQLAlchemy; change `CASSINI_DATABASE_URL` to use a PostgreSQL SQLAlchemy URL later. The summarization layer is a provider boundary. V1 uses its deterministic provider so it functions without credentials; an OpenAI provider can be added without changing API routes or UI contracts.

The React/TypeScript Vite frontend uses TanStack Query for server state and Axios for typed API calls. It provides a responsive dark dashboard, loading states, accessible error feedback, RSS attribution, and placeholders for personal integrations.

## Setup

Requirements: Node.js, npm, Python 3.12+, and pip. Docker is only required for Compose.

```bash
cp .env.example .env
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, then select **Refresh briefing**. API documentation is available at `http://localhost:8000/docs`.

## Testing and quality checks

```bash
cd backend && pytest && ruff check .
cd frontend && npm run lint && npm run build
```

## API

- `GET /api/health`
- `GET /api/articles` (optionally `?category=ai`)
- `GET /api/briefing`
- `POST /api/briefing/refresh`

## Deployment

With Docker installed, copy `.env.example` to `.env`, then run `docker compose up --build`. The web UI is served on port 5173 and the API on 8000. For production, use a managed PostgreSQL database and configure the frontend API base URL for its deployed API.

The repository includes a GitHub Pages workflow for the frontend. Set the repository variable `VITE_API_BASE_URL` to the public URL of the deployed FastAPI API (for example, `https://api.example.com`) before using the live briefing in GitHub Pages.

## Roadmap

Add credentialed OpenAI/Ollama summary providers, user preferences, source configuration, weather, calendar, Gmail, GitHub, stocks, tasks, meeting preparation, long-term memory, and policy-controlled multi-agent workflows.
