# Requirements & Traceability Matrix — AI Tech Consultant

**Version:** Phase 0 Baseline  
**Purpose:** Complete requirement-to-implementation traceability across Module 1 (Knowledge Brain), Module 2 (Email Assistant), Module 3 (Meeting & Scope Agent), Tech Stack, Security, Performance, and End-to-End Workflows A–D.

> **Status Legend (Phase 0 Baseline):**
> - `Planned (Phase N)` — Scoped in `ROADMAP.md` for upcoming build phase.
> - `In Progress (Phase 1 / 2-3)` — Active parallel build track started after Phase 0 baseline.
> - `Baseline Defined (Phase 0)` — Architectural & configuration contract locked in Phase 0.

---

## 1. Module 1 — Knowledge Brain (22 Capabilities)

| ID | Capability | Backend Target (Router / Service / Model) | Frontend Target (Route / Component) | Verification / Test | Baseline Status |
| --- | --- | --- | --- | --- | --- |
| **M1-01** | Multi-format document upload (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`) | `POST /api/v1/sources/upload`, parser pipeline, `Source`, `IngestionJob` | `/knowledge` Left Panel Add Source dialog | Unit tests for parsers + upload endpoint test | Planned (Phase 4) |
| **M1-02** | Web URL crawling & HTML text extraction | `POST /api/v1/sources/crawl`, `selectolax`/`beautifulsoup4`, SSRF guard | `/knowledge` Add Source URL tab | SSRF + crawler unit/integration tests | Planned (Phase 4) |
| **M1-03** | Scheduled automated recrawl via GitHub Actions | `POST /api/v1/sources/{id}/resync` + `CRAWL_API_TOKEN` auth | `/settings` Crawl Settings & schedule status | Auth token test + workflow lint | Planned (Phase 10) |
| **M1-04** | Page-level text extraction & persistent page storage | `DocumentPage` (`source_id`, `page_number`, `content`) | `/knowledge` Right Panel Document Viewer | Page fidelity test across PDF/DOCX/TXT | Planned (Phase 4) |
| **M1-05** | Deterministic chunking with overlap, page numbers & character offsets | Chunking service, `DocumentChunk` (`page_number`, `char_start`, `char_end`) | `/knowledge` source chunk counts & viewer jump | Chunk boundary & offset unit tests | Planned (Phase 4) |
| **M1-06** | Local dense vector embeddings via `sentence-transformers` | `BAAI/bge-small-en-v1.5` (default) / `all-MiniLM-L6-v2` (`Vector(384)`, `EMBEDDING_BATCH_SIZE=32`) | `/settings` Embedding Model selector | Embedding dimension & batch tests | Planned (Phase 4) |
| **M1-07** | Semantic similarity search using `pgvector` HNSW cosine index | `DocumentChunk.embedding` HNSW index, retrieval service | `/knowledge` Search & RAG pipeline | `pgvector` cosine query integration test | Planned (Phase 5) |
| **M1-08** | Lexical full-text search using PostgreSQL native `tsvector` + GIN | `DocumentChunk.search_tsv` (`TSVECTOR` + `GIN`), `websearch_to_tsquery` | `/knowledge` Search & RAG pipeline | PostgreSQL FTS query test | Planned (Phase 5) |
| **M1-09** | Hybrid retrieval via Reciprocal Rank Fusion (RRF, $k=60$) | Shared Knowledge Brain retrieval service (`semantic` + `tsvector` fusion) | `/knowledge`, `/emails`, `/scope` shared retrieval | Retrieval precision/recall evals (`evals/`) | Planned (Phase 5) |
| **M1-10** | Collection & source-scope filtering (`All sources` vs `N selected`) | `Collection`, `source_ids[]` filter in SQL `WHERE` before RRF | `/knowledge` Left Panel checkboxes + Composer scope selector | Scoped retrieval integration test | Planned (Phase 5) |
| **M1-11** | Grounded RAG answer synthesis via Gemini | `POST /api/v1/conversations/{id}/messages`, `AIProviderRouter` (`gemini-2.5-flash`) | `/knowledge` Center Panel `#F1F5F9` assistant cards | Mocked Gemini RAG + schema tests | Planned (Phase 5) |
| **M1-12** | Inline numbered citations `[1][2]` persisted with source/page spans | `Citation` (`message_id`, `source_id`, `chunk_id`, `page_number`, `quote_snippet`, `char_start`, `char_end`) | `/knowledge` clickable blue circular `[n]` badges | Citation alignment & serialization tests | Planned (Phase 5) |
| **M1-13** | Citation click-to-jump Document Viewer with `#FEF08A` passage highlight | `GET /api/v1/sources/{id}/pages/{page}` | `/knowledge` Right Panel paper sheet + amber highlight | UI interaction & page-jump test | In Progress (Phase 1 UI) / Phase 5 API |
| **M1-14** | In-document search, zoom (`-/92%/+`), and page navigation (`< input / total >`) | `GET /api/v1/sources/{id}/pages/{page}` + query support | `/knowledge` Right Panel Document Viewer toolbar | Frontend component state tests | In Progress (Phase 1 UI) |
| **M1-15** | Multi-turn conversation threads & search history | `Conversation`, `Message`, `GET/POST /api/v1/conversations` | `/knowledge` Center Panel utility rail & message stream | Conversation persistence integration test | Planned (Phase 5) |
| **M1-16** | Answer feedback (thumbs up/down), copy & regenerate actions | `POST /api/v1/messages/{id}/feedback`, regenerate endpoint | `/knowledge` assistant card action bar | Feedback & regeneration API tests | Planned (Phase 5) |
| **M1-17** | Low-confidence & missing-knowledge detection | Retrieval score/grounding check in RAG service | `/knowledge` low-confidence indicator banner | Confidence threshold unit test | Planned (Phase 5) |
| **M1-18** | Escalation workflow for unanswered or low-confidence queries | `Escalation`, `GET/POST/PATCH /api/v1/escalations` | App Shell header escalation badge + escalation action | Escalation lifecycle integration test | Planned (Phase 5) |
| **M1-19** | Asynchronous ingestion job lifecycle tracking (`pending`, `processing`, `ready`, `failed`) | `IngestionJob`, `Source.status` | `/knowledge` Left Panel status dot (`#16A34A` / `#D97706` / `#DC2626`) | Job state transition tests | Planned (Phase 4) |
| **M1-20** | Collection organization & source lifecycle management (resync, delete) | `Collection`, `POST /sources/{id}/resync`, `DELETE /sources/{id}` | `/knowledge` Left Panel filter & source actions | Cascade delete & resync tests | Planned (Phase 4) |
| **M1-21** | Knowledge usage telemetry (Storage MB, Indexed Pages, Total Queries) | Aggregation query over `Source`, `DocumentPage`, `Message` | `/knowledge` Left Panel bottom usage telemetry & `/` KPI | Telemetry aggregation test | Planned (Phase 7) |
| **M1-22** | Left/Center/Right 3-panel collapse, resize & composer utility rail | — | `/knowledge` Denser AI 3-panel workspace | Responsive layout & TypeScript build | In Progress (Phase 1) |

---

## 2. Module 2 — Email Assistant (18 Capabilities + 8 Categories)

### 2.1 Capabilities (`M2-01` – `M2-18`)

| ID | Capability | Backend Target (Router / Service / Model) | Frontend Target (Route / Component) | Verification / Test | Baseline Status |
| --- | --- | --- | --- | --- | --- |
| **M2-01** | Manual email intake form (sender, subject, body) | `POST /api/v1/emails`, `EmailRecord` | `/emails` Intake form | Email creation schema & API test | Planned (Phase 6) |
| **M2-02** | `.eml` / `.txt` email file upload & header/body parsing | `POST /api/v1/emails/upload`, Python `email` stdlib parser | `/emails` `.eml`/`.txt` upload dropzone | EML parser unit test | Planned (Phase 6) |
| **M2-03** | Built-in sample email loader for rapid triage testing | Sample fixture endpoint or client preset | `/emails` Sample loader action | Frontend/API sample load test | In Progress (Phase 1 UI) / Phase 6 API |
| **M2-04** | Filterable email triage queue & lifecycle status | `GET /api/v1/emails`, `EmailRecord.status` | `/emails` Email queue list | Queue filtering & pagination test | Planned (Phase 6) |
| **M2-05** | Automated 8-category classification via Groq (`llama-3.3-70b-versatile`) | `POST /api/v1/emails/{id}/classify`, `AIProviderRouter`, `EmailClassification` | `/emails` Category badge | Mocked Groq enum schema test | Planned (Phase 6) |
| **M2-06** | Urgency scoring (`Low`, `Medium`, `High`, `Critical`) | `EmailClassification.urgency` | `/emails` Urgency semantic badge | Classifier schema validation test | Planned (Phase 6) |
| **M2-07** | Sentiment analysis (`Positive`, `Neutral`, `Frustrated`, `Negative`) | `EmailClassification.sentiment` | `/emails` Sentiment badge | Classifier schema validation test | Planned (Phase 6) |
| **M2-08** | Commercial / security / SLA risk flag detection | `EmailClassification.risk_flags` | `/emails` Risk badge & alert banner | Risk flag extraction test | Planned (Phase 6) |
| **M2-09** | Shared Knowledge Brain retrieval for email context | Shared RRF retrieval queried from email subject + body | `/emails` Supporting KB citations section | Email-to-KB grounding test | Planned (Phase 6) |
| **M2-10** | Clickable Knowledge Brain citations inside email workspace | `EmailDraft.citations` linked to `Source` & `page_number` | `/emails` clickable citation drawer/preview | Citation link verification | Planned (Phase 6) |
| **M2-11** | KB-grounded draft generation via Groq (`llama-3.3-70b-versatile`) | `POST /api/v1/emails/{id}/draft`, `EmailDraft` | `/emails` Editable draft pane | Draft generation & prompt-delimiter test | Planned (Phase 6) |
| **M2-12** | Explicit state labeling: `"AI-Generated Draft"` vs `"Human-Approved"` | `EmailDraft.status` (`ai_draft`, `human_approved`, `rejected`) | `/emails` Draft state pill | State machine unit test | Planned (Phase 6) |
| **M2-13** | Inline human editing of generated email draft prior to approval | `PATCH /api/v1/emails/{id}/draft` or edit payload on approve | `/emails` Controlled draft editor | Edit-and-approve persistence test | Planned (Phase 6) |
| **M2-14** | Explicit Human-in-the-Loop Approve & Reject actions | `POST /api/v1/emails/{id}/approve`, `/reject`, `EmailApproval` | `/emails` Approve / Reject buttons | Approval audit record test | Planned (Phase 6) |
| **M2-15** | Draft regeneration with optional consultant guidance | `POST /api/v1/emails/{id}/draft` (with `guidance`) | `/emails` Regenerate button + guidance input | Regeneration version increment test | Planned (Phase 6) |
| **M2-16** | Escalation from Email Assistant to `Escalation` queue | `POST /api/v1/emails/{id}/escalate`, `Escalation` | `/emails` Escalate action + App Shell badge | Escalation creation test | Planned (Phase 6) |
| **M2-17** | Post-decision reviewer feedback capture | `POST /api/v1/emails/{id}/feedback`, `EmailFeedback` | `/emails` Feedback reason modal/input | Feedback persistence test | Planned (Phase 6) |
| **M2-18** | Consecutive approval governance tracking (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`) | `GET /api/v1/emails/stats`, streak counter reset on reject/major edit | `/emails` Approval stats & streak indicator | Streak increment/reset unit tests | Planned (Phase 6) |

### 2.2 Eight Triage Categories (`M2-CAT-01` – `M2-CAT-08`)

| ID | Category Identifier | Description & Routing Intent | UI Badge Token |
| --- | --- | --- | --- |
| **M2-CAT-01** | `technical_support` | Architecture, runtime, configuration, or troubleshooting questions | Neutral / Blue |
| **M2-CAT-02** | `presales_scoping` | New project inquiries, RFP requests, architecture discovery, or SOW scoping | Primary Blue (`#2563EB`) |
| **M2-CAT-03** | `incident_bug` | Production outages, defects, SLA breaches, or urgent regressions | Error (`#DC2626`) / Warning (`#D97706`) |
| **M2-CAT-04** | `security_compliance` | SOC 2, ISO 27001, GDPR, penetration testing, IAM, or data residency inquiries | Warning (`#D97706`) |
| **M2-CAT-05** | `billing_commercial` | Invoicing, contract renewals, seat licensing, or procurement terms | Neutral (`#64748B`) |
| **M2-CAT-06** | `integration_api` | Webhook, SSO/SAML, REST API, SDK, or third-party connector requests | Neutral / Blue |
| **M2-CAT-07** | `feature_roadmap` | Enhancement requests, capability gaps, or product roadmap timelines | Neutral (`#64748B`) |
| **M2-CAT-08** | `general_admin` | Scheduling, introductions, follow-ups, or uncategorized correspondence | Neutral (`#64748B`) |

---

## 3. Module 3 — Meeting & Scope Agent (20 Capabilities)

| ID | Capability | Backend Target (Router / Service / Model) | Frontend Target (Route / Component) | Verification / Test | Baseline Status |
| --- | --- | --- | --- | --- | --- |
| **M3-01** | Project container creation & client metadata management | `GET/POST /api/v1/projects`, `Project` | `/scope` Project selector & header | Project CRUD API test | Planned (Phase 8) |
| **M3-02** | Meeting transcript upload & paste (`.txt`, `.md`, `.vtt`) | `POST /api/v1/meetings`, `Meeting` | `/scope` Transcript upload & intake | Transcript ingestion test | Planned (Phase 8) |
| **M3-03** | Interactive transcript viewer linked to extracted items | `GET /api/v1/meetings/{id}` | `/scope` Transcript viewer pane | UI rendering & state test | In Progress (Phase 1 UI) / Phase 8 API |
| **M3-04** | Multimodal/Vision analysis for whiteboard diagrams & slides | Gemini Vision via `AIProviderRouter` (`gemini-2.5-flash`) | `/scope` Diagram/slide attachment upload | Mocked Gemini Vision test | Planned (Phase 8) |
| **M3-05** | Automated requirement extraction from transcripts | `POST /api/v1/meetings/{id}/extract`, `Requirement` | `/scope` Extract Requirements action | Structured JSON extraction test | Planned (Phase 8) |
| **M3-06** | Requirement classification: `Confirmed` | `Requirement.category = "confirmed"` | `/scope` Grouped Requirements table (`#16A34A` badge) | Enum validation test | Planned (Phase 8) |
| **M3-07** | Requirement classification: `AI Interpretation` | `Requirement.category = "ai_interpretation"` | `/scope` Grouped Requirements table (`#2563EB` badge) | Enum validation test | Planned (Phase 8) |
| **M3-08** | Requirement classification: `Assumption` | `Requirement.category = "assumption"` | `/scope` Grouped Requirements table (`#D97706` badge) | Enum validation test | Planned (Phase 8) |
| **M3-09** | Requirement classification: `Missing Info` | `Requirement.category = "missing_info"` | `/scope` Grouped Requirements table (`#DC2626` badge) | Enum validation test | Planned (Phase 8) |
| **M3-10** | Knowledge Brain technical feasibility check per requirement | `POST /api/v1/projects/{id}/feasibility` using shared RRF retrieval | `/scope` KB Feasibility badge & citations | Feasibility grounding test | Planned (Phase 8) |
| **M3-11** | Inline consultant editing, creation, and reclassification of requirements | `PATCH /api/v1/requirements/{id}` | `/scope` Inline table controls | Requirement update API test | Planned (Phase 8) |
| **M3-12** | Automated client clarification questions for `Missing Info` items | Generated in extraction & feasibility output | `/scope` Missing Info action panel | Clarification prompt test | Planned (Phase 8) |
| **M3-13** | 3-point AI-assisted effort estimation (Optimistic, Most Likely, Pessimistic) | `POST /api/v1/projects/{id}/estimate`, `Estimate` | `/scope` 3-Point Estimate card (`tabular-nums`) | PERT formula $(O + 4M + P)/6$ unit test | Planned (Phase 8) |
| **M3-14** | Estimation assumptions, confidence range & risk buffer notes | `Estimate.assumptions`, `Estimate.risk_notes` | `/scope` Estimate breakdown details | Estimate schema validation test | Planned (Phase 8) |
| **M3-15** | Structured client proposal generation (Markdown) | `POST /api/v1/projects/{id}/proposals/export?format=md` | `/scope` Proposal preview tab | Proposal structure unit test | Planned (Phase 8) |
| **M3-16** | Formatted PDF proposal export | `reportlab` PDF generator (`format=pdf`) | `/scope` Export PDF button | Valid PDF header & non-empty byte test | Planned (Phase 8) |
| **M3-17** | Immutable scope baseline locking (`ScopeVersion`) | `POST /api/v1/projects/{id}/scope/lock`, `ScopeVersion` | `/scope` Lock Baseline button & badge | Snapshot immutability test | Planned (Phase 8) |
| **M3-18** | Scope version comparison (`Added`, `Modified`, `Removed` diff) | `GET /api/v1/projects/{id}/scope/compare`, `ScopeChange` | `/scope` Scope Comparison tab | Diff calculation unit test | Planned (Phase 8) |
| **M3-19** | Effort delta & scope-creep impact summary across versions | Computed in `scope/compare` from linked estimates/items | `/scope` Comparison summary metrics | Delta arithmetic test | Planned (Phase 8) |
| **M3-20** | Full LLM usage, latency & fallback auditing for scope runs | `AIUsageLog` entries per extraction/feasibility/estimate/proposal | `/settings` & `/` telemetry | Usage log persistence test | Planned (Phase 3 & Phase 8) |

---

## 4. Tech Stack Traceability (`TS-01` – `TS-10`)

| ID | Stack Layer | Selected Technology & Version Target | Configuration / File Target | Baseline Status |
| --- | --- | --- | --- | --- |
| **TS-01** | Frontend Framework | Next.js (App Router), React, TypeScript | `frontend/package.json`, `frontend/src/app/` | In Progress (Phase 1) |
| **TS-02** | Frontend Styling & UI | Tailwind CSS, shadcn/ui primitives, Lucide React (stroke 1.5), Recharts, React Markdown, React Hook Form + Zod, TanStack Query | `frontend/src/components/ui/`, `tailwind.config.*` | In Progress (Phase 1) |
| **TS-03** | Backend API | FastAPI + Uvicorn (Python 3.12) + Pydantic v2 / `pydantic-settings` | `backend/requirements.txt`, `backend/app/main.py` | In Progress (Phase 2) |
| **TS-04** | Primary Database (ADR-001) | PostgreSQL 16 + `pgvector` (`Vector(384)` HNSW) + native `tsvector` (`GIN`) | `docker-compose.yml`, `backend/alembic/` | In Progress (Phase 2) |
| **TS-05** | ORM & Migrations | SQLAlchemy 2.0 (`asyncpg` runtime, `psycopg` sync migrations) + Alembic | `backend/app/core/database.py`, `backend/alembic/` | In Progress (Phase 2) |
| **TS-06** | Local Embeddings | `sentence-transformers`: `BAAI/bge-small-en-v1.5` (default) / `all-MiniLM-L6-v2` | `.env.example` (`EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`) | Planned (Phase 4) |
| **TS-07** | Primary Reasoning LLM | Google Gemini (`google-genai`, `gemini-2.5-flash`) | `backend/app/services/ai/gemini_client.py` | In Progress (Phase 3) |
| **TS-08** | Fast Triage & Fallback LLM | Groq (`groq`, `llama-3.3-70b-versatile`) | `backend/app/services/ai/groq_client.py` | In Progress (Phase 3) |
| **TS-09** | Document & PDF Tooling | `pypdf`, `pdfplumber`, `python-docx`, `pillow`, `selectolax`, `beautifulsoup4`, `reportlab` | `backend/requirements.txt` | In Progress (Phase 2) / Phase 4, 8 |
| **TS-10** | DevOps & Evals | Docker Compose, GitHub Actions scheduled crawl, `pytest` + `evals/` CSV harness | `docker-compose.yml`, `.github/workflows/`, `evals/` | Planned (Phase 9–10) |

---

## 5. Security Requirements (`SEC-01` – `SEC-09`)

| ID | Security Control | Concrete Implementation Requirement | Config Key | Baseline Status |
| --- | --- | --- | --- | --- |
| **SEC-01** | JWT Bearer Authentication | `HS256` signed JWTs with configurable expiration; `passlib[bcrypt]` password hashing; protected `/api/v1/*` routes | `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` | In Progress (Phase 2) |
| **SEC-02** | Scheduled Crawl Token | Constant-time Bearer token check for automated GitHub Actions crawl endpoints | `CRAWL_API_TOKEN` | In Progress (Phase 2) / Phase 10 |
| **SEC-03** | SSRF Prevention | URL scheme allowlist (`http`/`https`), DNS resolution check blocking loopback, private (`RFC1918`), link-local (`169.254.0.0/16`), and multicast/reserved IPs across redirects | `backend/app/core/security.py` | In Progress (Phase 2) |
| **SEC-04** | Upload Validation | Strict extension & MIME validation plus `25 MB` max payload enforcement; sanitized UUID file keys under `backend/storage/` | `MAX_UPLOAD_SIZE_MB=25` | In Progress (Phase 2) |
| **SEC-05** | Prompt Injection Isolation | Delimiter wrapping (`<untrusted_data>`) on all KB chunks, web crawls, emails, and transcripts; strict system directives + Pydantic output schemas | `backend/app/core/security.py` | In Progress (Phase 2–3) |
| **SEC-06** | Human Approval Gate | Email drafts cannot transition to approved/sent status without explicit consultant action; AI outputs labeled `"AI-Generated Draft"` | `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD` | Planned (Phase 6) |
| **SEC-07** | Secret Isolation | All API keys and DB credentials stored backend-only in `.env` (gitignored); zero secrets in `NEXT_PUBLIC_*` | `.gitignore`, `.env.example` | Baseline Defined (Phase 0) |
| **SEC-08** | CORS Allowlist | Explicit frontend origins configured via `CORS_ORIGINS`; no wildcard `*` with credentials | `CORS_ORIGINS` | In Progress (Phase 2) |
| **SEC-09** | Safe Structured Logging | Centralized exception handlers and logger filters masking API keys, tokens, and DSN passwords | `backend/app/core/logging.py` | In Progress (Phase 2) |

---

## 6. Performance Requirements (`PERF-01` – `PERF-07`)

| ID | Performance Target | Mechanism & Design Guardrail | Config / Index | Baseline Status |
| --- | --- | --- | --- | --- |
| **PERF-01** | Sub-second Hybrid Retrieval | `pgvector` HNSW cosine index + PostgreSQL `GIN` index on `search_tsv` with pre-filtered `source_ids` | Alembic initial migration | In Progress (Phase 2) / Phase 5 |
| **PERF-02** | Batched Local Embedding | Process document chunks in fixed batches (`32`) on startup-cached `sentence-transformers` model | `EMBEDDING_BATCH_SIZE=32` | Planned (Phase 4) |
| **PERF-03** | Async Non-Blocking I/O | `FastAPI` + `SQLAlchemy[asyncio]` + `asyncpg` + `httpx.AsyncClient` across DB and AI provider calls | `DATABASE_URL` | In Progress (Phase 2–3) |
| **PERF-04** | Low-Latency Email Triage | Route email classification and drafting to Groq (`llama-3.3-70b-versatile`) for fast interactive triage | `GROQ_MODEL` | In Progress (Phase 3) / Phase 6 |
| **PERF-05** | Bounded Retry & Timeout Budget | `tenacity` bounded retries and explicit per-request timeouts preventing hung worker threads | `AIProviderRouter` | In Progress (Phase 3) |
| **PERF-06** | Responsive Client Caching | TanStack Query request caching, skeleton states, and optimistic feedback/toggle updates | `frontend/src/lib/api.ts` | In Progress (Phase 1) / Phase 7 |
| **PERF-07** | Zero Layout Shift Numeric Telemetry | `JetBrains Mono` + `tabular-nums` on KPI counters, page numbers, chunk counts, and estimation tables | `DESIGN.md` typography | In Progress (Phase 1) |

---

## 7. End-to-End Workflows (Workflows A–D)

| Workflow | Name | Participating Modules & Flow | Primary Routes & Endpoints | Verification Milestone |
| --- | --- | --- | --- | --- |
| **Workflow A** | **Knowledge Ingestion & Grounded Q&A** | Upload file or crawl URL (SSRF-checked) -> Extract `DocumentPage` rows -> Chunk & embed (`BAAI/bge-small-en-v1.5`) -> Persist `Vector(384)` + `tsvector` -> User selects `"All sources"` or `"N selected"` -> Hybrid RRF search -> Gemini RAG synthesis with `[1][2]` citations -> Click `[1]` to jump Right Panel viewer to exact page with `#FEF08A` highlight -> Low-confidence queries trigger Escalation. | `/knowledge`, `/sources/upload`, `/sources/crawl`, `/conversations/{id}/messages`, `/sources/{id}/pages/{page}`, `/escalations` | Phase 4, Phase 5, Phase 7 |
| **Workflow B** | **Email Triage, KB Grounding & Human Approval Gate** | Ingest manual email or `.eml`/`.txt` -> Groq classifies into 8 categories + urgency + sentiment + risk -> Shared Knowledge Brain retrieves supporting citations -> Groq generates `"AI-Generated Draft"` -> Consultant reviews citations, edits draft, and clicks Approve / Reject / Regenerate / Escalate -> Updates `EmailApproval`, `EmailFeedback`, and `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD` streak. | `/emails`, `/emails/upload`, `/emails/{id}/classify`, `/emails/{id}/draft`, `/emails/{id}/approve`, `/emails/stats` | Phase 6, Phase 7 |
| **Workflow C** | **Meeting-to-Proposal & Scope Baseline Governance** | Upload meeting transcript / diagram -> Gemini extracts requirements into `Confirmed`, `AI Interpretation`, `Assumption`, `Missing Info` -> Knowledge Brain validates feasibility -> Gemini generates 3-point estimate -> Export Markdown / PDF proposal -> Lock immutable Scope Baseline -> Upload follow-up meeting & compare `Added` / `Modified` / `Removed` scope diff. | `/scope`, `/projects`, `/meetings/{id}/extract`, `/projects/{id}/feasibility`, `/projects/{id}/estimate`, `/proposals/export`, `/scope/lock`, `/scope/compare` | Phase 8, Phase 9 |
| **Workflow D** | **Scheduled Crawl, Provider Health & Evaluation Pipeline** | GitHub Actions cron triggers `/api/v1/sources/crawl` or `/resync` using `CRAWL_API_TOKEN` -> Settings page monitors Gemini/Groq health, fallback logs, and embedding model -> Evaluation harness (`evals/`) runs CSV test cases across Retrieval, Email Triage, and Scope Extraction, persisting metrics in `evaluation_runs`. | `/settings`, `/evaluations`, `/api/v1/health`, `/api/v1/settings/providers/check`, `/api/v1/evaluations`, `.github/workflows/` | Phase 3, Phase 9, Phase 10 |
