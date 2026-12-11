# Roadmap — AI Tech Consultant (Phases 0–11)

This roadmap defines the end-to-end delivery sequence from Phase 0 repository initialization through Phase 11 production readiness.

---

## Phase Overview

| Phase | Title | Status | Primary Scope |
| --- | --- | --- | --- |
| **Phase 0** | Repository Initialization & Core Docs | `Completed` | `.gitignore`, `.env.example`, `ARCHITECTURE.md`, `REQUIREMENTS.md`, `DESIGN.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, `AI_LOG.md` |
| **Phase 1** | Enterprise Frontend Shell & Denser AI UI | `In Progress` | Next.js App Router shell, Tailwind + shadcn/ui primitives, `/knowledge` 3-panel UI, `/emails`, `/scope`, `/evaluations`, `/settings`, typed API client |
| **Phase 2** | Backend Core, Schema & Security | `In Progress` | FastAPI app, SQLAlchemy 2.0 models, Alembic + `pgvector` + `tsvector` GIN migration, JWT auth, SSRF & upload guards, prompt delimiters |
| **Phase 3** | AI Provider Router & Telemetry | `In Progress` | Gemini + Groq async clients, task routing table, `tenacity` retries, explicit fallback logging (`ai_usage_logs`), `/health` & `/settings/providers` |
| **Phase 4** | Knowledge Brain Ingestion & Embeddings | `Pending` | PDF/DOCX/TXT/MD/CSV parsers, SSRF-safe web crawler, page-preserving chunker, local `sentence-transformers` (`BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`) |
| **Phase 5** | Hybrid Retrieval, RAG & Escalations | `Pending` | `pgvector` HNSW + `tsvector` GIN RRF fusion, collection/source filtering, Gemini RAG with `[n]` citation spans, feedback, and escalation queue |
| **Phase 6** | Email Assistant & Human Approval Gate | `Pending` | Manual + `.eml`/`.txt` intake, Groq 8-category/urgency/sentiment/risk classifier, KB-grounded drafts, Approve/Reject/Regenerate/Escalate, streak tracking |
| **Phase 7** | Full Frontend–Backend Integration | `Pending` | Wire TanStack Query hooks across all routes to `/api/v1`, remove sample preview fallbacks, enable live dashboard telemetry |
| **Phase 8** | Meeting & Scope Agent | `Pending` | Transcript & Gemini Vision extraction (4 buckets), KB feasibility validation, 3-point PERT estimation, baseline lock & diff, Markdown/PDF export |
| **Phase 9** | Evaluation Harness (`evals/`) | `Pending` | CSV benchmark datasets for Hybrid Retrieval, Email Triage, and Scope Extraction with metrics persisted to `evaluation_runs` |
| **Phase 10** | Docker Compose & Scheduled Crawl | `Pending` | Full `docker-compose.yml` (`db`, `backend`, `frontend`) verification + `.github/workflows/scheduled-crawl.yml` using `CRAWL_API_TOKEN` |
| **Phase 11** | Production Audit & Release Sync | `Pending` | Security & performance verification, documentation alignment, final changelog & status sign-off |

---

## Detailed Phase Exit Criteria

### Phase 0 — Repository Initialization & Core Docs (`Completed`)
- **Deliverables:** Root `.gitignore`, `.env.example`, `backend/storage/.gitkeep`, and the 7 core root Markdown documents.
- **Exit Criteria:** ADR-001 (single PostgreSQL + `pgvector` + `tsvector` database) documented; all 60 module capabilities (`22 + 18 + 20`), 8 email categories, Workflows A–D, and exact Unslop + Denser AI tokens specified.

### Phase 1 — Enterprise Frontend Shell & Denser AI UI (`In Progress`)
- **Deliverables:** `frontend/` Next.js App Router application, reusable `ui/` primitives, `AppShell`, all 6 routes (`/`, `/knowledge`, `/emails`, `/scope`, `/evaluations`, `/settings`), and `frontend/src/lib/api.ts`.
- **Exit Criteria:** `npm install`, `npx tsc --noEmit`, `npm run lint`, and `npm run build` succeed cleanly with zero TypeScript or lint errors.

### Phase 2 — Backend Core, Schema & Security (`In Progress`)
- **Deliverables:** `backend/requirements.txt`, `Dockerfile`, `alembic/` initial migration (`vector` extension, HNSW + GIN indexes), `core/` config/database/security/errors/logging, full SQLAlchemy 2.0 models + Pydantic schemas, `/health`, `/auth/*`.
- **Exit Criteria:** Pytest suite verifies SSRF validator, upload validator, JWT auth, and SQLAlchemy metadata without requiring live external API keys.

### Phase 3 — AI Provider Router & Telemetry (`In Progress`)
- **Deliverables:** `gemini_client.py`, `groq_client.py`, `provider_router.py`, `/api/v1/settings/providers`, `/api/v1/settings/providers/check`.
- **Exit Criteria:** Mocked Gemini & Groq tests pass for routing, retries, explicit fallback logging, error taxonomy, and structured Pydantic output parsing.

### Phase 4 — Knowledge Brain Ingestion & Embeddings (`Pending`)
- **Deliverables:** File parsers (`pypdf`, `pdfplumber`, `python-docx`), SSRF-safe crawler (`httpx` + `selectolax`), deterministic page-preserving chunker, local `sentence-transformers` service (`BAAI/bge-small-en-v1.5`, batch 32).
- **Exit Criteria:** Uploading documents or crawling URLs populates `Source`, `DocumentPage`, `DocumentChunk` (`Vector(384)` + `search_tsv`), and `IngestionJob` status transitions.

### Phase 5 — Hybrid Retrieval, RAG & Escalations (`Pending`)
- **Deliverables:** Shared RRF search service (`pgvector` cosine + `tsvector` GIN), RAG conversation service with `[n]` citation offset mapping, message feedback, and `Escalation` CRUD.
- **Exit Criteria:** Clicking any `[n]` citation returns exact `source_id`, `page_number`, and `quote_snippet` offsets; source-scope filtering strictly honors selected IDs.

### Phase 6 — Email Assistant & Human Approval Gate (`Pending`)
- **Deliverables:** Email intake & `.eml` parser, Groq 8-category classifier, KB citation lookup, Groq draft generator, Approve/Reject/Regenerate/Escalate/Feedback endpoints, and consecutive approval threshold tracker (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`).
- **Exit Criteria:** Drafts remain `"AI-Generated Draft"` until explicit consultant approval; approval streak increments/resets accurately.

### Phase 7 — Full Frontend–Backend Integration (`Pending`)
- **Deliverables:** Live TanStack Query hooks on `/`, `/knowledge`, `/emails`, `/settings`, JWT login flow, and real citation jump/highlight in the `/knowledge` Right Panel Document Viewer.
- **Exit Criteria:** Zero hardcoded sample data required when backend is running; error banners and loading skeletons handle offline/error states cleanly.

### Phase 8 — Meeting & Scope Agent (`Pending`)
- **Deliverables:** Project/Meeting endpoints, Gemini transcript & multimodal diagram extraction (`Confirmed` / `AI Interpretation` / `Assumption` / `Missing Info`), KB feasibility check, 3-point PERT estimate, immutable `ScopeVersion` baseline lock, `Added`/`Modified`/`Removed` diffing, and Markdown/PDF (`reportlab`) proposal export.
- **Exit Criteria:** End-to-end Workflow C executes and exports a valid PDF proposal plus accurate scope version diff.

### Phase 9 — Evaluation Harness (`Pending`)
- **Deliverables:** `evals/` CSV datasets and runner scripts for Knowledge Brain retrieval precision/citation grounding, Email triage accuracy, and Scope extraction completeness, wired to `/api/v1/evaluations`.
- **Exit Criteria:** Automated eval runner outputs repeatable metrics and stores `EvaluationRun` records in PostgreSQL.

### Phase 10 — Docker Compose & Scheduled Crawl (`Pending`)
- **Deliverables:** Production-ready `docker-compose.yml` (`db`, `backend`, `frontend`) with healthchecks and volumes + `.github/workflows/scheduled-crawl.yml`.
- **Exit Criteria:** Clean `docker compose up --build` boots all 3 services, runs Alembic migrations, and passes `/api/v1/health`; GitHub Actions crawl workflow validates `CRAWL_API_TOKEN` auth.

### Phase 11 — Production Audit & Release Sync (`Pending`)
- **Deliverables:** Security review (JWT, SSRF, prompt injection, secret masking), full regression suite run, updated `PROJECT_STATUS.md`, `CHANGELOG.md`, and `AI_LOG.md`.
- **Exit Criteria:** All tests, builds, and evaluation checks pass with complete traceability against `REQUIREMENTS.md`.
