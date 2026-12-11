# Roadmap — AI Tech Consultant (Phases 0–11)

This roadmap tracks delivery across Phases 0–11, synchronized with the verified codebase on disk.

---

## Phase Overview

| Phase | Title | Status | Implemented Scope & Verification |
| --- | --- | --- | --- |
| **Phase 0** | Repository Initialization & Core Docs | `Completed` | `.gitignore`, `.env.example`, `ARCHITECTURE.md`, `REQUIREMENTS.md`, `DESIGN.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, `AI_LOG.md` |
| **Phase 1** | Enterprise Frontend Shell & Denser AI UI | `Completed` | Next.js `15.2.3` App Router, UI primitives, `AppShell`, `/knowledge` 3-panel UI, `/`, `/emails`, `/scope`, `/evaluations`, `/settings`; `tsc`, `lint`, `next build` passed (9 routes) |
| **Phase 2** | Backend Core, Schema & Security | `Completed` | FastAPI app, 23 SQLAlchemy 2.0 models, Alembic `0001_initial_schema.py` (`pgvector` HNSW + `tsvector` GIN), JWT/SSRF/upload/prompt guards, `/health`, `/auth/*` |
| **Phase 3** | AI Provider Router & Telemetry | `Completed` | `GeminiClient`, `GroqClient`, `AIProviderRouter`, `tenacity` retries, explicit fallback logging (`ai_usage_logs`), `/settings/providers*` |
| **Phase 4** | Knowledge Brain Ingestion & Embeddings | `Completed` | `crawler.py`, `parser.py` (PDF/DOCX/TXT/CSV/MD/HTML/Vision OCR), `embedder.py` (`BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`) |
| **Phase 5** | Hybrid Retrieval, RAG & Escalations | `Completed` | `retrieval.py` (`retrieve_evidence` RRF $k=60$), `rag.py` (verified `[n]` citations + abstention + `Escalation`), `/api/v1/knowledge/*` (`12 passed` in `test_knowledge_pipeline.py`) |
| **Phase 6** | Email Assistant & Human Approval Gate | `Completed` | `email/parser.py`, `email/assistant.py` (8-category Groq triage, KB grounding, validation, streak vs `5`, zero auto-send), `/api/v1/emails/*` |
| **Phase 7** | Dashboard Aggregation & Live Telemetry API | `Completed` | `dashboard.py` (`GET /api/v1/dashboard/summary` real PostgreSQL aggregations + empty-DB zeros, `test_dashboard_and_evals.py`) |
| **Phase 8** | Meeting & Scope Agent | `Completed` | `scope/agent.py` (4 certainty buckets, KB feasibility guardrail, PERT, baseline lock & compare), `scope/exporter.py` (DOCX/PDF), `/api/v1/scope/*` (`8 passed` in `test_email_and_scope.py`) |
| **Phase 9** | Evaluation Harness (`evals/`) | `Completed` | `evals/datasets/*.csv` (32 cases), `evals/run_evals.py` (`--mode offline` `32/32` passed), `/api/v1/evaluations*` |
| **Phase 10** | Docker Compose, Scheduled Crawl & Live UI Wiring | `Completed` | `docker-compose.yml`, `frontend/Dockerfile`, `.github/workflows/scheduled-crawl.yml` validated; live `/api/v1/*` frontend wiring verified (`tsc`, `lint`, `next build` exit `0`) |
| **Phase 11** | Production Documentation Sync & Audit | `Completed` | `README.md` & `EVALS.md` added; all root docs synced to `62 passed` backend tests, `32/32` offline evals, and `next build` exit `0` |

---

## Key Milestones & Exit Criteria Status

- **Backend Unit & API Test Milestone (`Phases 2–9`):** **Met** — `62 passed, 2 warnings in 19.20s` via `backend\.venv\Scripts\pytest.exe -v`.
- **Offline Evaluation Milestone (`Phase 9`):** **Met** — `32 / 32` cases passed in `evals/results/latest_eval.md` (`98.50%` retrieval relevance, `100.00%` citation accuracy, `100.00%` abstention, `100.00%` email classification, `96.53%` requirement completeness).
- **Container & Live Wiring Milestone (`Phase 10`):** **Met (Config & Build)** — Compose (`docker compose config --quiet`) and GitHub Actions YAML validated; live `/api/v1/*` frontend build (`tsc`, `lint`, `next build`) passed; full `docker compose up --build` runtime smoke test awaits Docker Desktop startup.
- **Documentation Sync Milestone (`Phase 11`):** **Met** — `README.md`, `EVALS.md`, `ARCHITECTURE.md`, `REQUIREMENTS.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, and `AI_LOG.md` aligned to disk state.
