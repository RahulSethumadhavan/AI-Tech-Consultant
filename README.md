# AI Tech Consultant

An enterprise B2B SaaS platform for technical consulting teams, uniting a **Knowledge Brain** (hybrid `pgvector` + `tsvector` RAG with page-level citation jumping), an **Email Assistant** (Groq 8-category triage, Knowledge Brain grounding, and human-in-the-loop approval gates), and a **Meeting & Scope Agent** (4-bucket requirement extraction, feasibility validation, 3-point PERT estimation, baseline locking/diffing, and DOCX/PDF proposal export).

---

## Core Modules

1. **Knowledge Brain (`/knowledge`)**
   - Multi-format ingestion (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, images via Gemini Vision OCR) and SSRF-guarded web/sitemap crawling (`robots.txt` aware, SHA-256 deduplicated).
   - Local `sentence-transformers` embeddings (`BAAI/bge-small-en-v1.5` default, `all-MiniLM-L6-v2` supported; 384-dim) stored in **PostgreSQL 16 + `pgvector`**.
   - Hybrid retrieval fusing `pgvector` HNSW cosine similarity and PostgreSQL native `tsvector` + `GIN` keyword ranking via Reciprocal Rank Fusion (RRF, $k=60$).
   - Denser AI 3-panel workspace: collapsible source library (`All sources` / `N selected` scoping), grounded Gemini chat with clickable `[n]` citation pills, and a Document Viewer paper sheet that jumps to the cited page and highlights the quoted passage in `#FEF08A`.
   - Automatic insufficient-evidence abstention and escalation queue creation.
2. **Email Assistant (`/emails`)**
   - Manual JSON and `.eml`/`.txt` email intake.
   - Groq (`llama-3.3-70b-versatile`) classification across 8 categories (`How-to`, `Troubleshooting`, `Project requests`, `Refunds and cancellations`, `Complaints`, `Quote requests`, `Follow-ups`, `Other`) with urgency, sentiment, and risk scoring.
   - Knowledge Brain citation grounding, draft validation, inline editing, explicit `"AI-Generated Draft"` vs `"Human-Approved"` state tracking, and per-category consecutive approval streak monitoring (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`). Never auto-sends externally.
3. **Meeting & Scope Agent (`/scope`)**
   - Ingests `.txt`, `.md`, `.docx`, `.pdf`, or raw meeting transcripts.
   - Gemini extraction separating `confirmed`, `ai_interpretation`, `assumption`, and `missing_info` items, plus Knowledge Brain feasibility classification (`existing_config`, `existing_with_limitations`, `custom_development`, `requires_clarification`).
   - 3-point PERT effort estimation, immutable `ScopeVersion` baseline locking, follow-up transcript comparison (`Added` / `Modified` / `Removed` diffs & effort deltas), and downloadable `.docx` / `.pdf` proposal export.
4. **Operational Telemetry, Evaluations & Settings (`/`, `/evaluations`, `/settings`)**
   - Real PostgreSQL dashboard aggregations (`/api/v1/dashboard/summary`), CSV evaluation suite runner (`/api/v1/evaluations/run`), and Gemini/Groq health + routing table inspection (`/api/v1/settings/providers`).

---

## Prerequisites

- **Docker Desktop** (Engine + Docker Compose v2) for containerized PostgreSQL 16 (`pgvector/pgvector:pg16`), backend, and frontend.
- **Python 3.12** (tested locally with `Python 3.12.16` in `backend/.venv`) for local backend execution and tests.
- **Node.js 20+** (observed locally with `Node v24.14.0`; `frontend/Dockerfile` uses `node:20-alpine`) and `npm`.
- Optional for live LLM calls: **Google Gemini API key** and **Groq API key** (not required for offline unit tests or offline evaluations).

---

## Environment Configuration

Copy [`.env.example`](.env.example) to `.env` at the repository root and set credentials:

```bash
cp .env.example .env
```

Key configuration variables (defined in [`.env.example`](.env.example) and loaded by [`backend/app/core/config.py`](backend/app/core/config.py)):

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `consultant` / `consultant_dev_pass` / `ai_tech_consultant` | PostgreSQL credentials |
| `DATABASE_URL` | `postgresql+asyncpg://consultant:consultant_dev_pass@db:5432/ai_tech_consultant` | Async runtime SQLAlchemy DSN |
| `DATABASE_SYNC_URL` | `postgresql+psycopg://consultant:consultant_dev_pass@db:5432/ai_tech_consultant` | Sync Alembic migration DSN |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | `""` / `gemini-3.5-flash` | Backend-only Gemini key & model |
| `GROQ_API_KEY` / `GROQ_MODEL` | `""` / `llama-3.3-70b-versatile` | Backend-only Groq key & model |
| `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION` / `EMBEDDING_BATCH_SIZE` | `BAAI/bge-small-en-v1.5` / `384` / `32` | Local `sentence-transformers` config |
| `JWT_SECRET` / `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | dev secret / `HS256` / `1440` | JWT Bearer authentication |
| `CRAWL_API_TOKEN` | dev bearer token | Auth token for scheduled crawl endpoint |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed frontend origins |
| `MAX_UPLOAD_SIZE_MB` | `25` | Upload payload cap |
| `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD` | `5` | Consecutive approval tracking threshold |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000/api/v1` | Frontend public API base URL (no secrets) |

---

## Running the Platform

### Option 1: Docker Compose (Recommended)

Ensure Docker Desktop is running, then build and start `db`, `backend` (runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000`), and `frontend`:

```bash
docker compose up --build
```

- **Frontend:** `http://localhost:3000`
- **Backend API & Docs:** `http://localhost:8000/api/v1/health` and `http://localhost:8000/docs`
- **Database:** `localhost:5432` (`pgvector/pgvector:pg16`, persistent `pgdata` volume)

### Option 2: Local Development (Without Full Compose)

1. **Database:** Start a PostgreSQL 16 + `pgvector` instance matching `DATABASE_URL` / `DATABASE_SYNC_URL` (e.g., `docker compose up -d db`).
2. **Backend:**
   ```bash
   cd backend
   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   alembic upgrade head
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
3. **Frontend:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

---

## GitHub Actions Scheduled Crawl Setup

The workflow [`.github/workflows/scheduled-crawl.yml`](.github/workflows/scheduled-crawl.yml) runs daily at `02:00 UTC` (and supports manual `workflow_dispatch` with optional `collection_id` and `source_id` inputs) to trigger `POST /api/v1/knowledge/ingestion/run` and verify `GET /api/v1/knowledge/ingestion/status`.

Configure these in your GitHub repository **Settings -> Secrets and variables -> Actions**:

1. **Repository Secret `CRAWL_API_TOKEN`:** Must match `CRAWL_API_TOKEN` in your deployed backend `.env`.
2. **Repository Variable (or Secret) `API_BASE_URL`:** Public base URL of your deployed backend (e.g., `https://api.example.com/api/v1` or `https://api.example.com`).

---

## Testing & Evaluations

### Backend Test Suite (`pytest`)

Run from inside `backend/` (uses `backend/pytest.ini`):

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

Latest observed result on disk: **`62 passed, 2 warnings in 19.20s`** across `test_ai_router.py`, `test_api_endpoints.py`, `test_config_and_logging.py`, `test_dashboard_and_evals.py`, `test_email_and_scope.py`, `test_knowledge_pipeline.py`, `test_models_and_alembic.py`, and `test_security.py`.

### Frontend Typecheck, Lint & Build

Run from inside `frontend/`:

```bash
cd frontend
npm install
npx tsc --noEmit
npm run lint
npm run build
```

### Offline & Live Evaluation Suite

Run from the repository root (details in [`EVALS.md`](EVALS.md)):

```powershell
backend\.venv\Scripts\python.exe evals/run_evals.py --mode offline
```

For live mode against a running backend:

```powershell
backend\.venv\Scripts\python.exe evals/run_evals.py --mode live --api-base-url http://localhost:8000/api/v1
```

---

## Troubleshooting & Known Limitations

- **Docker Desktop Stopped:** If `docker compose up` fails to connect to the Docker daemon (`docker info` exits non-zero), start Docker Desktop before running Compose or `alembic upgrade head`.
- **Missing `GEMINI_API_KEY` / `GROQ_API_KEY`:** All 62 backend unit/route tests and `--mode offline` evaluations run cleanly without live API keys using mocked providers and deterministic offline scoring. Live `/api/v1/knowledge/query`, `/api/v1/emails/analyze`, `/api/v1/scope/meetings`, and `/api/v1/settings/providers/check?live=true` require valid backend keys in `.env`.
- **Offline Preview Mode in Frontend:** When the backend API is unreachable, `frontend/src/lib/api.ts` detects connection errors and displays a clearly labeled offline preview notice rather than silently failing; when the backend is live with an empty database, real zero counts and empty states are displayed.
- **First Embedding Model Download:** The first live ingestion run with `BAAI/bge-small-en-v1.5` downloads HuggingFace weights (~130 MB) into `hf_cache` (`/root/.cache/huggingface` in Docker).
- **Running `pytest` from Root:** Always invoke `pytest` from `backend/` (`cd backend && .\.venv\Scripts\pytest.exe -v`) so `backend/pytest.ini` configures `pythonpath` for `app.*` imports.
