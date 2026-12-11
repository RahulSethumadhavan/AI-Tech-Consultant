# Architecture — AI Tech Consultant

**Version:** Phase 11 Synchronized Baseline  
**Status:** Verified Against Codebase (`backend/`, `frontend/`, `evals/`, `docker-compose.yml`, `.github/workflows/scheduled-crawl.yml`)  
**Primary Workspace Config:** [`.env.example`](.env.example)

---

## 1. System Overview

**AI Tech Consultant** is an enterprise B2B SaaS platform combining three operational modules over a single **PostgreSQL 16 + `pgvector` + native `tsvector`/GIN** knowledge core:

1. **Knowledge Brain (`backend/app/services/knowledge/`, `/knowledge`):** Multi-format document ingestion (PDF, DOCX, TXT, MD, CSV, images via Gemini Vision OCR), SSRF-guarded web/sitemap crawling (`robots.txt` aware, SHA-256 deduplicated), page-preserving chunking, local `sentence-transformers` embeddings (`BAAI/bge-small-en-v1.5` default, `all-MiniLM-L6-v2` selectable; 384 dimensions), hybrid retrieval (`pgvector` cosine + PostgreSQL `tsvector` GIN fused via Reciprocal Rank Fusion), grounded RAG answers with verified `[n]` citations mapped to exact `document_pages` and highlighted spans, and insufficient-evidence abstention + `Escalation` creation.
2. **Email Assistant (`backend/app/services/email/`, `/emails`):** Manual JSON and `.eml`/`.txt` email intake, Groq-powered classification across 8 categories (`How-to`, `Troubleshooting`, `Project requests`, `Refunds and cancellations`, `Complaints`, `Quote requests`, `Follow-ups`, `Other`) with urgency/sentiment/risk scoring, Knowledge Brain evidence retrieval (`retrieve_evidence`), Groq-generated draft responses, draft grounding validation, inline editing, explicit human-in-the-loop Approve/Reject/Regenerate/Escalate/Feedback actions, and per-category consecutive approval tracking (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`). Never auto-sends externally.
3. **Meeting & Scope Agent (`backend/app/services/scope/`, `/scope`):** `.txt`/`.md`/`.docx`/`.pdf` and raw transcript ingestion, Gemini extraction into 4 certainty buckets (`confirmed`, `ai_interpretation`, `assumption`, `missing_info`), Knowledge Brain feasibility assessment (`existing_config`, `existing_with_limitations`, `custom_development`, `requires_clarification`), 3-point PERT effort estimation, immutable `ScopeVersion` baseline locking, follow-up transcript diffing (`Added`/`Modified`/`Removed`), and real downloadable `.docx` (`python-docx`) / `.pdf` (`reportlab`) proposal export.

---

## 2. End-to-End Architecture Diagram

```mermaid
flowchart TD
    subgraph Clients["Client & Automation Layer"]
        FE["Next.js 15 App Router Frontend\n(TypeScript, Tailwind, TanStack Query,\nDenser AI 3-Panel UI, 6 Routes)"]
        GHA["GitHub Actions Scheduled Crawl\n(cron 0 2 * * * + workflow_dispatch,\nBearer CRAWL_API_TOKEN)"]
    end

    subgraph Compose["Docker Compose Runtime (docker-compose.yml)"]
        subgraph API["FastAPI Backend (/api/v1 — backend/app/api/v1/router.py)"]
            AUTH["Core Security & Auth\n(JWT HS256, verify_crawl_token,\nSSRF Guard, Upload Validator,\nwrap_untrusted_evidence)"]
            KB_API["Knowledge Router (/knowledge)\n(/query, /sources, /collections,\n/ingestion/run, /documents, /escalations)"]
            EM_API["Email Router (/emails)\n(/analyze, /stats, /draft,\n/approve, /reject, /escalate)"]
            SC_API["Scope Router (/scope)\n(/meetings, /projects, /current,\n/versions/approve, /compare, /export)"]
            SYS_API["System Routers\n(/health, /auth/*, /settings/providers,\n/dashboard/summary, /evaluations)"]
        end

        subgraph CoreServices["Domain & AI Services (backend/app/services/)"]
            INGEST["Crawler & Parser Pipeline\n(crawler.py, parser.py, ingestion.py)"]
            EMBED["LocalEmbedder\n(sentence-transformers:\nBAAI/bge-small-en-v1.5 / all-MiniLM-L6-v2,\n384-dim, batch 32)"]
            HYBRID["Shared Hybrid Retrieval\n(retrieval.py: retrieve_evidence\npgvector HNSW + tsvector GIN -> RRF k=60)"]
            ROUTER["AIProviderRouter\n(provider_router.py: Tenacity Retries,\nPydantic Validation, Explicit Fallback)"]
            ES_SVC["EmailAssistantService & ScopeAgentService\n(assistant.py, agent.py, exporter.py)"]
        end

        subgraph Storage["Persistence Layer"]
            PG["PostgreSQL 16 + pgvector\n(pgvector/pgvector:pg16 — 23 Tables,\nVector(384) HNSW, tsvector GIN,\nai_usage_logs, evaluation_runs)"]
            FILES["Storage & Model Volumes\n(backend_storage + hf_cache)"]
        end
    end

    subgraph ExternalAI["External LLM Providers (Backend-Only Keys)"]
        GEMINI["Google Gemini API\n(gemini-2.5-flash:\nRAG, Vision OCR, Meeting, Req,\nFeasibility, Scope, Proposal)"]
        GROQ["Groq API\n(llama-3.3-70b-versatile:\nEmail Classify/Draft & Explicit Fallback)"]
    end

    FE -->|"REST JSON / FormData\n(NEXT_PUBLIC_API_BASE_URL)"| AUTH
    GHA -->|"POST /api/v1/knowledge/ingestion/run\n(Authorization: Bearer CRAWL_API_TOKEN)"| AUTH

    AUTH --> KB_API
    AUTH --> EM_API
    AUTH --> SC_API
    AUTH --> SYS_API

    KB_API --> INGEST
    KB_API --> HYBRID
    KB_API --> ROUTER

    EM_API --> ES_SVC
    SC_API --> ES_SVC
    ES_SVC --> HYBRID
    ES_SVC --> ROUTER

    INGEST --> FILES
    INGEST --> EMBED
    EMBED --> PG
    HYBRID --> PG
    SYS_API --> PG
    SYS_API --> ROUTER

    ROUTER -->|"Primary: RAG, Vision OCR,\nMeetings, Req, Scope, Proposal"| GEMINI
    ROUTER -->|"Primary: Email Classify & Draft\nFallback: Non-Vision Text Tasks"| GROQ
    ROUTER -->|"Usage & Fallback Audit"| PG
```

---

## 3. Architectural Decision Record (ADR)

### ADR-001: Single Primary Database — PostgreSQL 16 + `pgvector` + Native `tsvector`/GIN vs. SQLite FTS5

- **Status:** Accepted & Implemented (`backend/alembic/versions/0001_initial_schema.py`)
- **Context:** Earlier project notes referenced both PostgreSQL + `pgvector` for semantic vector search and SQLite FTS5 for lexical/keyword search. Maintaining two separate database engines creates dual-write drift, split transactions, and backup synchronization risks.
- **Decision:** **PostgreSQL 16** (`pgvector/pgvector:pg16`) is the **single primary database** for all 23 relational tables, vector embeddings, and full-text keyword search:
  - **Semantic Retrieval:** `document_chunks.embedding` uses `pgvector` `Vector(384)` indexed with an `HNSW` cosine distance index (`vector_cosine_ops`).
  - **Keyword / Lexical Retrieval:** `document_chunks.search_tsv` uses PostgreSQL native `TSVECTOR` indexed with a `GIN` index and queried with `websearch_to_tsquery` + `ts_rank_cd`.
  - **Hybrid Fusion:** `reciprocal_rank_fusion` in `backend/app/services/knowledge/retrieval.py` fuses vector hits and keyword hits using **Reciprocal Rank Fusion (RRF, $k = 60$)** and returns `RetrievedEvidence` objects shared across Knowledge Brain, Email Assistant, and Scope Agent.
  - **No SQLite FTS5:** No separate SQLite database is deployed or synchronized.

---

## 4. AI Provider Routing & Local Embedding Architecture

### 4.1 Central Task Routing Table (`backend/app/services/ai/types.py`)

All LLM invocations route through `AIProviderRouter` (`backend/app/services/ai/provider_router.py`). API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`) remain strictly server-side.

| `AITaskType` | Primary Provider | Default Model | Fallback Provider | `allow_fallback` |
| --- | --- | --- | --- | --- |
| `email_classify` | Groq | `llama-3.3-70b-versatile` | Gemini (`gemini-2.5-flash`) | `True` |
| `email_draft` | Groq | `llama-3.3-70b-versatile` | Gemini (`gemini-2.5-flash`) | `True` |
| `rag_qa` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |
| `vision_ocr` | Gemini | `gemini-2.5-flash` | `None` | `False` |
| `meeting_summary` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |
| `requirement_extraction` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |
| `feasibility_assessment` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |
| `scope_estimation` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |
| `proposal_generation` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |
| `general_text` | Gemini | `gemini-2.5-flash` | Groq (`llama-3.3-70b-versatile`) | `True` |

### 4.2 Resilience, Error Taxonomy & Explicit Fallbacks

- **Error Taxonomy (`AIErrorCategory`):** `quota`, `network`, `auth`, `timeout`, `model`, `validation`, `config`, `unknown`.
- **Bounded Retries:** Retryable categories (`network`, `timeout`, `quota`) use `tenacity` `AsyncRetrying` with `stop_after_attempt` and exponential backoff.
- **No Silent Fallbacks:** If primary execution fails and `allow_fallback=True`, `AIProviderRouter` invokes the fallback provider and persists `fallback_used=True`, `primary_provider`, `fallback_provider`, `fallback_reason`, latency, and token usage to `ai_usage_logs`.

### 4.3 Local Embedding Pipeline (`backend/app/services/knowledge/embedder.py`)

- **Models:** `BAAI/bge-small-en-v1.5` (default, 384-dim) and `sentence-transformers/all-MiniLM-L6-v2` (384-dim), batch size `EMBEDDING_BATCH_SIZE=32`.
- **Re-indexing:** `document_chunks.embedding_model` records the generating model per chunk; `POST /api/v1/knowledge/reindex` re-embeds chunks cleanly when switching models.

---

## 5. Data Model (23 Tables in `backend/app/models/`)

- **Identity & Telemetry:** `users`, `ai_usage_logs`, `evaluation_runs`
- **Knowledge Brain:** `collections`, `sources`, `document_pages`, `document_chunks` (`Vector(384)` HNSW + `TSVECTOR` GIN), `ingestion_jobs`, `conversations`, `messages`, `citations`, `escalations`
- **Email Assistant:** `email_records`, `email_classifications`, `email_drafts`, `email_approvals`, `email_feedback`
- **Meeting & Scope Agent:** `projects`, `meetings`, `requirements`, `estimates`, `scope_versions`, `scope_changes`

---

## 6. Implemented API Contracts (`/api/v1`)

All routers are aggregated in [`backend/app/api/v1/router.py`](backend/app/api/v1/router.py) under `API_V1_PREFIX=/api/v1`:

| Router File | Prefix | Implemented Endpoints |
| --- | --- | --- |
| `health.py` | `/` | `GET /api/v1/health` |
| `auth.py` | `/auth` | `POST /api/v1/auth/login`, `POST /api/v1/auth/dev-login`, `GET /api/v1/auth/me` |
| `settings.py` | `/settings` | `GET /api/v1/settings/providers`, `POST /api/v1/settings/providers/check` |
| `knowledge.py` | `/knowledge` | `POST /api/v1/knowledge/query`, `GET /api/v1/knowledge/conversations`, `GET /api/v1/knowledge/conversations/{conversation_id}/messages`, `POST /api/v1/knowledge/messages/{message_id}/feedback`, `POST/GET /api/v1/knowledge/sources`, `DELETE /api/v1/knowledge/sources/{source_id}`, `GET/POST /api/v1/knowledge/collections`, `POST /api/v1/knowledge/ingestion/run`, `GET /api/v1/knowledge/ingestion/status`, `POST /api/v1/knowledge/reindex`, `GET /api/v1/knowledge/documents/{document_id}`, `GET /api/v1/knowledge/documents/{document_id}/pages`, `GET /api/v1/knowledge/documents/{document_id}/file`, `GET /api/v1/knowledge/escalations`, `POST /api/v1/knowledge/escalations/{escalation_id}/resolve` |
| `emails.py` | `/emails` | `POST /api/v1/emails/analyze`, `GET /api/v1/emails/stats`, `GET /api/v1/emails`, `GET /api/v1/emails/{email_id}`, `PUT /api/v1/emails/{email_id}/draft`, `POST /api/v1/emails/{email_id}/approve`, `POST /api/v1/emails/{email_id}/reject`, `POST /api/v1/emails/{email_id}/regenerate`, `POST /api/v1/emails/{email_id}/escalate`, `POST /api/v1/emails/{email_id}/feedback` |
| `scope.py` | `/scope` | `POST /api/v1/scope/meetings`, `GET /api/v1/scope/projects`, `GET /api/v1/scope/current`, `GET /api/v1/scope/projects/{project_id}`, `POST /api/v1/scope/projects/{project_id}/versions/{version_id}/approve`, `POST /api/v1/scope/projects/{project_id}/compare`, `GET /api/v1/scope/projects/{project_id}/versions/{version_id}/export?format=docx|pdf` |
| `dashboard.py` | `/dashboard` | `GET /api/v1/dashboard/summary` |
| `evaluations.py` | `/evaluations` | `GET /api/v1/evaluations`, `POST /api/v1/evaluations/run` |

---

## 7. Security Strategy (`backend/app/core/security.py`)

| Control Area | Implementation | Config Keys (`.env.example`) |
| --- | --- | --- |
| **JWT & Passwords** | `pyjwt` (`HS256`), `passlib[bcrypt]`, seeded default consultant, dev-login gated by `ENABLE_DEV_LOGIN` & environment | `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` |
| **Scheduled Crawl Auth** | `verify_crawl_token` constant-time Bearer validation (`POST /api/v1/knowledge/ingestion/run` accepts JWT or `CRAWL_API_TOKEN`) | `CRAWL_API_TOKEN` |
| **SSRF Guard** | `validate_crawl_url` enforces `http`/`https` schemes, rejects userinfo/`.internal`/`.local`, resolves DNS and blocks private/loopback/link-local/multicast/reserved IPs on initial request and per redirect hop | — |
| **Upload Validation** | Extension/MIME check, `MAX_UPLOAD_SIZE_MB=25` cap, path-traversal-safe `sanitize_filename` keys under `backend/storage/` | `MAX_UPLOAD_SIZE_MB` |
| **Prompt Injection Defense** | `wrap_untrusted_evidence` neutralizes closing tags and wraps untrusted chunks, emails, and transcripts before LLM calls | — |
| **Secret Masking & CORS** | `mask_secrets` redacts API keys, Bearer tokens, and DB passwords in structured JSON logs; CORS restricted to `CORS_ORIGINS` | `CORS_ORIGINS`, `NEXT_PUBLIC_API_BASE_URL` |

---

## 8. Deployment Topology (`docker-compose.yml` & `.github/workflows/scheduled-crawl.yml`)

```mermaid
flowchart LR
    DEV["Browser\n(http://localhost:3000)"] -->|"Next.js App"| WEB["Container: atc-frontend\n(node:20-alpine, port 3000)"]
    WEB -->|"NEXT_PUBLIC_API_BASE_URL\n(http://localhost:8000/api/v1)"| API["Container: atc-backend\n(python:3.12-slim, port 8000)"]
    GHA["GitHub Actions\n(cron 0 2 * * *)"] -->|"POST /api/v1/knowledge/ingestion/run\n(Bearer CRAWL_API_TOKEN)"| API
    API -->|"asyncpg / psycopg"| DB["Container: atc-postgres\n(pgvector/pgvector:pg16, port 5432)"]
    API -->|"Volumes"| VOL["backend_storage + hf_cache\n+ ./evals:/app/evals:ro"]
    DB -->|"Volume"| PGDATA["pgdata"]
```
