# Agent Instructions

## Stack
- `app/`: FastAPI + LangGraph + SQLAlchemy/Alembic, Python 3.11+, uv.
- `ui/`: Next.js 16 (App Router) + React 19 + Tailwind 4, pnpm 9.

## Package Manager
- Backend: `cd app && uv sync` (Windows venv: `app/.venv/Scripts/python`).
- Frontend: `cd ui && pnpm install`.

## Commands
| Task | Command |
|------|---------|
| Backend dev | `uv run --project app uvicorn app.api.main:app --reload --port 8000` |
| Migrations | `cd app && alembic upgrade head` |
| Backend tests | `cd app && uv run pytest` |
| UI dev | `cd ui && pnpm dev` |
| UI build | `cd ui && pnpm build` |
| UI typecheck | `cd ui && pnpm exec tsc --noEmit` |
| UI lint | `cd ui && pnpm lint` |
| E2E | `cd ui && pnpm test` |
| Full stack | `docker compose up -d` |

## Architecture
- UI never calls the LLM directly: `ui/app/(chat)/api/*` proxy to FastAPI via `FASTAPI_URL` with the NextAuth Bearer JWT.
- Graph: `app/graph/workflow.py` runs manager -> planner -> data_agent -> buyer.
- Scoring: LLM returns per-criterion scores in `app/services/scoring_service.py`; Python computes weighted totals. Keep the ranking deterministic.
- Chat state lives in `chats.state` (JSONB), not in `messages.parts`.
- USD->VND uses `settings.usd_to_vnd_rate`; never hardcode a rate.
- Use the `loguru` logger, not `print`.

## Conventions
- Backend imports use `app.*` (e.g. `app.models.vote`), never bare `models.*`.
- Secrets/settings come from `app.config.settings`; add new env vars to `config.py` and `.env.example`.
- SSE contract for chat: `text-start`, `text-delta`, `text-end`, `artifact`, `finish`.
- Keep server/client env names aligned: `FASTAPI_URL`, `AUTH_SECRET`.
- Do not commit generated files: `ui/next-env.d.ts`, `ui/tsconfig.tsbuildinfo`, `ui/.next/`.

## Commit Attribution
AI commits MUST include:
```
Co-Authored-By: DeepSeek V4.1 Flash 1017 <noreply@deepseek.com>
```
