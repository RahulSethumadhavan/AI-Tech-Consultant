# AI Engineering Log — AI Tech Consultant

This log captures key architectural decisions, model-routing choices, design constraints, and verification milestones across project phases.

---

## Entry 001 — Phase 0: Architecture, Traceability & Design System Baseline

- **Agent Role:** `architect-docs`
- **Scope:** Initial Phase 0 baseline documentation (`ARCHITECTURE.md`, `REQUIREMENTS.md`, `DESIGN.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, `AI_LOG.md`).
- **Decisions:**
  - **ADR-001:** Standardized on PostgreSQL 16 + `pgvector` `Vector(384)` HNSW + native `tsvector` GIN with Reciprocal Rank Fusion ($k=60$) as the single primary database (eliminating SQLite FTS5).
  - **AI Routing & Local Embeddings:** Gemini (`gemini-2.5-flash`) primary for RAG, Vision OCR, and Scope workflows; Groq (`llama-3.3-70b-versatile`) primary for Email triage/drafting and explicit fallback for non-vision text tasks; local `sentence-transformers` (`BAAI/bge-small-en-v1.5`) for private 384-dim embeddings.
  - **Design System:** Unslop + Denser AI 3-panel specification (`#2563EB`, `#1D4ED8`, `#F8FAFC`, `#FFFFFF`, `#0F172A`, `#64748B`, `#E2E8F0`, `#16A34A`, `#D97706`, `#DC2626`, `#F1F5F9`, `#FEF08A`).

---

## Entry 002 — Phases 1–10: Multi-Track Implementation Summary

- **Phase 1 (`frontend-shell`):** Built Next.js `15.2.3` App Router shell, Unslop UI primitives, Denser AI 3-panel `/knowledge` workspace, `/`, `/emails`, `/scope`, `/evaluations`, `/settings`, and typed API client; Phase 1 `tsc`, `lint`, and `next build` (9 routes) passed.
- **Phases 2–3 (`backend-core`):** Implemented FastAPI core, 23 SQLAlchemy 2.0 models, Alembic `0001_initial_schema.py`, JWT/SSRF/upload/prompt-injection guards, `GeminiClient`, `GroqClient`, and `AIProviderRouter` (`36 passed` in Phase 2–3 run).
- **Phase 4–5 (`knowledge-eng`):** Implemented `crawler.py`, `parser.py`, `embedder.py`, `retrieval.py` (`retrieve_evidence`), `ingestion.py`, `rag.py`, and `/api/v1/knowledge/*` (`12 passed` in `test_knowledge_pipeline.py`).
- **Phases 6 & 8 (`email-scope-eng`):** Implemented Email Assistant (8 categories: `How-to`, `Troubleshooting`, `Project requests`, `Refunds and cancellations`, `Complaints`, `Quote requests`, `Follow-ups`, `Other`; HITL approval streak tracking with zero auto-send) and Scope Agent (4 certainty buckets, KB feasibility guardrail, 3-point PERT, baseline lock & compare, DOCX/PDF export; `8 passed` in `test_email_and_scope.py`).
- **Phases 7, 9, 10 (`ops-evals-eng`):** Implemented `/api/v1/dashboard/summary`, `/api/v1/evaluations*`, 3 CSV datasets (`32` cases), `evals/run_evals.py`, `docker-compose.yml`, `frontend/Dockerfile`, and `.github/workflows/scheduled-crawl.yml` (`6 passed` in `test_dashboard_and_evals.py`; `32 / 32` offline eval pass).

---

## Entry 003 — Phase 11: Codebase & Documentation Synchronization

- **Agent Role:** `architect-docs`
- **Scope:** Added `README.md` and `EVALS.md`; updated `ARCHITECTURE.md`, `REQUIREMENTS.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, and `AI_LOG.md` to match verified files on disk.
- **Observed Verification on Disk:**
  - `backend\.venv\Scripts\pytest.exe -v` (inside `backend/`): **`62 passed, 2 warnings in 19.20s`**.
  - `evals/results/latest_eval.md`: **`32 / 32` passed** in `offline` mode (`98.50%` retrieval relevance, `100.00%` citation accuracy, `100.00%` abstention, `100.00%` email classification, `96.53%` requirement completeness, `0.095 ms` avg latency).
  - Host Docker Desktop is currently stopped (`docker info` exited `1`), noted accurately in `README.md` and `PROJECT_STATUS.md`.
