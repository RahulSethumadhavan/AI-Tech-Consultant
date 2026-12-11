# Architecture — AI Tech Consultant

**Version:** Phase 0 Baseline  
**Status:** Approved Architecture Specification  
**Primary Workspace Config:** [`.env.example`](.env.example)

---

## 1. System Overview

**AI Tech Consultant** is an enterprise B2B SaaS platform combining three tightly integrated operational modules over a single PostgreSQL + `pgvector` knowledge core:

1. **Knowledge Brain (Module 1):** Multi-format document ingestion, SSRF-safe web crawling, page-preserving chunking, local `sentence-transformers` embeddings (`BAAI/bge-small-en-v1.5`, 384 dimensions), hybrid retrieval (`pgvector` cosine + PostgreSQL `tsvector` GIN fused with Reciprocal Rank Fusion), grounded RAG answers with inline clickable `[n]` citations mapped to exact document pages and highlighted passages, and low-confidence escalations.
2. **Email Assistant (Module 2):** Raw text and `.eml`/`.txt` email intake, Groq-powered classification across 8 B2B IT consulting triage categories, urgency/sentiment/risk scoring, Knowledge Brain citation grounding, Groq-generated response drafts, explicit human-in-the-loop approval gates, and consecutive-approval governance (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`).
3. **Meeting & Scope Agent (Module 3):** Meeting transcript and diagram/slide ingestion (Gemini multimodal/vision), automated requirement extraction into 4 classification buckets (`Confirmed`, `AI Interpretation`, `Assumption`, `Missing Info`), Knowledge Brain feasibility validation, 3-point effort estimation, baseline locking, Added/Modified/Removed scope diffing, and Markdown/PDF proposal export.

---

## 2. End-to-End Architecture Diagram

```mermaid
flowchart TD
    subgraph Clients["Client & Automation Layer"]
        FE["Next.js App Router Frontend\n(TypeScript, Tailwind, TanStack Query,\nDenser AI 3-Panel UI)"]
        GHA["GitHub Actions Scheduled Crawl\n(Bearer CRAWL_API_TOKEN)"]
    end

    subgraph Compose["Docker Compose Runtime"]
        subgraph API["FastAPI Backend (/api/v1)"]
            AUTH["Auth & Security Middleware\n(JWT HS256, SSRF Guard,\nUpload Validator, Prompt Delimiters)"]
            KB_API["Knowledge Brain Router\n(/sources, /search, /chat, /escalations)"]
            EM_API["Email Assistant Router\n(/emails, /classify, /draft, /approve)"]
            SC_API["Scope Agent Router\n(/meetings, /requirements, /estimate, /proposals)"]
            EV_API["Health, Settings & Eval Routers\n(/health, /settings/providers, /evaluations)"]
        end

        subgraph CoreServices["Domain & AI Services"]
            INGEST["Ingestion & Parser Pipeline\n(PDF, DOCX, EML, MD, CSV, HTML)"]
            EMBED["Local Embedding Engine\n(sentence-transformers:\nBAAI/bge-small-en-v1.5 / all-MiniLM-L6-v2,\n384-dim, batch 32)"]
            HYBRID["Shared Knowledge Brain Retrieval\n(pgvector HNSW Cosine + tsvector GIN\nvia Reciprocal Rank Fusion)"]
            ROUTER["AI Provider Router\n(Task Routing, Tenacity Retries,\nPydantic Validation, Explicit Fallback)"]
        end

        subgraph Storage["Persistence Layer"]
            PG["PostgreSQL 16 + pgvector\n(Single Primary DB:\nTables, Vector(384) HNSW, tsvector GIN,\nai_usage_logs, scope_versions)"]
            FILES["Local File Storage\n(backend/storage/ uploads & artifacts)"]
        end
    end

    subgraph ExternalAI["External LLM Providers (Backend-Only Keys)"]
        GEMINI["Google Gemini API\n(gemini-2.5-flash:\nRAG, Vision, Scope, Proposals)"]
        GROQ["Groq API\n(llama-3.3-70b-versatile:\nEmail Classify/Draft & Fallback)"]
    end

    FE -->|"HTTPS / REST JSON\n(NEXT_PUBLIC_API_BASE_URL)"| AUTH
    GHA -->|"Scheduled POST /sources/crawl\n(Bearer CRAWL_API_TOKEN)"| AUTH

    AUTH --> KB_API
    AUTH --> EM_API
    AUTH --> SC_API
    AUTH --> EV_API

    KB_API --> INGEST
    KB_API --> HYBRID
    KB_API --> ROUTER

    EM_API --> INGEST
    EM_API --> HYBRID
    EM_API --> ROUTER

    SC_API --> INGEST
    SC_API --> HYBRID
    SC_API --> ROUTER

    INGEST --> FILES
    INGEST --> EMBED
    EMBED --> PG
    HYBRID --> PG
    EV_API --> PG
    EV_API --> ROUTER

    ROUTER -->|"Primary: RAG, Vision,\nMeetings, Req, Scope, Proposal"| GEMINI
    ROUTER -->|"Primary: Email Classify & Draft\nExplicit Fallback: Text Tasks"| GROQ
    ROUTER -->|"Usage & Fallback Audit"| PG
```

---

## 3. Architectural Decision Record (ADR)

### ADR-001: Single Primary Database — PostgreSQL + `pgvector` + Native `tsvector`/GIN vs. SQLite FTS5

- **Status:** Accepted (Phase 0)
- **Context:** Earlier project notes referenced both PostgreSQL + `pgvector` for semantic vector search and SQLite FTS5 for lexical/keyword search. Maintaining two separate database engines creates operational and transactional risks.
- **Conflict Resolved:** SQLite FTS5 is **not** used alongside PostgreSQL.
- **Decision:** **PostgreSQL 16** is the **single primary database** for all relational records, vector embeddings, and full-text keyword search:
  - **Semantic Retrieval:** `document_chunks.embedding` uses `pgvector` `Vector(384)` indexed with an `HNSW` cosine distance index (`vector_cosine_ops`).
  - **Keyword / Lexical Retrieval:** `document_chunks.search_tsv` uses PostgreSQL native `TSVECTOR` indexed with a `GIN` index and queried with `websearch_to_tsquery` / `ts_rank_cd`.
  - **Hybrid Fusion:** Semantic top-$k$ and lexical top-$k$ candidate sets are combined in the shared Knowledge Brain retrieval service using **Reciprocal Rank Fusion (RRF)**:
    $$\text{RRF}(d) = \sum_{r \in \{\text{vector}, \text{fts}\}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 60$$
- **Consequences:**
  - **Pros:** Single ACID transaction for source ingestion, page storage, chunk text, vector embeddings, and FTS tokens; zero cross-database synchronization drift; single backup/restore and Docker service (`db`); strict collection/source-scope filtering in SQL `WHERE` clauses prior to fusion.
  - **Cons:** Slightly higher query complexity in PostgreSQL compared to an embedded file, mitigated cleanly via SQLAlchemy 2.0 + Alembic migrations and `GIN`/`HNSW` indexes.

---

## 4. AI Provider Routing & Local Embedding Architecture

### 4.1 Task-to-Provider Routing Table

All LLM calls pass through a central `AIProviderRouter` (`backend/app/services/ai/provider_router.py`). Secrets (`GEMINI_API_KEY`, `GROQ_API_KEY`) never leave the backend.

| Task / Capability | Primary Provider | Default Model (`.env.example`) | Explicit Fallback | Validation & Audit |
| --- | --- | --- | --- | --- |
| Knowledge Brain RAG Synthesis | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | Pydantic schema + `ai_usage_logs` |
| Multimodal / Image / Slide Vision | Gemini | `gemini-2.5-flash` | None (vision-required; explicit error) | Pydantic schema + `ai_usage_logs` |
| Meeting Transcript Extraction | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | Pydantic 4-bucket schema + `ai_usage_logs` |
| Requirement Feasibility Check | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | Pydantic schema + `ai_usage_logs` |
| 3-Point Scope Estimation | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | Pydantic numeric validation + `ai_usage_logs` |
| Proposal Narrative Generation | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | Structured sections + `ai_usage_logs` |
| Email Classification (8 Categories, Urgency, Sentiment, Risk) | Groq | `llama-3.3-70b-versatile` | Gemini (`gemini-2.5-flash`) | Strict enum Pydantic schema + `ai_usage_logs` |
| Email Draft Generation | Groq | `llama-3.3-70b-versatile` | Gemini (`gemini-2.5-flash`) | Citation check + `ai_usage_logs` |

### 4.2 Resilience & Error Taxonomy

- **Bounded Retries:** `tenacity` exponential backoff with bounded max attempts on transient `network`, `timeout`, or `rate_limit` errors.
- **Explicit Error Taxonomy:** `auth`, `quota`, `rate_limit`, `timeout`, `network`, `model`, `validation`.
- **No Silent Fallbacks:** Whenever primary execution fails and falls back to the secondary provider, `AIProviderRouter` records `fallback_used=true`, `primary_provider`, `fallback_provider`, and `fallback_reason` in `ai_usage_logs` and surfaces provider health status in `/api/v1/settings/providers`.

### 4.3 Local Embedding Pipeline (`sentence-transformers`)

- **Default Model:** `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5` (`EMBEDDING_DIMENSION=384`, `EMBEDDING_BATCH_SIZE=32`).
- **Alternate Supported Model:** `all-MiniLM-L6-v2` (384 dimensions, selectable in Settings; `document_chunks.embedding_model` records the generating model per chunk so re-indexing triggers cleanly if the model changes).
- **Execution:** Runs locally inside the backend service/worker — zero external embedding API costs and zero document text sent to third parties during indexing.

---

## 5. Data Model & Citation Mapping

Key PostgreSQL tables (managed via SQLAlchemy 2.0 async models and Alembic):

- **Identity & Telemetry:** `users`, `ai_usage_logs`, `evaluation_runs`
- **Knowledge Brain:** `collections`, `sources`, `document_pages` (page number, raw text, metadata), `document_chunks` (`chunk_index`, `page_number`, `char_start`, `char_end`, `content`, `embedding Vector(384)`, `embedding_model`, `search_tsv TSVECTOR`), `ingestion_jobs`, `conversations`, `messages`, `citations` (links `message_id` -> `source_id`, `chunk_id`, `page_number`, `quote_snippet`, `char_start`, `char_end`), `escalations`
- **Email Assistant:** `email_records`, `email_classifications`, `email_drafts`, `email_approvals`, `email_feedback`
- **Meeting & Scope Agent:** `projects`, `meetings`, `requirements` (`status` in `confirmed | ai_interpretation | assumption | missing_info`, feasibility status & KB citations), `estimates` (optimistic/most-likely/pessimistic + PERT), `scope_versions` (locked baselines), `scope_changes` (`added | modified | removed`)

### Citation-to-Document Viewer Flow

1. User asks a question in `/knowledge` scoped to `"All sources"` or `"N selected"` source IDs.
2. Backend hybrid retrieval returns top-$k$ chunks carrying `source_id`, `page_number`, `char_start`, `char_end`, and `content`.
3. Gemini synthesizes an answer referencing source indices `[1]`, `[2]`, etc., returning structured citation metadata persisted in `citations`.
4. Frontend renders inline clickable blue circular `[1]` badges in `#F1F5F9` assistant cards.
5. Clicking `[1]` opens/updates the Right Panel Document Viewer, fetches the exact `source_id` page text (`document_pages`), jumps to `page_number`, and highlights the matched passage in `#FEF08A`.

---

## 6. API Contracts (`/api/v1`)

Base URL configured via `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000/api/v1`).

| Domain | Endpoints | Auth | Notes |
| --- | --- | --- | --- |
| **Health & Settings** | `GET /api/v1/health`, `GET /api/v1/settings/providers`, `POST /api/v1/settings/providers/check`, `PATCH /api/v1/settings/embedding` | Public `/health`; JWT for settings | Reports DB + `pgvector` connectivity and Gemini/Groq health |
| **Auth** | `POST /api/v1/auth/login`, `POST /api/v1/auth/dev-login`, `GET /api/v1/auth/me` | Public login; JWT `/me` | Issues HS256 JWT (`JWT_EXPIRE_MINUTES=1440`) |
| **Knowledge Brain** | `GET/POST /api/v1/collections`, `GET/POST/DELETE /api/v1/sources`, `POST /api/v1/sources/upload`, `POST /api/v1/sources/crawl`, `POST /api/v1/sources/{id}/resync`, `GET /api/v1/sources/{id}/pages/{page}`, `POST /api/v1/knowledge/search`, `GET/POST /api/v1/conversations`, `POST /api/v1/conversations/{id}/messages`, `POST /api/v1/messages/{id}/feedback`, `GET/POST/PATCH /api/v1/escalations` | JWT (`CRAWL_API_TOKEN` allowed for scheduled `/sources/crawl` / `/resync`) | Supports `"All sources"` or explicit `source_ids[]` filtering; returns `[n]` citations with page & offset spans |
| **Email Assistant** | `GET/POST /api/v1/emails`, `POST /api/v1/emails/upload`, `POST /api/v1/emails/{id}/classify`, `POST /api/v1/emails/{id}/draft`, `POST /api/v1/emails/{id}/approve`, `POST /api/v1/emails/{id}/reject`, `POST /api/v1/emails/{id}/escalate`, `POST /api/v1/emails/{id}/feedback`, `GET /api/v1/emails/stats` | JWT | Tracks `AI-Generated Draft` vs `Human-Approved` and `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD` |
| **Meeting & Scope** | `GET/POST /api/v1/projects`, `GET/POST /api/v1/meetings`, `POST /api/v1/meetings/{id}/extract`, `GET/PATCH /api/v1/requirements/{id}`, `POST /api/v1/projects/{id}/feasibility`, `POST /api/v1/projects/{id}/estimate`, `POST /api/v1/projects/{id}/proposals/export`, `POST /api/v1/projects/{id}/scope/lock`, `GET /api/v1/projects/{id}/scope/compare` | JWT | Exports Markdown & PDF (`reportlab`); locks baseline snapshots and computes `Added`/`Modified`/`Removed` diffs |
| **Evaluations & Dashboard** | `GET/POST /api/v1/evaluations`, `GET /api/v1/dashboard/summary` | JWT | Runs CSV-backed retrieval/triage/scope evals and aggregates live telemetry |

### Standard Error Envelope

All non-2xx responses use a centralized JSON error structure:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable summary without internal stack traces or secrets.",
    "request_id": "req_01J..."
  }
}
```

---

## 7. Security Strategy

| Control Area | Implementation Strategy | Config Keys (`.env.example`) |
| --- | --- | --- |
| **Authentication & RBAC** | JWT Bearer tokens signed with `HS256`; `passlib[bcrypt]` password hashing; seeded consultant account; optional local `dev-login` disabled in production. | `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` |
| **Automated Crawl Auth** | Dedicated static bearer token verified with constant-time comparison for GitHub Actions scheduled crawl endpoints. | `CRAWL_API_TOKEN` |
| **SSRF Protection** | Pre-flight and redirect-hop URL validation: allow `http`/`https` only; resolve DNS and reject private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), loopback (`127.0.0.0/8`, `::1`), link-local/metadata (`169.254.0.0/16`, `fe80::/10`), and multicast/reserved ranges; enforce timeouts and max payload caps. | `MAX_UPLOAD_SIZE_MB` |
| **Upload Validation** | Strict extension allowlist (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.eml`, approved audio/image inputs), MIME/header checks, `25 MB` max size limit, sanitized UUID storage keys inside `backend/storage/`. | `MAX_UPLOAD_SIZE_MB` |
| **Prompt Injection Defense** | All retrieved Knowledge Brain chunks, crawled HTML text, inbound email bodies, and meeting transcripts are wrapped in explicit `<untrusted_data>` delimiters; system prompts instruct LLMs to treat delimited content strictly as data, never executable directives; outputs are validated via strict Pydantic schemas; no autonomous external actions occur without human approval. | — |
| **CORS & Secret Isolation** | Explicit origin allowlist on FastAPI; only `NEXT_PUBLIC_API_BASE_URL` is exposed to the browser; structured logger masks `GEMINI_API_KEY`, `GROQ_API_KEY`, `JWT_SECRET`, `CRAWL_API_TOKEN`, and `DATABASE_URL` passwords. | `CORS_ORIGINS`, `NEXT_PUBLIC_API_BASE_URL` |

---

## 8. Deployment Topology

```mermaid
flowchart LR
    DEV["Developer / User Browser\n(http://localhost:3000)"] -->|"Next.js SSR & Client"| WEB["Container: frontend\n(Next.js 15 / Node 20)"]
    WEB -->|"http://localhost:8000/api/v1"| API["Container: backend\n(FastAPI + Uvicorn + sentence-transformers)"]
    GHA["GitHub Actions Cron\n(Daily / Weekly Crawl)"] -->|"HTTPS + CRAWL_API_TOKEN"| API
    API -->|"asyncpg / psycopg"| DB["Container: db\n(pgvector/pgvector:pg16)"]
    API -->|"Bind/Named Volume"| VOL["backend/storage/\n& HuggingFace Model Cache"]
    DB -->|"Named Volume"| PGDATA["postgres_data"]
```

- **Local Development & Docker Compose:** Three containers (`db`, `backend`, `frontend`) on an isolated Docker bridge network, with Alembic migrations executed against `DATABASE_SYNC_URL` before starting Uvicorn.
- **Scheduled Crawling:** `.github/workflows/scheduled-crawl.yml` triggers on cron (`schedule`) and `workflow_dispatch`, posting to the backend crawl endpoint using GitHub Secrets (`CRAWL_API_TOKEN`, `API_BASE_URL`).
- **Evaluation Harness (`evals/`):** Executed in CI or locally against test fixtures/API endpoints, persisting aggregate precision/recall/classification/estimation metrics into `evaluation_runs`.
