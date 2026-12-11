# Project Status — AI Tech Consultant

**Current Phase:** Phase 0 — Architecture, Requirements & Design Baseline  
**Repository Baseline Commit:** `55daa8a` (`chore: initialize repository with env template and storage placeholder`)  
**Last Updated:** Phase 0 Baseline

---

## 1. Executive Summary

The repository has been initialized with baseline environment configuration ([`.env.example`](.env.example)), ignore rules ([`.gitignore`](.gitignore)), and the local upload storage placeholder (`backend/storage/.gitkeep`). Phase 0 establishes the complete root architectural, requirement traceability, design system, and roadmap documentation before full application delivery across Phases 1–11.

---

## 2. Phase Completion Snapshot

| Phase | Track | Status | Summary |
| --- | --- | --- | --- |
| **Phase 0** | Root Documentation & Architecture Baseline | **Completed** | Authored `ARCHITECTURE.md`, `REQUIREMENTS.md`, `DESIGN.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, `AI_LOG.md` aligned with `.env.example`. |
| **Phase 1** | Frontend Shell & Denser AI 3-Panel UI (`frontend/`) | **In Progress** | Next.js App Router shell, Unslop design tokens, UI primitives, `/knowledge` 3-panel layout, `/emails`, `/scope`, `/evaluations`, `/settings`, and typed API client. |
| **Phase 2** | Backend Core, DB Schema & Security (`backend/`) | **In Progress** | FastAPI core, SQLAlchemy 2.0 async models, Alembic initial migration (`pgvector` + `tsvector`), JWT/SSRF/upload/prompt-injection security primitives. |
| **Phase 3** | AI Provider Router (`backend/app/services/ai/`) | **In Progress** | Gemini + Groq clients, central task router, `tenacity` retries, explicit fallback logging to `ai_usage_logs`, and provider health endpoints. |
| **Phase 4** | Knowledge Ingestion & Local Embeddings | **Pending** | Document parsers (PDF/DOCX/TXT/MD/CSV), SSRF-safe web crawler, page-preserving chunking, and local `sentence-transformers` (`BAAI/bge-small-en-v1.5`). |
| **Phase 5** | Hybrid Retrieval, RAG & Escalations | **Pending** | `pgvector` HNSW + PostgreSQL `tsvector` GIN with Reciprocal Rank Fusion (RRF), grounded Gemini Q&A, `[n]` citation span mapping, and escalations. |
| **Phase 6** | Email Assistant (Groq Triage & Approval Gate) | **Pending** | `.eml`/text intake, 8-category Groq classification, KB-grounded drafting, human approval gate, and `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5` tracking. |
| **Phase 7** | Frontend–Backend Integration & Live Telemetry | **Pending** | Connect all Next.js routes to live FastAPI `/api/v1` endpoints and replace dashboard sample notices with live PostgreSQL telemetry. |
| **Phase 8** | Meeting & Scope Agent | **Pending** | Transcript/Vision requirement extraction (4 buckets), KB feasibility check, 3-point estimation, baseline locking & diffing, and Markdown/PDF proposal export. |
| **Phase 9** | Evaluation Harness (`evals/`) | **Pending** | CSV-driven retrieval, email triage, and scope estimation benchmarks persisted to `evaluation_runs`. |
| **Phase 10** | Docker Compose & GitHub Actions Scheduled Crawl | **Pending** | Multi-container orchestration (`db`, `backend`, `frontend`) and scheduled crawl workflow using `CRAWL_API_TOKEN`. |
| **Phase 11** | Production Audit & Final Documentation Sync | **Pending** | End-to-end verification, security checklist review, and final release documentation sync. |

---

## 3. Baseline Artifacts Present at Root

- [`.env.example`](.env.example) — Database, Gemini/Groq, local `sentence-transformers`, JWT/crawl security, email threshold, and frontend public API URL keys.
- [`.gitignore`](.gitignore) — Excludes `.env`, Python caches/venvs, `frontend/node_modules`/`.next`, and runtime uploads in `backend/storage/*`.
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — End-to-end Mermaid system diagram, ADR-001 (PostgreSQL `pgvector` + `tsvector`/GIN vs SQLite FTS5), API contracts, security strategy, and deployment topology.
- [`REQUIREMENTS.md`](REQUIREMENTS.md) — Full traceability matrix (Module 1: 22 capabilities, Module 2: 18 capabilities + 8 categories, Module 3: 20 capabilities, Tech Stack, Security, Performance, Workflows A–D).
- [`DESIGN.md`](DESIGN.md) — Unslop + Denser AI visual specification, exact hex tokens, 4px spacing grid, typography, nested radii, and 3-panel Knowledge Brain interaction contract.
- [`ROADMAP.md`](ROADMAP.md) — Phases 0–11 execution plan and exit criteria.
- [`CHANGELOG.md`](CHANGELOG.md) — Release and milestone log.
- [`AI_LOG.md`](AI_LOG.md) — Architectural and engineering decision audit log.

---

## 4. Open Risks & Dependencies

1. **API Credentials:** Live LLM inference requires populating `GEMINI_API_KEY` and `GROQ_API_KEY` in a local `.env` file (not committed). Mocked provider tests cover CI without live keys.
2. **Database Extensions:** Local/Docker PostgreSQL instances must use the `pgvector/pgvector:pg16` image (or have the `vector` extension installed) for Phase 2 Alembic migrations.
3. **Local Embedding Model Cache:** First backend run with `sentence-transformers` (`BAAI/bge-small-en-v1.5`) downloads weights (~130 MB) unless pre-cached in the Docker volume.
