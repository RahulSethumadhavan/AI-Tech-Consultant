# AI Tech Consultant

An enterprise technical consulting workspace that turns engineering documentation, client emails, and discovery meeting transcripts into verifiable answers, human-reviewed email drafts, and versioned project scopes.

---

### Option A: Quick Start with Docker Compose (Recommended)
From the project root (`AI Tech Consultant`):

```powershell
docker compose up --build
```

What this automatically does:
1. Starts `atc-postgres` (`pgvector/pgvector:pg16`) and waits for health check.
2. Starts `atc-backend`, runs `alembic upgrade head`, and starts Uvicorn on port `8000`.
3. Starts `atc-frontend`, builds Next.js, and serves the app on port `3000`.

Verify:
- Backend health: open `http://localhost:8000/api/v1/health`
- Frontend UI: open `http://localhost:3000`

---

### Option B: Manual Local Startup (Database + Backend + Frontend)

#### 1. Database Setup
Make sure PostgreSQL 16 with `pgvector` is running locally on port `5432` (you can also run only the DB container via `docker compose up -d db`).
In your root `.env`, set `POSTGRES_HOST=localhost` and update `@db:5432` to `@localhost:5432` in `DATABASE_URL` and `DATABASE_SYNC_URL`.

Run Alembic migrations from the `backend/` folder:
```powershell
cd backend
alembic upgrade head
```
This creates the `vector` extension and all 26 tables (`0001_initial_schema` and `0002_brilliant_directories_sitemap`).

#### 2. Backend Startup
From the `backend/` directory:

```powershell
#### Step 1
cd backend

#### Step 2
python -m venv .venv

#### Step 3
.\.venv\Scripts\Activate.ps1  
# On macOS/Linux: source .venv/bin/activate

#### Step 4
pip install -r requirements.txt

#### Step 5
alembic upgrade head

#### Step 6
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify the backend is running:
- Open `http://localhost:8000/api/v1/health` or `http://localhost:8000/docs` (Swagger UI).
- You should receive JSON with `"status": "ok"` (when PostgreSQL + `pgvector` are connected).
- On startup, `app/main.py` automatically seeds the default consultant user (`DEFAULT_CONSULTANT_EMAIL` in `app/core/config.py`) and the `Default Knowledge Base` collection if they do not exist yet.

#### 3. Frontend Startup
In a separate terminal, from the `frontend/` directory:

```powershell
#### Step 1
cd frontend

#### Step 2
Copy-Item .env.local.example .env.local   # On macOS/Linux: cp .env.local.

#### Step 3
npm install
npm run dev
```

Access the application in your browser at:
- **`http://localhost:3000`**

For a production build locally:
```powershell
npm run build
npm run start


-----



## Table of Contents

- [A. Project Introduction](#a-project-introduction)
- [B. Technology Stack](#b-technology-stack)
- [C. Project Structure](#c-project-structure)
- [D. How to Start the Application](#d-how-to-start-the-application)
- [E. Application Features and Modules](#e-application-features-and-modules)
- [F. API Documentation](#f-api-documentation)
- [G. Database Documentation](#g-database-documentation)
- [H. Complete Application Workflow](#h-complete-application-workflow)
- [I. Common Errors and Troubleshooting](#i-common-errors-and-troubleshooting)

> Architecture diagrams are maintained separately in [PROJECT_ARCHITECTURE.md](./PROJECT_ARCHITECTURE.md).

---

## A. Project Introduction

### What is this application?
**AI Tech Consultant** is a full-stack AI consulting platform with a Next.js web interface and a FastAPI backend backed by PostgreSQL (`pgvector`). It provides three core AI-assisted workflows—**Knowledge Brain**, **Email Assistant**, and **Meeting to Scope**—alongside a live telemetry dashboard, quality evaluation suite, and provider settings manager.

### What problem does it solve?
Technical consultants and support engineers spend hours searching scattered documentation, replying to repetitive client emails, and converting messy discovery call transcripts into project proposals. Generic AI chatbots often hallucinate answers, make unauthorized promises to customers, or ignore existing company documentation.

This application solves those problems by:
1. **Grounding every AI answer** in your own uploaded documents and crawled support articles, with clickable page-level citations.
2. **Escalating instead of guessing** whenever the Knowledge Base lacks sufficient evidence.
3. **Keeping humans in control** of client emails and project estimates (drafts are never auto-sent; baselines are explicitly locked).

### Why was it built?
It was built to demonstrate a production-style, citation-verified, human-in-the-loop AI system where:
- Document embeddings stay private and run locally on the backend (`sentence-transformers`),
- Fast triage and deep reasoning tasks are routed across specialized LLM providers (**Groq** and **Google Gemini**) with automatic fallback, and
- Every AI output is auditable, testable via CSV evaluation suites, and backed by a relational + vector database.

### Who will use it?
- **Technical Consultants & Solutions Architects**: To query technical docs, verify client requirements against product capabilities, and generate 3-point PERT effort estimates and DOCX/PDF proposals.
- **Support Engineers & Account Managers**: To triage incoming client emails, review Knowledge Brain-grounded reply drafts, and escalate sensitive issues.
- **Engineering / QA Leads**: To monitor system latency, provider health, and run regression evaluations over golden datasets.

### Main Features
- **Executive Dashboard (`/`)**: KPI counters, daily advisory volume chart, recent activity feed, and quick module switcher.
- **Task 1 — Knowledge Brain (`/knowledge`)**: Multi-format file ingestion (PDF, DOCX, TXT, MD, CSV, HTML, images via Gemini Vision OCR), SSRF-safe web & XML sitemap crawling (including a dedicated Brilliant Directories Support sitemap sync manager), hybrid vector + keyword retrieval, inline page-level citations with a side-by-side Document Viewer, and automatic human escalation on insufficient evidence.
- **Task 2 — Email Assistant (`/emails`)**: Manual intake or `.eml`/`.txt` file upload, 8-category AI classification with urgency/sentiment/risk scoring, Knowledge Brain-grounded reply drafting, unauthorized-promise validation, and human review workflow (edit, save, regenerate, approve, reject, escalate, feedback) with per-category consecutive approval tracking.
- **Task 3 — Meeting to Scope (`/scope`)**: Discovery transcript upload (`.txt`, `.md`, `.docx`, `.pdf`) or paste, certainty-separated requirement extraction (`confirmed`, `ai_interpretation`, `assumption`, `missing_info`), Knowledge Brain feasibility checks, 3-point PERT effort estimation, scope baseline locking, follow-up transcript diffing, and downloadable DOCX/PDF proposals.
- **Evaluations (`/evaluations`)**: Offline deterministic and live API benchmark runner over CSV datasets (`knowledge_qa.csv`, `brilliant_directories_qa.csv`, `email_classification.csv`, `meeting_scope.csv`).
- **Settings (`/settings`)**: Live Gemini/Groq connectivity checks, embedding model inspection, and chunk re-indexing trigger.

---

## B. Technology Stack

Every technology listed below was verified directly from `backend/requirements.txt`, `frontend/package.json`, `docker-compose.yml`, `.github/workflows/scheduled-crawl.yml`, and the application source files.

### Programming Languages
| Technology | What it does | Why it is used in this project |
| --- | --- | --- |
| **Python 3.12** | General-purpose backend programming language | Powers the FastAPI server, document parsing, local embeddings, and AI orchestration. |
| **TypeScript 5.7** | Strongly typed superset of JavaScript | Catches data-shape bugs at compile time across frontend API calls and React components. |
| **SQL** | Relational query language (PostgreSQL dialect) | Used via SQLAlchemy and `pgvector` for vector similarity search and full-text search. |

### Frontend Technologies
| Technology | Version | What it does | Why it is used in this project |
| --- | --- | --- | --- |
| **Next.js** | `15.2.3` | React web framework (App Router) | Structures pages (`/`, `/knowledge`, `/emails`, `/scope`, `/evaluations`, `/settings`) and builds the production UI. |
| **React** | `^19.0.0` | Component-based UI library | Builds interactive panels, dialogs, editors, and document viewers. |
| **Tailwind CSS** | `^4.0.9` | Utility-first CSS framework (`@tailwindcss/postcss`) | Styles the entire interface cleanly with consistent spacing and colors. |
| **TanStack React Query** | `^5.66.0` | Server-state fetching and caching library | Manages API queries, loading states, caching, and refetching across pages. |
| **React Hook Form + Zod** | `^7.54.2` / `^3.24.2` | Form state management and schema validation (`@hookform/resolvers`) | Validates login forms, URL ingestion forms, and email intake forms cleanly. |
| **Recharts** | `^2.15.1` | React charting library | Renders the Dashboard area chart for daily RAG queries and email drafts. |
| **react-markdown + remark-gfm** | `^9.0.3` / `^4.0.1` | Markdown renderer with GitHub Flavored Markdown | Renders Knowledge Brain answers (with clickable `[1]` citation badges) and Scope proposals. |
| **Lucide React** | `^0.475.0` | Icon library | Provides consistent line icons across navigation, toolbars, and status badges. |
| **clsx + tailwind-merge** | `^2.1.1` / `^3.0.2` | CSS class name merging helpers | Safely combines conditional Tailwind classes in reusable UI components. |

### Backend Technologies
| Technology | Version | What it does | Why it is used in this project |
| --- | --- | --- | --- |
| **FastAPI** | `0.115.6` | High-performance async Python web framework | Exposes typed REST API endpoints under `/api/v1` with automatic OpenAPI docs and Pydantic validation. |
| **Uvicorn** | `0.34.0` | ASGI web server (`uvicorn[standard]`) | Runs the async FastAPI application locally and inside Docker. |
| **Pydantic & pydantic-settings** | `2.10.4` / `2.7.0` | Data validation and `.env` settings loader | Validates API payloads, structured LLM JSON outputs, and environment variables. |
| **SQLAlchemy (asyncio)** | `2.0.36` | Python ORM and SQL toolkit | Handles async database queries (`asyncpg`) and model relationships cleanly. |
| **Alembic** | `1.14.0` | Database schema migration tool | Creates and updates the 26 PostgreSQL tables and indexes (`0001_initial_schema`, `0002_bd_sitemap`). |
| **Tenacity** | `9.0.0` | Retry library with exponential backoff | Retries transient network, timeout, and rate-limit failures in AI calls and web crawling. |

### Database
| Technology | What it does | Why it is used in this project |
| --- | --- | --- |
| **PostgreSQL 16 (`pgvector/pgvector:pg16`)** | Relational database with vector storage | Stores users, documents, conversations, emails, scopes, telemetry, and full-text `tsvector` GIN indexes. |
| **pgvector** (`0.3.6` Python / PostgreSQL extension) | Vector similarity extension for PostgreSQL | Stores 384-dimensional chunk embeddings with an HNSW cosine index (`vector_cosine_ops`) for fast semantic retrieval. |
| **asyncpg (`0.30.0`) & psycopg (`3.2.3`)** | PostgreSQL database drivers | `asyncpg` powers fast async FastAPI requests; `psycopg` powers synchronous Alembic migrations. |

### AI Models, Embeddings, and Services
| Technology | Model / Library | What it does | Why it is used in this project |
| --- | --- | --- | --- |
| **Google Gemini (`google-genai==1.2.0`)** | Default: `gemini-3.5-flash` | Primary deep-reasoning and multimodal LLM | Handles Knowledge Brain RAG Q&A, image OCR (`VISION_OCR`), meeting summaries, requirement extraction, feasibility, PERT estimation, and proposal generation. Also acts as fallback for Email tasks. |
| **Groq (`groq==0.13.1`)** | Default: `llama-3.3-70b-versatile` | Low-latency LLM inference API | Primary provider for fast Email classification and Email draft generation; also acts as fallback for Gemini tasks. |
| **Sentence Transformers (`sentence-transformers==3.3.1`)** | Default: `BAAI/bge-small-en-v1.5` (384-dim); also supports `sentence-transformers/all-MiniLM-L6-v2` | Local text embedding library | Generates 384-dimensional vector embeddings **locally on the backend** so uploaded client files never leave your server for embedding. |

### APIs, Parsing, Scraping, and Export Libraries
| Technology | Version | What it does | Why it is used in this project |
| --- | --- | --- | --- |
| **httpx** | `0.28.1` | Async/sync HTTP client | Powers SSRF-guarded web crawling, XML sitemap fetching, and live evaluation probes. |
| **selectolax & BeautifulSoup4** | `0.3.27` / `4.12.3` | Fast HTML parsers | Extracts clean readable text, links, and structured Markdown from crawled web pages and support articles. |
| **pypdf & pdfplumber** | `5.1.0` / `0.11.4` | PDF text extraction libraries | Extracts page-by-page text from uploaded PDFs while preserving page numbers for citations. |
| **python-docx** | `1.1.2` | Word document reader & writer | Parses uploaded `.docx` knowledge files/transcripts and exports generated project proposals as `.docx`. |
| **Pillow** | `11.0.0` | Image processing library | Validates and normalizes `.png`, `.jpg`, `.jpeg`, and `.webp` images before sending them to Gemini Vision OCR. |
| **ReportLab** | `4.2.5` | PDF generation library | Exports versioned project scope proposals as formatted `.pdf` files. |
| **python-multipart & email-validator** | `0.0.20` / `2.2.0` | Multipart form parsing and email validation | Enables file uploads in FastAPI and validates sender/recipient email addresses. |

### Authentication & Security Technologies
| Technology | What it does | Why it is used in this project |
| --- | --- | --- |
| **PyJWT (`pyjwt==2.10.1`)** | JSON Web Token (HS256) encoder/decoder | Issues and verifies Bearer access tokens for consultant sessions. |
| **Passlib + bcrypt (`passlib[bcrypt]==1.7.4`, `bcrypt==4.0.1`)** | Password hashing library | Securely hashes and verifies user passwords stored in PostgreSQL. |
| **Custom SSRF Guard (`validate_external_url`)** | URL, IP, and DNS resolver check | Blocks `localhost`, private/loopback/NAT64 IPs, and non-HTTP(S) schemes before crawling URLs or redirects. |
| **Prompt Injection Delimiters (`wrap_untrusted_content`)** | `<untrusted_data>` tag wrapping & neutralization | Separates untrusted retrieved chunks, emails, and transcripts from LLM system instructions. |
| **Secret Masking Logger (`mask_secrets`)** | Regex + config-value log redaction | Automatically redacts API keys, Bearer tokens, and DB passwords from JSON logs and error payloads. |
| **Bearer Crawl Token (`CRAWL_API_TOKEN`)** | Constant-time (`hmac.compare_digest`) token check | Allows automated GitHub Actions jobs to trigger `/api/v1/knowledge/ingestion/run` and `/api/v1/knowledge/sitemaps/...` securely. |

### Other Important Tools & DevOps
- **Docker & Docker Compose (`docker-compose.yml`)**: Runs PostgreSQL (`pgvector`), FastAPI backend, and Next.js frontend together in isolated containers.
- **Pytest & pytest-asyncio (`8.3.4` / `0.25.0`)**: Runs backend unit and API tests.
- **GitHub Actions (`.github/workflows/scheduled-crawl.yml`)**: Runs a daily scheduled crawl (`0 2 * * *` UTC) or manual `workflow_dispatch` against the backend ingestion API.

---

## C. Project Structure

```text
AI Tech Consultant GPT/
├── .env.example                          # Template for environment variables
├── docker-compose.yml                    # Multi-container orchestration (db, backend, frontend)
├── .github/
│   └── workflows/
│       └── scheduled-crawl.yml           # Daily GitHub Actions job triggering knowledge crawl
├── evals/
│   ├── run_evals.py                      # Offline & live CSV evaluation runner
│   ├── datasets/                         # Golden CSV test suites (knowledge, BD, email, scope)
│   └── results/                          # Latest saved evaluation outputs (.json, .md)
├── backend/
│   ├── Dockerfile                        # Python 3.12 slim container definition
│   ├── requirements.txt                  # Pinned Python dependencies
│   ├── alembic.ini                       # Alembic migration configuration
│   ├── pytest.ini                        # Pytest async test configuration
│   ├── alembic/
│   │   ├── env.py                        # Alembic runtime connecting Base.metadata & DATABASE_SYNC_URL
│   │   └── versions/
│   │       ├── 0001_initial_schema.py    # Initial 23 tables + pgvector + HNSW + GIN indexes
│   │       └── 0002_brilliant_directories_sitemap.py  # Adds sitemap tables + sources.is_active
│   ├── storage/                          # Local disk storage for uploaded knowledge files
│   ├── tests/                            # Pytest suite covering AI router, RAG, email, scope, security
│   └── app/
│       ├── main.py                       # FastAPI app factory, lifespan seeding, CORS, X-Request-ID middleware
│       ├── core/
│       │   ├── config.py                 # Settings loaded from .env via pydantic-settings
│       │   ├── database.py               # Async/sync SQLAlchemy engines, get_db(), DB health check
│       │   ├── errors.py                 # Structured AppError classes & FastAPI exception handlers
│       │   ├── logging.py                # Structured JSON logger with automatic secret masking
│       │   └── security.py               # JWT, bcrypt, SSRF validator, upload checks, prompt delimiters
│       ├── models/                       # SQLAlchemy 2.0 ORM models (26 tables)
│       │   ├── user.py                   # User accounts
│       │   ├── collection.py             # Logical knowledge collections
│       │   ├── knowledge.py              # Source, DocumentPage, DocumentChunk, IngestionJob, Sitemap*
│       │   ├── conversation.py           # Conversation, Message, Citation, Escalation
│       │   ├── email.py                  # EmailRecord, EmailClassification, EmailDraft, EmailApproval, EmailFeedback
│       │   ├── scope.py                  # Project, Meeting, Requirement, Estimate, ScopeVersion, ScopeChange
│       │   └── telemetry.py              # AIUsageLog, EvaluationRun
│       ├── schemas/                      # Pydantic v2 request/response DTOs
│       ├── api/v1/
│       │   ├── router.py                 # Aggregates all v1 sub-routers
│       │   ├── health.py                 # /health endpoint
│       │   ├── auth.py                   # /auth/login, /auth/dev-login, /auth/me
│       │   ├── settings.py               # /settings/providers & live probe
│       │   ├── dashboard.py              # /dashboard/summary metrics & time series
│       │   ├── evaluations.py            # /evaluations list & CSV suite execution
│       │   ├── knowledge.py              # Knowledge Brain, ingestion, documents, escalations, sitemaps
│       │   ├── emails.py                 # Email Assistant intake, triage, drafting, HITL approval
│       │   └── scope.py                  # Meeting-to-Scope analysis, PERT, lock, diff, DOCX/PDF export
│       └── services/
│           ├── ai/
│           │   ├── types.py              # AITaskType enum, ROUTING_TABLE, error taxonomy
│           │   ├── gemini_client.py      # Google Gemini SDK wrapper (text, structured JSON, Vision OCR)
│           │   ├── groq_client.py        # Groq async SDK wrapper (text, structured JSON)
│           │   └── provider_router.py    # Retries, fallback routing, and ai_usage_logs persistence
│           ├── knowledge/
│           │   ├── parser.py             # Multi-format parser + Markdown/page-preserving chunker
│           │   ├── embedder.py           # Local sentence-transformers wrapper & re-indexer
│           │   ├── crawler.py            # Async SSRF-safe web & XML sitemap crawler
│           │   ├── ingestion.py          # File/URL/scheduled ingestion orchestrator
│           │   ├── sitemap_sync.py       # Full/incremental/retry XML sitemap sync manager
│           │   ├── retrieval.py          # Hybrid pgvector + tsvector + RRF + metadata boost
│           │   └── rag.py                # Grounded RAG QA pipeline + citation verification + escalation
│           ├── email/
│           │   ├── parser.py             # JSON and .eml/.txt email parser
│           │   └── assistant.py          # Email classifier, KB-grounded drafter, validator, HITL approvals
│           └── scope/
│               ├── agent.py              # Transcript parser, certainty split, KB feasibility, PERT, diff
│               └── exporter.py           # DOCX (python-docx) and PDF (ReportLab) proposal generators
└── frontend/
    ├── Dockerfile                        # Multi-stage Node 20 Alpine build
    ├── package.json                      # Next.js 15 / React 19 dependencies & scripts
    ├── next.config.ts                    # Next.js configuration
    ├── .env.local.example                # Frontend public API URL template
    └── src/
        ├── app/
        │   ├── layout.tsx                # Fonts (Inter, Newsreader, JetBrains Mono) & AppProviders/AppShell
        │   ├── globals.css               # Theme styles & citation highlight styles
        │   ├── page.tsx                  # Executive Dashboard
        │   ├── knowledge/page.tsx        # Task 1: 3-pane Knowledge Brain workspace
        │   ├── emails/page.tsx           # Task 2: Email queue, classification, draft editor & approvals
        │   ├── scope/page.tsx            # Task 3: Meeting transcript, requirements, PERT, proposal & diffs
        │   ├── evaluations/page.tsx      # Evaluation run history & CSV benchmark runner
        │   └── settings/page.tsx         # Provider connectivity & embedding re-index controls
        ├── components/
        │   ├── layout/AppShell.tsx       # Top nav pill bar, alert badge, auth modal, menu
        │   ├── providers/AppProviders.tsx# React Query + AuthContext + ToastProvider
        │   ├── knowledge/                # SourcesPanel, ChatPanel, DocumentViewerPanel, AddSourceDialog, SitemapManagerDialog
        │   └── ui/                       # Reusable Badge, Button, Dialog, ConfirmDialog, Input, Select, Table, Tabs, Toast, etc.
        └── lib/
            ├── api.ts                    # Typed fetch client, JWT header injection, snake_case->camelCase mappers, offline fallback
            ├── types.ts                  # TypeScript interfaces for all modules
            ├── mock-data.ts              # Sample data used only when backend is unreachable (Offline Preview Mode)
            └── utils.ts                  # Formatting & class-merging helpers
```

---

## D. How to Start the Application

### 1. Prerequisites
Choose either **Docker** (recommended for fastest setup) or **Local Manual Setup**:

- **Docker option**:
  - Docker Desktop / Docker Engine with Docker Compose
- **Local manual option**:
  - **Python 3.12** (verified in `backend/Dockerfile` and `backend/requirements.txt`)
  - **Node.js 20+** and **npm** (verified in `frontend/Dockerfile`)
  - **PostgreSQL 16** with the **`pgvector`** extension installed

### 2. Environment Configuration
1. Copy `.env.example` to `.env` in the project root:
   - **PowerShell**: `Copy-Item .env.example .env`
   - **Bash**: `cp .env.example .env`
2. Open `.env` and set your own credentials (never commit `.env` to Git):

| Variable | Purpose | Example / Default |
| --- | --- | --- |
| `POSTGRES_USER` | PostgreSQL username | `consultant` |
| `POSTGRES_PASSWORD` | PostgreSQL password | `<your-postgres-password>` |
| `POSTGRES_DB` | PostgreSQL database name | `ai_tech_consultant` |
| `POSTGRES_HOST` | DB host (`db` in Docker, `localhost` locally) | `db` or `localhost` |
| `POSTGRES_PORT` | DB port | `5432` |
| `DATABASE_URL` | Async SQLAlchemy connection string | `postgresql+asyncpg://<user>:<password>@<host>:5432/ai_tech_consultant` |
| `DATABASE_SYNC_URL` | Sync SQLAlchemy URL for Alembic | `postgresql+psycopg://<user>:<password>@<host>:5432/ai_tech_consultant` |
| `GEMINI_API_KEY` | Google Gemini API key (backend only) | `<your-gemini-api-key>` |
| `GEMINI_MODEL` | Gemini model name | `gemini-3.5-flash` |
| `GROQ_API_KEY` | Groq API key (backend only) | `<your-groq-api-key>` |
| `GROQ_MODEL` | Groq model name | `llama-3.3-70b-versatile` |
| `EMBEDDING_MODEL` | Local sentence-transformers model | `BAAI/bge-small-en-v1.5` |
| `EMBEDDING_DIMENSION` | Embedding vector size (must match schema) | `384` |
| `EMBEDDING_BATCH_SIZE` | Batch size for local embedding | `32` |
| `EMBEDDING_OFFLINE_DETERMINISTIC` | Set `true` in tests to skip downloading HuggingFace weights | `false` |
| `JWT_SECRET` | Secret key for signing JWT tokens | `<long-random-secret>` |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | Token lifetime in minutes | `1440` |
| `CRAWL_API_TOKEN` | Bearer token for scheduled crawl automation | `<long-random-crawl-token>` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:3000,http://127.0.0.1:3000` |
| `MAX_UPLOAD_SIZE_MB` | Max upload size per file in MB | `25` |
| `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD` | Approvals per category tracked before threshold flag | `5` |
| `NEXT_PUBLIC_API_BASE_URL` | Public backend API base URL for browser requests | `http://localhost:8000/api/v1` |

> **Important Security Note**: Never put `GEMINI_API_KEY`, `GROQ_API_KEY`, or `JWT_SECRET` into `frontend/.env.local` or any `NEXT_PUBLIC_*` variable. All AI calls happen strictly on the backend.

---

### Option A: Quick Start with Docker Compose (Recommended)
From the project root (`AI Tech Consultant GPT/`):

```powershell
docker compose up --build
```

What this automatically does:
1. Starts `atc-postgres` (`pgvector/pgvector:pg16`) and waits for health check.
2. Starts `atc-backend`, runs `alembic upgrade head`, and starts Uvicorn on port `8000`.
3. Starts `atc-frontend`, builds Next.js, and serves the app on port `3000`.

Verify:
- Backend health: open `http://localhost:8000/api/v1/health`
- Frontend UI: open `http://localhost:3000`

---

### Option B: Manual Local Startup (Database + Backend + Frontend)

#### 1. Database Setup
Make sure PostgreSQL 16 with `pgvector` is running locally on port `5432` (you can also run only the DB container via `docker compose up -d db`).
In your root `.env`, set `POSTGRES_HOST=localhost` and update `@db:5432` to `@localhost:5432` in `DATABASE_URL` and `DATABASE_SYNC_URL`.

Run Alembic migrations from the `backend/` folder:
```powershell
cd backend
alembic upgrade head
```
This creates the `vector` extension and all 26 tables (`0001_initial_schema` and `0002_brilliant_directories_sitemap`).

#### 2. Backend Startup
From the `backend/` directory:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1    # On macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify the backend is running:
- Open `http://localhost:8000/api/v1/health` or `http://localhost:8000/docs` (Swagger UI).
- You should receive JSON with `"status": "ok"` (when PostgreSQL + `pgvector` are connected).
- On startup, `app/main.py` automatically seeds the default consultant user (`DEFAULT_CONSULTANT_EMAIL` in `app/core/config.py`) and the `Default Knowledge Base` collection if they do not exist yet.

#### 3. Frontend Startup
In a separate terminal, from the `frontend/` directory:

```powershell
cd frontend
Copy-Item .env.local.example .env.local   # On macOS/Linux: cp .env.local.example .env.local
npm install
npm run dev
```

Access the application in your browser at:
- **`http://localhost:3000`**

For a production build locally:
```powershell
npm run build
npm run start
```

### How the Frontend Communicates with the Backend
1. `frontend/src/lib/api.ts` reads `NEXT_PUBLIC_API_BASE_URL` (defaults to `http://localhost:8000/api/v1`).
2. When you sign in (or click **Use dev login** in the Auth modal), the frontend stores the JWT token in `localStorage` (`atc_jwt_token`) and automatically attaches `Authorization: Bearer <token>` on every API request.
3. FastAPI validates the request, sets a unique `X-Request-ID` header, verifies CORS against `CORS_ORIGINS`, runs business logic + PostgreSQL queries, and returns JSON.
4. `api.ts` maps backend `snake_case` responses to frontend `camelCase` TypeScript types.
5. **Offline Preview Mode**: If the backend server is unreachable (`OfflineError` / network failure), read operations in `api.ts` fall back to sample data in `frontend/src/lib/mock-data.ts` and show a warning banner so the UI remains inspectable.

---

## E. Application Features and Modules

### Shared Architecture: How All Three Tasks Use the Knowledge Brain
All three core modules call the same shared Knowledge Brain retrieval function (`retrieve_evidence()` in `backend/app/services/knowledge/retrieval.py`):
1. **Task 1 (Knowledge Brain)** calls `retrieve_evidence()` inside `KnowledgeRAGService.answer_query()` to fetch grounded chunks for Q&A and citations.
2. **Task 2 (Email Assistant)** calls `retrieve_evidence()` inside `EmailAssistantService.generate_draft()` to back email replies with verified documentation excerpts and URLs.
3. **Task 3 (Meeting to Scope)** calls `retrieve_evidence()` inside `ScopeAgentService._assess_feasibility()` for each extracted requirement to check whether existing platform documentation supports it.

This means whenever you upload a new PDF or sync an XML sitemap into the Knowledge Brain, **all three tasks immediately benefit**.

---

### Task 1 – Knowledge Brain (`/knowledge`)
1. **Document & Web Ingestion (`parser.py`, `crawler.py`, `ingestion.py`, `sitemap_sync.py`)**:
   - **File uploads**: Supports `.pdf` (`pdfplumber` with `pypdf` fallback), `.docx` (`python-docx`), `.txt`, `.md`, `.csv`, `.html`/`.htm` (`selectolax`/`BeautifulSoup4`), and images `.png`/`.jpg`/`.jpeg`/`.webp` (Pillow + Gemini `VISION_OCR`).
   - **Deduplication**: Computes a SHA-256 checksum per file/page and skips duplicates within the same collection.
   - **Web & XML Sitemap Crawling**: Validates URLs against SSRF rules (blocking `localhost`, private IPs, and internal domains on initial URL and every redirect), respects `robots.txt`, supports ETag/If-None-Match caching, and manages full/incremental/retry syncs for XML sitemaps (configured by default for Brilliant Directories Support).
   - **Page & Section Preservation**: Extracts `DocumentPage` rows and splits text into overlapping `DocumentChunk` rows (default `chunk_size=1000`, `chunk_overlap=150` characters, heading-aware for structured Markdown), preserving `page_number`, `char_start`, `char_end`, and `section_heading`.
   - **Local Embeddings & Indexing (`embedder.py`)**: Embeds chunks locally using `BAAI/bge-small-en-v1.5` (384 dimensions) and stores both the `pgvector` embedding (HNSW cosine index) and PostgreSQL `tsvector` (GIN index).

2. **Hybrid Retrieval (`retrieval.py`)**:
   - Runs **two searches in parallel logic**:
     1. Semantic cosine similarity via `pgvector`.
     2. Lexical full-text search via PostgreSQL `websearch_to_tsquery` + `ts_rank_cd`.
   - Merges both ranked lists using **Reciprocal Rank Fusion (RRF)** (`k=60`) and applies a small **metadata boost** when query keywords match the article title or section heading.

3. **Grounded Answer Generation & Citation Verification (`rag.py`)**:
   - Wraps every retrieved chunk inside `<untrusted_data>` tags to prevent indirect prompt injection.
   - Calls `AIProviderRouter` (`AITaskType.RAG_QA` → **Gemini** primary, **Groq** fallback) using a strict Pydantic schema (`_GroundedRAGResponseSchema`).
   - Cross-checks returned `cited_chunk_ids`, `cited_numbers`, and inline `[1]`, `[2]` markers against the actually retrieved chunks. Any hallucinated chunk IDs are rejected.
   - Saves the `Conversation`, `Message`, and verified `Citation` rows so clicking `[1]` in the UI opens the **Document Viewer** on the exact page and highlights the quoted passage.

4. **Escalation on Insufficient Evidence (`rag.py`)**:
   - If no chunks meet minimum thresholds (`min_rrf_score=0.004`, `min_vector_score=0.2` when no keyword hits exist), OR if the model sets `insufficient_evidence=true`, OR if zero verified citations remain, the system **abstains** from guessing and automatically creates an `Escalation` record (`status="open"`, `source_entity_type="knowledge_query"`) for human consultant review.

---

### Task 2 – Email Assistant (`/emails`)
> **Important Governance Rule**: The required workflow is **email drafting and human review**. Automatic external email sending is **disabled** (`auto_send_executed` is always `False`).

1. **Email Intake & Parsing (`services/email/parser.py`)**:
   - Accepts either structured JSON (`sender_email`, `subject`, `raw_body`, etc.) or uploaded `.eml` / `.txt` files.
   - Extracts sender, recipient, subject, timestamp, and clean plain-text body (stripping HTML tags/scripts if multipart HTML).

2. **Triage Classification (`services/email/assistant.py`)**:
   - Wraps the email in `<untrusted_data>` delimiters and calls `AIProviderRouter` (`AITaskType.EMAIL_CLASSIFY` → **Groq** primary, **Gemini** fallback).
   - Maps the result into **8 canonical categories**:
     `How-to`, `Troubleshooting`, `Project requests`, `Refunds and cancellations`, `Complaints`, `Quote requests`, `Follow-ups`, `Other`.
   - Identifies `intent`, `urgency` (`low`, `medium`, `high`, `critical`), `sentiment` (`positive`, `neutral`, `concerned`, `frustrated`, `negative`), `risk_level` (`low`, `medium`, `high`), `confidence`, and `rationale`.

3. **Knowledge-Grounded Draft Generation & Validation**:
   - Queries the shared Knowledge Brain (`retrieve_evidence()`) using the email subject and body (`top_k=6`).
   - Calls `AIProviderRouter` (`AITaskType.EMAIL_DRAFT` → **Groq** primary, **Gemini** fallback) to write a reply citing retrieved evidence (`[1]`, `[2]`, etc.).
   - Runs `validate_email_draft()` to detect:
     - Unsupported `[n]` citations or missing KB evidence,
     - Unauthorized promises (e.g., unapproved refunds, 100% uptime guarantees, unauthorized discounts, or sensitive key mentions), and
     - High-risk / sensitive categories (`Refunds and cancellations`, `Complaints`) requiring mandatory human sign-off.

4. **Human Review & Governance Workflow**:
   - Consultants can inspect citations, **edit and save** the draft (creating a `human_edited` version with unified diff), **regenerate** with custom instructions, **approve**, **reject**, **escalate** (creates an `Escalation` record), or submit **feedback** (`EmailFeedback`).
   - Tracks per-category consecutive approvals against `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD` (default `5`) as a governance metric, while keeping `auto_send_executed = False`.

---

### Task 3 – Meeting to Scope (`/scope`)
1. **Transcript Ingestion (`services/scope/agent.py`)**:
   - Accepts pasted JSON transcripts or uploaded `.txt`, `.md`, `.docx`, or `.pdf` files.
   - Splits lines into timestamped speaker segments for the UI transcript viewer.

2. **Requirement Extraction & Certainty Separation**:
   - Calls `AIProviderRouter` (`AITaskType.REQUIREMENT_EXTRACTION` → **Gemini** primary, **Groq** fallback) to generate an executive summary, timeline, participants, open questions, dependencies, constraints, risks, acceptance criteria, and requirements.
   - Every requirement is categorized into one of four certainty buckets:
     - `confirmed`: Explicitly stated and agreed in the meeting
     - `ai_interpretation`: Architectural implication inferred from discussion
     - `assumption`: Unverified premise made to allow scoping
     - `missing_info`: Gap or ambiguity needing client clarification

3. **Knowledge Brain Feasibility Check**:
   - For each requirement, queries `retrieve_evidence()` (`top_k=4`) and calls `AITaskType.FEASIBILITY_ASSESSMENT` (Gemini primary, Groq fallback).
   - Assigns one of four statuses: `existing_config` (Feasible), `existing_with_limitations` (Partial), `custom_development` (Risk), or `requires_clarification`.
   - **Strict Guardrail**: Missing Knowledge Brain search results are **never** treated as proof that a feature is unsupported—if no KB evidence is found, the system enforces `requires_clarification`.

4. **3-Point PERT Estimation, Proposal Generation, Versioning & Export (`agent.py`, `exporter.py`)**:
   - Computes 3-point PERT hours per workstream and overall:
     $$\text{Expected Hours} = \frac{\text{Optimistic} + 4 \times \text{Likely} + \text{Pessimistic}}{6}$$
   - Generates a Markdown scope proposal (`AITaskType.PROPOSAL_GENERATION`) explicitly marked as **AI-Assisted** requiring consultant review.
   - Saves a `ScopeVersion` (`v1.0-draft`), supports **baseline locking** (`/approve`, which prevents accidental overwrite unless `allow_overwrite=true` with a reason), **follow-up transcript comparison** (`/compare`, producing `added`, `modified`, `removed`, `out_of_scope` `ScopeChange` diffs and effort deltas), and binary **DOCX / PDF** proposal downloads.

---

### Supporting Modules
- **AI Provider Router (`backend/app/services/ai/provider_router.py`)**: Central router mapping each `AITaskType` to its primary/fallback provider, retrying transient errors (`quota`, `network`, `timeout`) with exponential backoff, falling back automatically when allowed (`VISION_OCR` is Gemini-only), and logging latency/tokens/errors to `ai_usage_logs`.
- **Dashboard (`backend/app/api/v1/dashboard.py`)**: Aggregates live counts from PostgreSQL, 30-day telemetry series, recent activity feed, and provider telemetry.
- **Evaluations (`evals/run_evals.py` & `evaluations.py`)**: Runs deterministic offline TF-IDF/keyword/rule benchmarks or live API evaluations against the 4 CSV datasets in `evals/datasets/` and persists `EvaluationRun` records.
- **Scheduled Crawl (`.github/workflows/scheduled-crawl.yml`)**: Daily GitHub Actions workflow calling `POST /api/v1/knowledge/ingestion/run` using `CRAWL_API_TOKEN`.

---

## F. API Documentation

All backend endpoints are mounted under the prefix `/api/v1`.

### 1. Health, Auth & Settings
| Method | Endpoint | Purpose | Input | Output | Used By |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Check API, DB, `pgvector`, and AI provider config | None | `{ status, environment, version, database, providers }` | `AppShell` / `apiClient.getHealth()`, Docker healthcheck |
| `POST` | `/api/v1/auth/login` | Authenticate consultant with email & password | `{ email, password }` | `{ access_token, token_type, expires_in_minutes, user }` | `AppShell` Auth Dialog (`apiClient.login`) |
| `POST` | `/api/v1/auth/dev-login` | Quick login as seeded default consultant (dev/local/test only) | None | `{ access_token, token_type, expires_in_minutes, user }` | `AppShell`, Knowledge Brain auth gate, `evals/run_evals.py` |
| `GET` | `/api/v1/auth/me` | Get current authenticated user profile | Bearer JWT | `UserRead` | Backend auth verification |
| `GET` | `/api/v1/settings/providers` | Get non-secret provider, embedding, and routing config | Optional Bearer JWT | `{ gemini, groq, embedding_model, embedding_dimension, routing_table }` | Settings page (`apiClient.getProviderSettings`) |
| `POST` | `/api/v1/settings/providers/check` | Probe live Gemini & Groq connectivity (`?live=true`) | Query `live` (bool) | `ProviderSettingsResponse` with live `healthy` & `latency_ms` | Settings page (`apiClient.checkProviders`) |

### 2. Dashboard & Evaluations
| Method | Endpoint | Purpose | Input | Output | Used By |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/api/v1/dashboard/summary` | Aggregate counts, 30-day series, recent activity, provider telemetry | Optional Bearer JWT | `DashboardSummaryResponse` | Dashboard page (`apiClient.getDashboardSummary`) |
| `GET` | `/api/v1/evaluations` | List persisted evaluation runs (newest first) | Query `limit`, `offset` | `list[EvaluationRunRead]` | Evaluations page (`apiClient.getEvaluations`) |
| `POST` | `/api/v1/evaluations/run` | Execute offline or live CSV evaluation suite & save run | `{ name?, dataset_name, mode, api_base_url? }` | `EvaluationRunRead` | Evaluations page (`apiClient.runEvaluation`) |

### 3. Knowledge Brain (`/api/v1/knowledge`)
> Note: Knowledge Brain user endpoints require a **Bearer JWT** (`get_current_user`). `/ingestion/run`, `/ingestion/status`, `/sitemaps/{id}/ingest`, and `/sitemaps/{id}/sync` accept **either** a Bearer JWT or `CRAWL_API_TOKEN`.

| Method | Endpoint | Purpose | Input | Output | Used By |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/api/v1/knowledge/query` | Ask a grounded RAG question with citations & auto-escalation | `{ query, conversation_id?, collection_id?, source_ids?, top_k }` | `{ conversation_id, answer, insufficient_evidence, confidence_score, citations, escalation_id, ... }` | Knowledge Brain Chat (`apiClient.queryKnowledge`), live evals |
| `GET` | `/api/v1/knowledge/conversations` | List Knowledge Brain chat threads | Query `collection_id?`, `limit` | `list[ConversationRead]` | Knowledge Brain Chat history |
| `GET` | `/api/v1/knowledge/conversations/{conversation_id}/messages` | Get messages and verified citations for a conversation | Path `conversation_id` | `list[MessageRead]` | Knowledge Brain thread selection |
| `DELETE` | `/api/v1/knowledge/conversations/{conversation_id}` | Delete a single conversation | Path `conversation_id` | `{ deleted: true, id }` | Knowledge Brain history cleanup (`apiClient.deleteConversation`) |
| `POST` | `/api/v1/knowledge/conversations/bulk-delete` | Delete multiple conversations in one transaction | `{ conversation_ids }` | `{ deleted: true, deleted_count, deleted_ids }` | Knowledge Brain bulk chat delete |
| `POST` | `/api/v1/knowledge/messages/{message_id}/feedback` | Record thumbs-up/down feedback on an assistant answer | `{ feedback: "up" \| "down" \| "positive" \| "negative" }` | `MessageRead` | Chat message feedback buttons |
| `GET` | `/api/v1/knowledge/collections` | List knowledge collections | Bearer JWT | `list[CollectionRead]` | `AddSourceDialog` & `SitemapManagerDialog` |
| `POST` | `/api/v1/knowledge/collections` | Create a new knowledge collection | `{ name, description?, is_default? }` | `CollectionRead` | `AddSourceDialog` |
| `POST` | `/api/v1/knowledge/sources` | Ingest uploaded file (`multipart/form-data`) OR crawl URL (`application/json`) | Form `file` (+ `collection_id?`, `title?`) OR `{ source_url, max_depth, max_pages, include_sitemap, collection_id?, title? }` | `SourceIngestResponse` | `AddSourceDialog` |
| `GET` | `/api/v1/knowledge/sources` | List active (or all) Knowledge Brain sources | Query `collection_id?`, `status?`, `source_type?`, `include_inactive`, `limit` | `list[SourceRead]` | `SourcesPanel` (`apiClient.getSources`) |
| `DELETE` | `/api/v1/knowledge/sources/{source_id}` | Delete a source, its pages/chunks/jobs, and disk file | Path `source_id` | `{ deleted: true, id }` | `SourcesPanel` delete action |
| `POST` | `/api/v1/knowledge/sources/bulk-delete` | Bulk delete selected sources and refresh sitemap counts | `{ source_ids }` | `{ deleted: true, deleted_count, deleted_ids }` | `SourcesPanel` bulk delete |
| `GET` | `/api/v1/knowledge/documents/{document_id}` | Get metadata for one source | Path `document_id` | `SourceRead` | Backend document lookup |
| `GET` | `/api/v1/knowledge/documents/{document_id}/pages` | Get extracted page texts for citation jumping | Path `document_id` | `list[DocumentPageRead]` | `DocumentViewerPanel` (`apiClient.getDocumentPages`) |
| `GET` | `/api/v1/knowledge/documents/{document_id}/file` | Download original uploaded file or reconstructed text | Path `document_id` | Binary `FileResponse` or `text/plain` | `DocumentViewerPanel` download button |
| `POST` | `/api/v1/knowledge/ingestion/run` | Trigger incremental URL & sitemap batch ingestion | `{ collection_id?, source_ids? }` | `IngestionRunResponse` | `.github/workflows/scheduled-crawl.yml` |
| `GET` | `/api/v1/knowledge/ingestion/status` | Get recent ingestion jobs and status summary counts | Query `source_id?`, `status?`, `limit` | `{ jobs, summary }` | Knowledge Brain Ops drawer, GitHub Action |
| `POST` | `/api/v1/knowledge/reindex` | Re-embed document chunks with configured/specified model | `{ source_id?, collection_id?, model_name?, force }` | `{ model, dimension, total_inspected, reindexed_chunks, skipped_chunks, sources_updated }` | Settings page (`apiClient.reindexKnowledge`) |
| `GET` | `/api/v1/knowledge/escalations` | List human-in-the-loop escalations | Query `status?`, `source_entity_type?`, `limit` | `list[EscalationRead]` | Knowledge Brain Ops drawer |
| `POST` | `/api/v1/knowledge/escalations/{escalation_id}/resolve` | Mark an escalation as `resolved` or `dismissed` | `{ resolution_notes?, status? }` | `EscalationRead` | Knowledge Brain Ops drawer |
| `GET` | `/api/v1/knowledge/sitemaps` | List registered XML sitemap sources | Bearer JWT | `list[SitemapSourceRead]` | `SitemapManagerDialog`, `SourcesPanel` |
| `POST` | `/api/v1/knowledge/sitemaps` | Register/retrieve a sitemap source (defaults to BD Support) | `SitemapSourceCreate` | `SitemapSourceRead` | `SitemapManagerDialog` |
| `GET` | `/api/v1/knowledge/sitemaps/{sitemap_id}` (and `/status`) | Get status & live article/chunk counts for a sitemap | Path `sitemap_id` | `SitemapSourceRead` | Sitemap polling |
| `POST` | `/api/v1/knowledge/sitemaps/{sitemap_id}/test` | Test sitemap reachability, XML validity, `robots.txt`, URL counts | Path `sitemap_id` | `SitemapConnectionTestResult` | `SitemapManagerDialog` |
| `POST` | `/api/v1/knowledge/sitemaps/{sitemap_id}/ingest` | Trigger full sitemap ingestion (sync or background) | `{ max_articles?, run_in_background? }` | `SitemapSyncActionOut` | `SitemapManagerDialog` |
| `POST` | `/api/v1/knowledge/sitemaps/{sitemap_id}/sync` | Trigger incremental sync (new/updated/removed articles) | `{ max_articles?, run_in_background? }` | `SitemapSyncActionOut` | `SitemapManagerDialog` |
| `POST` | `/api/v1/knowledge/sitemaps/{sitemap_id}/retry-failed` | Retry previously failed article URLs | `{ max_articles?, run_in_background? }` | `SitemapSyncActionOut` | `SitemapManagerDialog` |
| `POST` | `/api/v1/knowledge/sitemaps/{sitemap_id}/pause` | Pause scheduled/manual syncs for a sitemap | Path `sitemap_id` | `SitemapSourceRead` | `SitemapManagerDialog` |
| `POST` | `/api/v1/knowledge/sitemaps/{sitemap_id}/resume` | Resume a paused sitemap | Path `sitemap_id` | `SitemapSourceRead` | `SitemapManagerDialog` |
| `GET` | `/api/v1/knowledge/sitemaps/{sitemap_id}/articles` | List discovered/indexed/failed/inactive sitemap articles | Query `status?`, `active_only?`, `search?`, `limit`, `offset` | `list[SitemapArticleRead]` | `SitemapManagerDialog` Articles tab |
| `GET` | `/api/v1/knowledge/sitemaps/{sitemap_id}/logs` | Get chronological `SitemapSyncRun` audit logs | Query `limit` | `list[SitemapSyncRunRead]` | `SitemapManagerDialog` Logs tab |
| `DELETE` | `/api/v1/knowledge/sitemaps/{sitemap_id}` | Delete a sitemap registration | Path `sitemap_id` | `{ deleted: true, id }` | Backend sitemap cleanup |

### 4. Email Assistant (`/api/v1/emails`)
| Method | Endpoint | Purpose | Input | Output | Used By |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/api/v1/emails/analyze` | Parse, classify (8 categories), retrieve KB evidence, and draft reply | JSON `EmailCreate` OR Multipart `.eml`/`.txt` `file` | `{ email, classification, intent, draft, validation, auto_send_executed }` | Email Assistant Intake / `.eml` upload, live evals |
| `GET` | `/api/v1/emails` | List processed emails with latest classification, draft, validation, and queue stats | Query `status?`, `limit`, `offset` | `{ items, stats }` | Email Assistant page & `AppShell` alert badge |
| `GET` | `/api/v1/emails/stats` | Get queue counts and per-category consecutive approval streaks | Optional Bearer JWT | Queue metrics + `category_breakdown` | Email Assistant stats |
| `GET` | `/api/v1/emails/{email_id}` | Get full history (classifications, drafts, approvals, feedback) | Path `email_id` | Detailed email bundle | Backend inspection |
| `PUT` | `/api/v1/emails/{email_id}/draft` | Save human edits to draft and re-run grounding/promise validation | `{ subject?, body }` | `{ draft, diff, validation }` | Email Assistant **Save edits** |
| `POST` | `/api/v1/emails/{email_id}/approve` | Human-approve draft & increment category approval streak (never auto-sends) | `{ draft_id?, notes? }` | `{ approval, draft, category, consecutive_approval_count, consecutive_threshold, threshold_reached, auto_send_executed: false }` | Email Assistant **Approve** |
| `POST` | `/api/v1/emails/{email_id}/reject` | Reject draft and reset category consecutive approval streak to `0` | `{ draft_id?, notes? }` | `{ approval, draft, category, consecutive_approval_count: 0 }` | Email Assistant **Reject** |
| `POST` | `/api/v1/emails/{email_id}/regenerate` | Generate a new AI draft version using KB evidence | `{ instructions? }` | `{ draft, validation, auto_send_executed: false }` | Email Assistant **Regenerate** |
| `POST` | `/api/v1/emails/{email_id}/escalate` | Escalate email and create an `Escalation` record | `{ reason, severity? }` | `{ escalation, email }` | Email Assistant **Escalate** |
| `POST` | `/api/v1/emails/{email_id}/feedback` | Save consultant feedback rating and notes | `{ draft_id?, rating, edited_diff?, comment? }` | `{ feedback }` | Email Assistant **Feedback** modal |

### 5. Meeting to Scope (`/api/v1/scope`)
| Method | Endpoint | Purpose | Input | Output | Used By |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/api/v1/scope/meetings` | Ingest transcript (JSON or `.txt`/`.md`/`.docx`/`.pdf`), extract requirements, check KB feasibility, compute PERT, create `ScopeVersion` | JSON `MeetingIngestJSON` OR Multipart `file` + metadata | `{ project, meeting, requirements, estimate, scope_version, analysis }` | Meeting & Scope upload/paste, live evals |
| `GET` | `/api/v1/scope/projects` | List consulting projects with requirement and version counts | Query `limit`, `offset` | `{ items }` | `apiClient.getScopeProjects` |
| `GET` | `/api/v1/scope/current` | Get latest active project formatted for the Scope UI | Optional Bearer JWT | `ScopeWorkspaceData` | Meeting & Scope page (`apiClient.getScopeWorkspace`) |
| `GET` | `/api/v1/scope/projects/{project_id}` | Get full project details, meetings, requirements, estimates, versions, diffs | Path `project_id` | Detailed project bundle | `apiClient.getScopeWorkspace` (version ID lookup) |
| `POST` | `/api/v1/scope/projects/{project_id}/versions/{version_id}/approve` | Lock a `ScopeVersion` baseline (blocks overwrite without authorization) | `{ allow_overwrite, authorization_reason? }` | `{ project, scope_version }` | Meeting & Scope **Lock baseline** |
| `POST` | `/api/v1/scope/projects/{project_id}/compare` | Compare follow-up transcript against baseline & generate revised version + diffs | JSON `CompareTranscriptJSON` OR Multipart `file` | `{ baseline_version_id, scope_version, estimate, changes, effort_delta }` | Meeting & Scope **Compare follow-up** |
| `GET` | `/api/v1/scope/projects/{project_id}/versions/{version_id}/export` | Download formatted proposal document (`?format=docx` or `pdf`) | Query `format` (`docx` \| `pdf`) | Binary `.docx` or `.pdf` download | Meeting & Scope **DOCX** / **PDF** export buttons |

---

## G. Database Documentation

### Database Engine & Drivers
- **Database**: **PostgreSQL 16** with the **`pgvector`** extension (`CREATE EXTENSION IF NOT EXISTS vector`).
- **Runtime Read/Write**: FastAPI endpoints use async SQLAlchemy 2.0 sessions (`AsyncSession` via `asyncpg`) injected with `Depends(get_db)`.
- **Schema Migrations**: Alembic uses synchronous SQLAlchemy (`psycopg`) configured in `backend/alembic/env.py` via `DATABASE_SYNC_URL`.

### Tables Overview (26 Tables)

#### 1. Core & Knowledge Brain (9 tables)
| Table | What it stores | Key Relationships & Indexes |
| --- | --- | --- |
| `users` | Consultant/admin/viewer accounts (`email`, `full_name`, `hashed_password`, `role`, `is_active`) | Owns `collections` and `conversations`; unique index on `email`. |
| `collections` | Logical groups of Knowledge Brain documents (`name`, `description`, `is_default`) | `owner_id` → `users.id`; has many `sources`. |
| `sources` | Ingested files, web pages, and sitemap articles (`title`, `source_type`, `source_url`, `storage_path`, `checksum`, `status`, `is_active`, `page_count`, `chunk_count`, `metadata_json`) | `collection_id` → `collections.id`; cascades to `document_pages`, `document_chunks`, `ingestion_jobs`. |
| `document_pages` | Exact page-level `raw_text` and `cleaned_text` for citation jumping & viewer highlighting | `source_id` → `sources.id`; unique index on `(source_id, page_number)`. |
| `document_chunks` | Overlapping text chunks with `embedding` (`Vector(384)`), `embedding_model`, `search_tsv` (`TSVECTOR`), `char_start`, `char_end` | `source_id` → `sources.id`, `page_id` → `document_pages.id`; **HNSW cosine index** on `embedding` (`m=16, ef_construction=64`) and **GIN index** on `search_tsv`. |
| `ingestion_jobs` | Tracks upload/crawl steps (`job_type`, `status`, `total_steps`, `completed_steps`, `error_message`) | `source_id` → `sources.id`. |
| `sitemap_sources` | Registered XML sitemaps (`sitemap_url`, `is_paused`, `connection_status`, `last_sync_status`, article/chunk counters) | `collection_id` → `collections.id`; unique `sitemap_url`. |
| `sitemap_articles` | Per-article sync state (`article_url`, `canonical_url`, `article_id`, `lastmod`, `content_hash`, `status`, `is_active`, `attempts`) | `sitemap_source_id` → `sitemap_sources.id`, `source_id` → `sources.id`. |
| `sitemap_sync_runs` | Audit history and `logs_json` for full/incremental/retry sitemap syncs | `sitemap_source_id` → `sitemap_sources.id`. |

#### 2. Conversational RAG & Escalations (4 tables)
| Table | What it stores | Key Relationships |
| --- | --- | --- |
| `conversations` | Knowledge Brain chat threads (`title`, `source_scope_ids` JSONB) | `user_id` → `users.id`, `collection_id` → `collections.id`. |
| `messages` | User & assistant turns (`role`, `content`, `model_used`, `provider_used`, `fallback_used`, `confidence_score`, `feedback`, `latency_ms`) | `conversation_id` → `conversations.id`. |
| `citations` | Verified chunk citations attached to an assistant message (`citation_number`, `page_number`, `quoted_text`, `score`) | `message_id` → `messages.id`, `source_id` → `sources.id`, `page_id` → `document_pages.id`, `chunk_id` → `document_chunks.id`. |
| `escalations` | Human-in-the-loop escalations (`source_entity_type`, `source_entity_id`, `reason`, `severity`, `status`, `resolution_notes`) | `user_id` → `users.id`, `assigned_to` → `users.id`. |

#### 3. Email Assistant (5 tables)
| Table | What it stores | Key Relationships |
| --- | --- | --- |
| `email_records` | Inbound client emails (`sender_email`, `sender_name`, `subject`, `raw_body`, `status`) | `user_id` → `users.id`; has many classifications, drafts, approvals, feedback. |
| `email_classifications` | AI triage output (`category`, `urgency`, `sentiment`, `risk_level`, `confidence`, `rationale`, `provider_used`, `model_used`) | `email_id` → `email_records.id`. |
| `email_drafts` | Versioned reply drafts (`version`, `subject`, `body`, `draft_status`, `citations_json`, `provider_used`) | `email_id` → `email_records.id`, `created_by` → `users.id`. |
| `email_approvals` | Audit log of human decisions (`decision`, `notes`, `consecutive_approval_count`) | `email_id` → `email_records.id`, `draft_id` → `email_drafts.id`, `reviewer_id` → `users.id`. |
| `email_feedback` | Consultant feedback (`rating`, `edited_diff`, `comment`) | `email_id` → `email_records.id`, `draft_id` → `email_drafts.id`, `user_id` → `users.id`. |

#### 4. Meeting to Scope (6 tables)
| Table | What it stores | Key Relationships |
| --- | --- | --- |
| `projects` | Consulting engagement projects (`name`, `client_name`, `status`, `current_scope_version_id`) | `owner_id` → `users.id`; has many meetings, requirements, estimates, scope versions. |
| `meetings` | Uploaded/pasted transcripts (`title`, `meeting_date`, `participants_json`, `transcript_text`, `summary`, `status`) | `project_id` → `projects.id`, `created_by` → `users.id`. |
| `requirements` | Extracted requirements (`code`, `title`, `description`, `category`, `priority`, `feasibility_status`, `feasibility_notes`, `supporting_citations_json`) | `project_id` → `projects.id`, `meeting_id` → `meetings.id`. |
| `estimates` | 3-point PERT totals & per-workstream `breakdown_json` (`optimistic_hours`, `likely_hours`, `pessimistic_hours`, `expected_hours`, `total_cost_estimate`) | `project_id` → `projects.id`, `scope_version_id` → `scope_versions.id`. |
| `scope_versions` | Versioned scope snapshots (`version_number`, `label`, `is_locked`, `snapshot_json`, `proposal_markdown`, `locked_at`) | `project_id` → `projects.id`, `locked_by` → `users.id`. |
| `scope_changes` | Diffs between scope versions (`change_type`, `entity_type`, `entity_ref`, `summary`, `details_json`) | `project_id` → `projects.id`, `from_version_id` & `to_version_id` → `scope_versions.id`. |

#### 5. Telemetry & Evaluations (2 tables)
| Table | What it stores | Key Relationships |
| --- | --- | --- |
| `ai_usage_logs` | Per-LLM-call audit log (`task_type`, `provider`, `model`, `fallback_used`, `status`, `error_type`, `token counts`, `latency_ms`, `request_id`) | `user_id` → `users.id`. |
| `evaluation_runs` | Persisted CSV benchmark results (`name`, `dataset_name`, `total_cases`, `passed_cases`, `failed_cases`, `avg_faithfulness`, `avg_relevancy`, `avg_latency_ms`, `results_json`) | `triggered_by` → `users.id`. |

---

## H. Complete Application Workflow

Here is a practical end-to-end walkthrough of using the application:

1. **Start the Stack**: Run `docker compose up --build` (or start PostgreSQL, FastAPI backend on `:8000`, and Next.js frontend on `:3000`).
2. **Sign In**: Open `http://localhost:3000`, click **Sign in** in the top-right corner, and click **Use dev login** (or enter your consultant credentials). The frontend stores your JWT Bearer token.
3. **Populate the Knowledge Brain (`/knowledge`)**:
   - Click **Add source** to upload PDFs, DOCX, Markdown, CSV, text files, or images (OCR), or enter a public HTTP(S) URL to crawl.
   - Or open the **Sitemap Manager** to register an XML sitemap (like Brilliant Directories Support), test connectivity, and run an ingestion or incremental sync.
4. **Ask Technical Questions (`/knowledge`)**:
   - Select which sources are in scope on the left panel and ask a question in the chat box.
   - Read the cited Markdown answer, click any `[1]` badge to jump to the exact page and highlighted passage in the right-hand **Document Viewer**, and give thumbs-up/down feedback.
   - If the Knowledge Brain lacks evidence, it abstains and logs an **Escalation** in the Ops drawer for human resolution.
5. **Triage & Draft Client Emails (`/emails`)**:
   - Click **Intake** to paste a client email or upload a `.eml`/`.txt` file.
   - Review the AI-detected **Category**, **Urgency**, **Sentiment**, **Risk**, and the Knowledge Brain-cited **Response draft**.
   - Edit the draft if needed, **Save edits** or **Regenerate** with instructions, then click **Approve** (or **Reject** / **Escalate**). No email is ever sent automatically.
6. **Convert Discovery Meetings to Scopes (`/scope`)**:
   - Upload or paste a discovery call transcript.
   - Inspect requirements separated into **Confirmed**, **AI Interpretation**, **Assumption**, and **Missing Info**, along with Knowledge Brain **Feasibility** badges and the **3-Point PERT** effort/cost table.
   - Lock the baseline (**Lock baseline**), compare a follow-up transcript later (**Compare follow-up**) to view Added/Modified/Removed diffs, and export the proposal as **DOCX** or **PDF**.
7. **Monitor & Verify (`/`, `/evaluations`, `/settings`)**:
   - Check KPI trends on the **Dashboard**, run CSV quality benchmarks on **Evaluations** (or via `python evals/run_evals.py --mode offline`), and test Gemini/Groq health or re-index embeddings under **Settings**.

---

## I. Common Errors and Troubleshooting

| Symptom / Error | Likely Cause | How to Fix |
| --- | --- | --- |
| **Yellow "Offline Preview Mode — Backend unreachable" banner** | Backend is not running on port `8000`, or `NEXT_PUBLIC_API_BASE_URL` in `frontend/.env.local` points to the wrong URL. | Start the backend (`uvicorn app.main:app --port 8000` or `docker compose up`), verify `http://localhost:8000/api/v1/health`, and check `frontend/.env.local`. |
| **"Authentication required for Knowledge Brain" / HTTP `401`** | Knowledge Brain endpoints require a JWT Bearer token (`get_current_user`) and you haven't signed in yet, or your token expired. | Click **Sign in** → **Use dev login** (in development) or log in with valid credentials. |
| **Database connection error (`could not translate host name "db"` or connection refused)** | Running backend locally on your machine while `.env` still uses `POSTGRES_HOST=db` (which only resolves inside Docker). | For local non-Docker runs, set `POSTGRES_HOST=localhost` and update `@db:5432` to `@localhost:5432` in `DATABASE_URL` and `DATABASE_SYNC_URL`. |
| **`pgvector` extension missing / `vector` type does not exist** | Using a standard PostgreSQL image/install without the `pgvector` extension. | Use the `pgvector/pgvector:pg16` Docker image or install `pgvector` for PostgreSQL 16, then re-run `alembic upgrade head`. |
| **`GEMINI_API_KEY is missing` / `GROQ_API_KEY is missing` / HTTP `502 ai_provider_error`** | API keys are empty in `.env`, invalid, or both primary and fallback providers failed/timed out. | Add valid `GEMINI_API_KEY` and `GROQ_API_KEY` to `.env`, restart the backend, and test via **Settings → Test connectivity**. |
| **HTTP `400 ssrf_blocked` when adding a URL or sitemap** | The URL uses a non-HTTP(S) scheme, points to `localhost`/`.internal`, or resolves to a private/loopback IP address. | Use a publicly reachable `http://` or `https://` URL. |
| **HTTP `422 validation_error` on file upload** | File is empty, exceeds `MAX_UPLOAD_SIZE_MB` (default 25 MB), or has an unsupported extension. | Check file size and use supported extensions (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.html`, `.htm`, `.png`, `.jpg`, `.jpeg`, `.webp` for Knowledge; `.eml`, `.txt` for Emails; `.txt`, `.md`, `.docx`, `.pdf` for Meetings). |
| **HTTP `403` "Scope baseline is already locked..."** | Attempting to re-lock an already locked `ScopeVersion` without `allow_overwrite=true` and an `authorization_reason`. | Pass `allow_overwrite: true` with a non-empty `authorization_reason`, or create a new version via `/compare`. |
| **CORS error in browser console** | Frontend origin (e.g., a custom port or domain) is not listed in backend `CORS_ORIGINS`. | Add your frontend origin to `CORS_ORIGINS` in `.env` (comma-separated) and restart the backend. |
| **Slow first Knowledge Brain ingestion/query** | `sentence-transformers` downloads `BAAI/bge-small-en-v1.5` from HuggingFace on first use. | Wait for the initial model download (cached in `hf_cache` in Docker) or set `EMBEDDING_OFFLINE_DETERMINISTIC=true` for offline tests. |

### Useful Verification Commands
- **Run backend tests**:
  ```powershell
  cd backend
  pytest
  ```
- **Run offline CSV evaluations**:
  ```powershell
  python evals/run_evals.py --mode offline
  ```
- **Check frontend lint & build**:
  ```powershell
  cd frontend
  npm run lint
  npm run build
  ```
