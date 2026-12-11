# Changelog — AI Tech Consultant

All notable changes to this project will be documented in this file.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

- **Live PostgreSQL 16 + `pgvector` Verification:** Executed `alembic upgrade head` against `pgvector/pgvector:pg16` (`atc-postgres`), verified live FastAPI E2E requests across Knowledge Brain, hybrid `pgvector` + `tsvector` RRF search, Escalations, Evaluations, and Dashboard aggregations, added `EMBEDDING_OFFLINE_DETERMINISTIC` config toggle, and mapped backend `"ready"` source status to `"indexed"` in `frontend/src/lib/api.ts`. Live Gemini/Groq LLM calls remain pending user API keys in `.env`.

---

## [0.2.0-phase11] — Phases 1–11 Codebase & Documentation Sync

### Added
- **Frontend (`frontend/`, Phase 1):** Next.js `15.2.3` App Router application with Tailwind CSS `4.0.9`, reusable `ui/` primitives, `AppShell`, Denser AI 3-panel Knowledge Brain workspace (`/knowledge`), Dashboard (`/`), Email Assistant (`/emails`), Meeting & Scope (`/scope`), Evaluations (`/evaluations`), Settings (`/settings`), and typed API client (`frontend/src/lib/api.ts`).
- **Backend Core & AI Router (`backend/`, Phases 2–3):** FastAPI application, 23 SQLAlchemy 2.0 models, Alembic `0001_initial_schema.py` (`pgvector` HNSW + `tsvector` GIN), JWT/SSRF/upload/prompt-injection guards, `GeminiClient`, `GroqClient`, `AIProviderRouter`, `/api/v1/health`, `/api/v1/auth/*`, and `/api/v1/settings/providers*`.
- **Knowledge Brain (`backend/app/services/knowledge/`, Phases 4–5):** SSRF-safe async crawler, multi-format parsers + Vision OCR, `LocalEmbedder` (`BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`), `retrieve_evidence` RRF fusion, RAG with verified `[n]` citations, insufficient-evidence abstention + escalations, and `/api/v1/knowledge/*` router.
- **Email Assistant & Scope Agent (`backend/app/services/email/`, `scope/`, Phases 6 & 8):** 8-category Groq email triage, KB citation grounding, HITL approval streak tracking (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`), 4-bucket meeting requirement extraction, KB feasibility guardrail, 3-point PERT estimation, baseline locking & diffing, `.docx`/`.pdf` proposal export, and `/api/v1/emails/*` + `/api/v1/scope/*` routers.
- **Dashboard, Evaluations & Infra (`backend/`, `evals/`, `.github/`, Phases 7, 9, 10):** `/api/v1/dashboard/summary`, `/api/v1/evaluations*`, 3 CSV datasets (`32` cases), `evals/run_evals.py` (`32 / 32` offline pass), `docker-compose.yml`, `frontend/Dockerfile`, `backend/Dockerfile`, and `.github/workflows/scheduled-crawl.yml`.
- **Documentation (`README.md`, `EVALS.md`, Phase 11):** Added setup, testing, troubleshooting, and offline benchmark documentation; synchronized `ARCHITECTURE.md`, `REQUIREMENTS.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, and `AI_LOG.md` with verified `62 passed` backend `pytest` results.

---

## [0.1.0-phase0] — Phase 0 Baseline

### Added
- Initialized `.gitignore`, `.env.example`, `backend/storage/.gitkeep`, and initial Phase 0 architecture, requirements, design, roadmap, status, changelog, and AI log documents.
