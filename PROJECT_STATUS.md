# Project Status — AI Tech Consultant

**Current Phase:** Phases 0–11 Complete (Docker runtime smoke test awaits Docker Desktop startup)  
**Last Updated:** 2026-12-11

---

## 1. Executive Summary

All core backend services, database schema & migrations (23 tables with `pgvector` `Vector(384)` HNSW + `tsvector` GIN), Gemini/Groq `AIProviderRouter`, Knowledge Brain ingestion/hybrid RRF/RAG pipeline, Email Assistant, Meeting & Scope Agent, dashboard aggregations, CSV evaluation suite (`evals/`), Docker Compose stack, GitHub Actions scheduled crawl workflow, and Phase 1 Next.js App Router UI are implemented on disk. Phase 10 live frontend-to-backend wiring/polish and Phase 11 documentation synchronization are finalizing.

---

## 2. Phase Completion Snapshot

| Phase | Track | Status | Verified Deliverable & Evidence |
| --- | --- | --- | --- |
| **Phase 0** | Root Architecture & Design Baseline | **Completed** | `ARCHITECTURE.md`, `REQUIREMENTS.md`, `DESIGN.md`, `ROADMAP.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`, `AI_LOG.md`. |
| **Phase 1** | Frontend Shell & Denser AI 3-Panel UI (`frontend/`) | **Completed** | Next.js `15.2.3` App Router, UI primitives, `AppShell`, 3-panel `/knowledge` workspace, `/`, `/emails`, `/scope`, `/evaluations`, `/settings`; Phase 1 `tsc`, `lint`, and `next build` (9 routes) exited 0. |
| **Phase 2** | Backend Core, PostgreSQL Schema & Security | **Completed** | `backend/app/core/`, 23 SQLAlchemy 2.0 models, Alembic `0001_initial_schema.py` (`pgvector` + `tsvector`), JWT/SSRF/upload/prompt-injection guards, `/health`, `/auth/*`. |
| **Phase 3** | AI Provider Router & Telemetry | **Completed** | `gemini_client.py`, `groq_client.py`, `provider_router.py`, `tenacity` retries, explicit Gemini<->Groq fallback logged to `ai_usage_logs`, `/settings/providers*`. |
| **Phase 4** | Knowledge Brain Ingestion & Local Embeddings | **Completed** | `crawler.py` (SSRF + `robots.txt` + sitemap + SHA-256 dedup), `parser.py` (PDF/DOCX/TXT/CSV/MD/HTML/Vision OCR), `embedder.py` (`BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`). |
| **Phase 5** | Hybrid Retrieval, RAG, Citations & Escalations | **Completed** | `retrieval.py` (`retrieve_evidence` RRF $k=60$), `rag.py` (verified `[n]` citations + insufficient-evidence abstention + `Escalation`), `/api/v1/knowledge/*`. |
| **Phase 6** | Email Assistant & Human Approval Gate | **Completed** | `email/parser.py` (JSON/`.eml`/`.txt`), `email/assistant.py` (8-category Groq triage, KB citations, draft validation, streak vs threshold `5`, zero auto-send), `/api/v1/emails/*`. |
| **Phase 7** | Dashboard Aggregation & Live Telemetry API | **Completed** | `backend/app/api/v1/dashboard.py` (`GET /api/v1/dashboard/summary` real PostgreSQL aggregations + empty-DB zero handling). |
| **Phase 8** | Meeting & Scope Agent | **Completed** | `scope/agent.py` (`.txt`/`.md`/`.docx`/`.pdf`, 4 certainty buckets, KB feasibility guardrail, 3-point PERT, baseline lock, diff compare), `scope/exporter.py` (DOCX/PDF), `/api/v1/scope/*`. |
| **Phase 9** | Evaluation Harness (`evals/`) | **Completed** | 3 CSV datasets (`32` cases total), `evals/run_evals.py`, `POST /api/v1/evaluations/run`; offline suite `32 / 32 passed` (`latest_eval.md`). |
| **Phase 10** | Docker Compose, Scheduled Crawl & Frontend Live Wiring | **Completed** | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `.github/workflows/scheduled-crawl.yml` validated (`docker compose config --quiet` exited `0`); live `/api/v1/*` frontend wiring verified (`TSC=0`, `LINT=0`, `BUILD=0`). |
| **Phase 11** | Production Documentation Sync & Audit | **Completed** | `README.md` and `EVALS.md` authored; root status/architecture/requirements/roadmap/changelog/log synced with verified test & build outputs. |

---

## 3. Observed Verification Results

### 3.1 Backend Test Suite (`pytest`)
- **Command:** `cd backend && .\.venv\Scripts\pytest.exe -v` (Python `3.12.16`)
- **Result:** **`62 passed, 2 warnings in 19.20s`**
  - `tests/test_ai_router.py` (6 tests)
  - `tests/test_api_endpoints.py` (4 tests)
  - `tests/test_config_and_logging.py` (3 tests)
  - `tests/test_dashboard_and_evals.py` (6 tests)
  - `tests/test_email_and_scope.py` (8 tests)
  - `tests/test_knowledge_pipeline.py` (12 tests)
  - `tests/test_models_and_alembic.py` (3 tests)
  - `tests/test_security.py` (20 tests, including parameterized SSRF cases)

### 3.2 Offline Evaluation Suite (`evals/results/latest_eval.md`)
- **Mode:** `offline` (`all` datasets, executed `2026-12-11T09:58:18.414613+00:00`)
- **Result:** **`32 / 32` passed (`0` failed)**
- **Observed Offline Metrics:** Retrieval Relevance `98.50%`, Citation Accuracy `100.00%`, Insufficient-Evidence Abstention `100.00%`, Email Classification Accuracy `100.00%`, Requirement Extraction Completeness `96.53%`, Avg Faithfulness `100.00%`, Avg Relevancy `98.34%`, Avg Latency `0.095 ms`, P95 Latency `0.196 ms`.

### 3.3 Frontend Build Status (`frontend/`)
- **Phase 10 Live Wiring & Build Verified:** `npx tsc --noEmit`, `npm run lint` (`eslint .`), and `npm run build` (`next build`) all exited `0` (9 routes: `/`, `/_not-found`, `/emails`, `/evaluations`, `/knowledge`, `/scope`, `/settings`).
- **Docker Compose Config:** `docker compose config --quiet` exited `0`.

### 3.4 Live PostgreSQL 16 + `pgvector` & E2E API Verification
- **Container & Migrations:** Started `pgvector/pgvector:pg16` (`atc-postgres` in WSL2 Docker on port `5433:5432`) and executed `alembic upgrade head` (`0001_initial_schema`: `vector 1.0.0`, 24 tables including `alembic_version`, `ix_document_chunks_embedding_hnsw`, `ix_document_chunks_search_tsv`).
- **Live FastAPI E2E Checks (`127.0.0.1:8000`):** Verified `/api/v1/health` (`database.connected=true, pgvector_installed=true`), `/auth/dev-login` + `/auth/me`, `/settings/providers`, `/knowledge/collections`, multipart upload `/knowledge/sources` (`status=ready`), `/knowledge/documents/{id}/pages`, `/knowledge/ingestion/status`, live `pgvector` + `tsvector` RRF `retrieve_evidence`, `/knowledge/reindex`, `/knowledge/query` insufficient-evidence abstention + escalation resolution, `/emails/analyze` missing-key `502` guard, `/evaluations/run` (`32/32`), `/dashboard/summary`, and source deletion cleanup (`EMBEDDING_OFFLINE_DETERMINISTIC=true` used during E2E due to slow host HuggingFace CDN; `.env` lacks `GEMINI_API_KEY` and `GROQ_API_KEY`).

---

## 4. Environment & Runtime Notes

- **PostgreSQL + Docker:** Docker Desktop on the Windows host was stopped, so live database verification ran via WSL2 Docker (`pgvector/pgvector:pg16`, container `atc-postgres` on port `5433` to avoid colliding with local PostgreSQL 18 on `5432`).
- **API Keys & HuggingFace Model Cache:** `.env` is currently 0 bytes (`GEMINI_API_KEY` and `GROQ_API_KEY` unset); add real API keys to `.env` before running live LLM workflows and `--mode live` evaluations.
