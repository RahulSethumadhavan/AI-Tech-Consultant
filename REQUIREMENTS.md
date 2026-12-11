# Requirements & Traceability Matrix — AI Tech Consultant

**Version:** Phase 11 Synchronized Baseline  
**Purpose:** Complete requirement-to-implementation traceability across Module 1 (Knowledge Brain), Module 2 (Email Assistant), Module 3 (Meeting & Scope Agent), Tech Stack, Security, Performance, and End-to-End Workflows A–D.

> **Status Legend:**
> - `Implemented & Tested` — Code implemented on disk and verified in automated tests (`62 passed` backend `pytest`, `32/32` offline evals, or Phase 1 frontend build).
> - `Implemented (UI Finalizing)` — Backend implemented & tested; frontend live API wiring / Phase 10 UI polish completing in `frontend/`.

---

## 1. Module 1 — Knowledge Brain (22 Capabilities)

| ID | Capability | Backend Target (Router / Service / Model) | Frontend Target (Route / Component) | Verification / Test | Status |
| --- | --- | --- | --- | --- | --- |
| **M1-01** | Multi-format document upload (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, images) | `POST /api/v1/knowledge/sources` (multipart), `parser.py`, `Source`, `IngestionJob` | `/knowledge` `AddSourceDialog.tsx` | `test_knowledge_pipeline.py::test_parser_pdf_docx_txt_csv_html_and_image_ocr` | Implemented & Tested |
| **M1-02** | Web URL & sitemap crawling with HTML text extraction | `POST /api/v1/knowledge/sources` (JSON crawl), `crawler.py` (`selectolax`/`beautifulsoup4`) | `/knowledge` `AddSourceDialog.tsx` | `test_knowledge_pipeline.py::test_crawler_robots_dedup_sitemap_depth_and_redirect_ssrf` | Implemented & Tested |
| **M1-03** | Scheduled automated recrawl via GitHub Actions | `POST /api/v1/knowledge/ingestion/run` + `verify_crawl_token`, `.github/workflows/scheduled-crawl.yml` | `/settings` crawl status | `test_dashboard_and_evals.py::test_docker_compose_frontend_dockerfile_and_github_workflow_validity` | Implemented & Tested |
| **M1-04** | Page-level text extraction & persistent page storage | `DocumentPage`, `GET /api/v1/knowledge/documents/{document_id}/pages` | `/knowledge` `DocumentViewerPanel.tsx` | `test_knowledge_pipeline.py::test_knowledge_api_routes_end_to_end` | Implemented & Tested |
| **M1-05** | Deterministic chunking with overlap, page numbers & character offsets | `chunk_pages` (`parser.py`), `DocumentChunk` (`page_id`, `char_start`, `char_end`) | `/knowledge` `SourcesPanel.tsx` chunk telemetry | `test_knowledge_pipeline.py::test_chunker_preserves_page_id_and_exact_char_offsets` | Implemented & Tested |
| **M1-06** | Local dense vector embeddings via `sentence-transformers` | `LocalEmbedder` (`embedder.py`: `BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`, `Vector(384)`, batch 32) | `/settings` Embedding selector & `/knowledge` reindex | `test_knowledge_pipeline.py::test_embedder_deterministic_mode_and_reindex` | Implemented & Tested |
| **M1-07** | Semantic similarity search using `pgvector` HNSW cosine index | `DocumentChunk.embedding` HNSW index, `retrieval.py` | `/knowledge` RAG pipeline | `test_models_and_alembic.py::test_document_chunks_vector_tsvector_and_indexes` | Implemented & Tested |
| **M1-08** | Lexical full-text search using PostgreSQL native `tsvector` + GIN | `DocumentChunk.search_tsv` (`TSVECTOR` + `GIN`), `websearch_to_tsquery` | `/knowledge` RAG pipeline | `test_knowledge_pipeline.py::test_retrieve_evidence_executes_hybrid_queries_with_filters` | Implemented & Tested |
| **M1-09** | Hybrid retrieval via Reciprocal Rank Fusion (RRF, $k=60$) | `reciprocal_rank_fusion` & `retrieve_evidence` (`retrieval.py`) | `/knowledge`, `/emails`, `/scope` shared retrieval | `test_knowledge_pipeline.py::test_reciprocal_rank_fusion_merges_and_ranks_overlap_highest` | Implemented & Tested |
| **M1-10** | Collection & source-scope filtering (`All sources` vs `N selected`) | `Collection`, `collection_id` / `source_ids[]` filters in `retrieve_evidence` | `/knowledge` `SourcesPanel.tsx` + `ChatPanel.tsx` scope | `test_knowledge_pipeline.py::test_retrieve_evidence_executes_hybrid_queries_with_filters` | Implemented & Tested |
| **M1-11** | Grounded RAG answer synthesis via Gemini (`gemini-2.5-flash`) | `POST /api/v1/knowledge/query`, `rag.py`, `AIProviderRouter` (`rag_qa`) | `/knowledge` `ChatPanel.tsx` `#F1F5F9` cards | `test_knowledge_pipeline.py::test_rag_verifies_citations_strips_hallucinations_and_escalates_when_empty` | Implemented & Tested |
| **M1-12** | Inline numbered citations `[1][2]` persisted with chunk/page spans | `Citation` (`source_id`, `chunk_id`, `page_id`, `page_number`, `quoted_text`) | `/knowledge` `ChatPanel.tsx` blue circular `[n]` badges | `test_knowledge_pipeline.py::test_rag_verifies_citations_strips_hallucinations_and_escalates_when_empty` | Implemented & Tested |
| **M1-13** | Citation click-to-jump Document Viewer with `#FEF08A` highlight | `GET /api/v1/knowledge/documents/{document_id}/pages` & `/file` | `/knowledge` `DocumentViewerPanel.tsx` | Phase 1 UI build + Phase 10 live wiring | Implemented (UI Finalizing) |
| **M1-14** | In-document search, zoom (`-/92%/+`), and page navigation (`< input / total >`) | `GET /api/v1/knowledge/documents/{document_id}/pages` | `/knowledge` `DocumentViewerPanel.tsx` toolbar | Phase 1 UI build | Implemented & Tested |
| **M1-15** | Multi-turn conversation threads & search history | `Conversation`, `Message`, `GET /knowledge/conversations`, `GET /conversations/{id}/messages` | `/knowledge` `ChatPanel.tsx` utility rail & stream | `test_knowledge_pipeline.py::test_knowledge_api_routes_end_to_end` | Implemented & Tested |
| **M1-16** | Answer feedback (thumbs up/down), copy & regenerate actions | `POST /api/v1/knowledge/messages/{message_id}/feedback` | `/knowledge` `ChatPanel.tsx` action row | `test_knowledge_pipeline.py::test_knowledge_api_routes_end_to_end` | Implemented & Tested |
| **M1-17** | Low-confidence & missing-knowledge detection (abstention) | `rag.py` `insufficient_evidence` + confidence check | `/knowledge` abstention indicator | `test_knowledge_pipeline.py::test_rag_verifies_citations_strips_hallucinations_and_escalates_when_empty` | Implemented & Tested |
| **M1-18** | Escalation workflow for unanswered or low-confidence queries | `Escalation`, `GET /knowledge/escalations`, `POST /escalations/{id}/resolve` | `AppShell.tsx` escalation popover + `/knowledge` | `test_knowledge_pipeline.py::test_knowledge_api_routes_end_to_end` | Implemented & Tested |
| **M1-19** | Ingestion job lifecycle tracking & deduplication | `IngestionJob`, `GET /api/v1/knowledge/ingestion/status` | `/knowledge` `SourcesPanel.tsx` status dots | `test_knowledge_pipeline.py::test_ingestion_pipeline_tracks_steps_and_skips_duplicate` | Implemented & Tested |
| **M1-20** | Collection organization, source deletion & model re-indexing | `GET/POST /knowledge/collections`, `DELETE /knowledge/sources/{id}`, `POST /knowledge/reindex` | `/knowledge` `SourcesPanel.tsx` + `/settings` | `test_knowledge_pipeline.py::test_knowledge_api_routes_end_to_end` | Implemented & Tested |
| **M1-21** | Knowledge usage telemetry (Sources, Chunks, Queries) | `GET /api/v1/dashboard/summary` | `/knowledge` footer telemetry & `/` KPI cards | `test_dashboard_and_evals.py::test_dashboard_summary_populated_db_aggregates_real_rows` | Implemented & Tested |
| **M1-22** | Left/Center/Right 3-panel collapse, resize & composer utility rail | — | `/knowledge` `page.tsx` + 3 panels | Phase 1 UI build (`tsc`, `lint`, `next build`) | Implemented & Tested |

---

## 2. Module 2 — Email Assistant (18 Capabilities + 8 Categories)

### 2.1 Capabilities (`M2-01` – `M2-18`)

| ID | Capability | Backend Target (Router / Service / Model) | Frontend Target (Route / Component) | Verification / Test | Status |
| --- | --- | --- | --- | --- | --- |
| **M2-01** | Manual JSON email intake | `POST /api/v1/emails/analyze` (JSON), `parse_manual_email`, `EmailRecord` | `/emails` Intake form | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-02** | `.eml` / `.txt` email upload & parsing | `POST /api/v1/emails/analyze` (multipart), `parse_email_bytes` | `/emails` `.eml`/`.txt` upload | `test_email_and_scope.py::test_parse_eml_and_txt_and_reject_invalid` | Implemented & Tested |
| **M2-03** | Built-in sample email loader | Client sample presets | `/emails` Sample loader | Phase 1 UI build | Implemented & Tested |
| **M2-04** | Filterable email triage queue & detail view | `GET /api/v1/emails`, `GET /api/v1/emails/{email_id}` | `/emails` Email queue list | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-05** | Automated 8-category classification via Groq (`llama-3.3-70b-versatile`) | `EmailAssistantService`, `AIProviderRouter` (`email_classify`), `EmailClassification` | `/emails` Category badge | `test_email_and_scope.py::test_email_categories_and_draft_validation` | Implemented & Tested |
| **M2-06** | Urgency scoring (`low`, `medium`, `high`, `critical`) | `EmailClassification.urgency` | `/emails` Urgency badge | `test_email_and_scope.py::test_email_categories_and_draft_validation` | Implemented & Tested |
| **M2-07** | Sentiment analysis | `EmailClassification.sentiment` | `/emails` Sentiment badge | `test_email_and_scope.py::test_email_categories_and_draft_validation` | Implemented & Tested |
| **M2-08** | Risk level & risk flag detection | `EmailClassification.risk_level`, `validate_email_draft` | `/emails` Risk badge & validation alerts | `test_email_and_scope.py::test_email_categories_and_draft_validation` | Implemented & Tested |
| **M2-09** | Shared Knowledge Brain retrieval for email grounding | `retrieve_evidence` (`knowledge/retrieval.py`) called by `EmailAssistantService` | `/emails` Supporting KB citations | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-10** | Clickable Knowledge Brain citations inside email workspace | `EmailDraft.citations_json` | `/emails` citation list | Phase 1 UI build + Phase 10 wiring | Implemented (UI Finalizing) |
| **M2-11** | KB-grounded draft generation via Groq (`llama-3.3-70b-versatile`) | `EmailAssistantService`, `AIProviderRouter` (`email_draft`), `EmailDraft` | `/emails` Draft pane | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-12** | Explicit `"AI-Generated Draft"` vs `"Human-Approved"` state labeling | `EmailDraft.draft_status`, `auto_send_executed=False` | `/emails` Draft state banner | `test_email_and_scope.py::test_email_consecutive_approval_tracking_and_escalation` | Implemented & Tested |
| **M2-13** | Inline human editing of generated draft + grounding re-validation | `PUT /api/v1/emails/{email_id}/draft` | `/emails` Draft editor | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-14** | Explicit Human-in-the-Loop Approve & Reject actions | `POST /api/v1/emails/{email_id}/approve`, `POST /api/v1/emails/{email_id}/reject`, `EmailApproval` | `/emails` Approve / Reject controls | `test_email_and_scope.py::test_email_consecutive_approval_tracking_and_escalation` | Implemented & Tested |
| **M2-15** | Draft regeneration with optional consultant instructions | `POST /api/v1/emails/{email_id}/regenerate` | `/emails` Regenerate control | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-16** | Escalation from Email Assistant to `Escalation` queue | `POST /api/v1/emails/{email_id}/escalate`, `Escalation` | `/emails` Escalate button | `test_email_and_scope.py::test_email_consecutive_approval_tracking_and_escalation` | Implemented & Tested |
| **M2-17** | Post-decision reviewer feedback capture | `POST /api/v1/emails/{email_id}/feedback`, `EmailFeedback` | `/emails` Feedback form | `test_email_and_scope.py::test_emails_api_routes_end_to_end` | Implemented & Tested |
| **M2-18** | Consecutive approval governance (`EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`) | `GET /api/v1/emails/stats`, `consecutive_approval_count` per category | `/emails` Approval stats & streak badge | `test_email_and_scope.py::test_email_consecutive_approval_tracking_and_escalation` | Implemented & Tested |

### 2.2 Eight Triage Categories (`M2-CAT-01` – `M2-CAT-08`)

Exact categories implemented in `backend/app/services/email/assistant.py` and evaluated in `evals/datasets/email_classification.csv`:

| ID | Exact Category Label | Description & Triage Intent |
| --- | --- | --- |
| **M2-CAT-01** | `How-to` | Configuration guides, SSO/API usage instructions, onboarding how-to questions |
| **M2-CAT-02** | `Troubleshooting` | Errors (`502`, latency spikes, failing syncs), diagnostics, and incident triage |
| **M2-CAT-03** | `Project requests` | New consulting engagements, MVP builds, architecture discovery workshops |
| **M2-CAT-04** | `Refunds and cancellations` | Retainer termination, prorated refunds, subscription cancellation requests |
| **M2-CAT-05** | `Complaints` | Escalated dissatisfaction, missed deadlines, unapproved scope/billing disputes |
| **M2-CAT-06** | `Quote requests` | Pricing breakdowns, SOW cost estimates, licensing/services quotes |
| **M2-CAT-07** | `Follow-ups` | Status check-ins, post-meeting circle-backs, pending deliverable reminders |
| **M2-CAT-08** | `Other` | Speaking invitations, administrative notes, non-categorized inquiries |

---

## 3. Module 3 — Meeting & Scope Agent (20 Capabilities)

| ID | Capability | Backend Target (Router / Service / Model) | Frontend Target (Route / Component) | Verification / Test | Status |
| --- | --- | --- | --- | --- | --- |
| **M3-01** | Project container creation & listing | `GET /api/v1/scope/projects`, `GET /projects/{id}`, `GET /scope/current`, `Project` | `/scope` Project header & selector | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-02** | Meeting transcript upload & JSON/multipart ingestion (`.txt`, `.md`, `.docx`, `.pdf`) | `POST /api/v1/scope/meetings`, `parse_transcript_bytes`, `Meeting` | `/scope` Transcript upload & intake | `test_email_and_scope.py::test_transcript_parsing_docx_and_pdf_and_pert` | Implemented & Tested |
| **M3-03** | Interactive transcript viewer | `GET /api/v1/scope/projects/{project_id}`, `GET /api/v1/scope/current` | `/scope` Transcript viewer pane | Phase 1 UI build + Phase 10 wiring | Implemented (UI Finalizing) |
| **M3-04** | Multimodal/Vision OCR support for diagrams & slides | `AIProviderRouter` (`AITaskType.VISION_OCR` -> Gemini Vision) | `/knowledge` & `/scope` image attachment support | `test_ai_router.py::test_vision_ocr_does_not_fallback_to_groq` | Implemented & Tested |
| **M3-05** | Automated requirement extraction from transcripts | `ScopeAgentService.ingest_meeting_and_scope`, `Requirement` | `/scope` Meeting analysis action | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-06** | Requirement certainty bucket: `confirmed` | `Requirement.certainty = "confirmed"` | `/scope` Requirements table (`#16A34A` badge) | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-07** | Requirement certainty bucket: `ai_interpretation` | `Requirement.certainty = "ai_interpretation"` | `/scope` Requirements table (`#2563EB` badge) | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-08** | Requirement certainty bucket: `assumption` | `Requirement.certainty = "assumption"` | `/scope` Requirements table (`#D97706` badge) | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-09** | Requirement certainty bucket: `missing_info` | `Requirement.certainty = "missing_info"` | `/scope` Requirements table (`#DC2626` badge) | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-10** | Knowledge Brain feasibility classification (`existing_config`, `existing_with_limitations`, `custom_development`, `requires_clarification`) | `ScopeAgentService` using `retrieve_evidence` (never treats missing KB hits as unsupported) | `/scope` Feasibility badges | `test_email_and_scope.py::test_scope_missing_kb_evidence_never_marks_unsupported` | Implemented & Tested |
| **M3-11** | Structured dependencies, constraints, risks, acceptance criteria & timeline extraction | `ScopeVersion` / `analysis` payload | `/scope` Scope summary & tabs | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-12** | Open clarification questions from `missing_info` items | Extracted open questions in `ScopeAgentService` | `/scope` Missing Info panel | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-13** | 3-point AI-assisted PERT effort estimation (`optimistic`, `likely`, `pessimistic`, `expected`) | `Estimate`, PERT formula $(O + 4M + P)/6$ | `/scope` 3-Point Estimate card (`tabular-nums`) | `test_email_and_scope.py::test_transcript_parsing_docx_and_pdf_and_pert` | Implemented & Tested |
| **M3-14** | Estimation assumptions, hourly rate & confidence metadata | `Estimate` (`assumptions_json`, `confidence`, `hourly_rate`) | `/scope` Estimate breakdown | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-15** | Structured client proposal Markdown generation | `ScopeVersion.proposal_markdown` | `/scope` Proposal preview tab | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-16** | Real downloadable DOCX (`python-docx`) & PDF (`reportlab`) proposal export | `GET /api/v1/scope/projects/{project_id}/versions/{version_id}/export?format=docx\|pdf` | `/scope` Export DOCX / PDF buttons | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-17** | Immutable baseline scope locking (blocks overwrite without authorization) | `POST /api/v1/scope/projects/{project_id}/versions/{version_id}/approve` | `/scope` Lock Baseline button | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-18** | Follow-up transcript comparison (`Added`, `Modified`, `Removed`, `Out-of-scope`) | `POST /api/v1/scope/projects/{project_id}/compare`, `ScopeChange` | `/scope` Scope Comparison tab | `test_email_and_scope.py::test_scope_lifecycle_lock_compare_and_docx_pdf_export` | Implemented & Tested |
| **M3-19** | Effort delta & revised `ScopeVersion` calculation | `effort_delta` in `/compare` response | `/scope` Comparison delta summary | `test_email_and_scope.py::test_scope_api_routes_end_to_end` | Implemented & Tested |
| **M3-20** | Full LLM usage, latency & fallback auditing | `AIUsageLog` persisted by `AIProviderRouter` | `/settings` & `/` telemetry | `test_ai_router.py::test_explicit_fallback_from_gemini_to_groq_is_never_silent` | Implemented & Tested |

---

## 4. Tech Stack Traceability (`TS-01` – `TS-10`)

| ID | Stack Layer | Selected Technology (Verified on Disk) | File Target | Status |
| --- | --- | --- | --- | --- |
| **TS-01** | Frontend Framework | Next.js `15.2.3` (App Router), React `19`, TypeScript `5.7.3` | `frontend/package.json`, `frontend/src/app/` | Implemented & Tested |
| **TS-02** | Frontend Styling & UI | Tailwind CSS `4.0.9`, Lucide React `0.475.0`, Recharts `2.15.1`, React Markdown `9.0.3`, React Hook Form + Zod, TanStack Query `5.66.0` | `frontend/package.json`, `frontend/src/components/ui/` | Implemented & Tested |
| **TS-03** | Backend API | FastAPI `0.115.6` + Uvicorn `0.34.0` (Python `3.12`) + Pydantic `2.10.4` | `backend/requirements.txt`, `backend/app/main.py` | Implemented & Tested |
| **TS-04** | Primary Database (ADR-001) | PostgreSQL 16 (`pgvector/pgvector:pg16`) + `pgvector` `0.3.6` + native `tsvector` (`GIN`) | `docker-compose.yml`, `backend/alembic/versions/0001_initial_schema.py` | Implemented & Tested |
| **TS-05** | ORM & Migrations | SQLAlchemy `2.0.36` (`asyncpg` `0.30.0`, `psycopg` `3.2.3`) + Alembic `1.14.0` | `backend/app/core/database.py`, `backend/alembic/` | Implemented & Tested |
| **TS-06** | Local Embeddings | `sentence-transformers` `3.3.1` (`BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`) | `backend/app/services/knowledge/embedder.py` | Implemented & Tested |
| **TS-07** | Primary Reasoning LLM | Google Gemini (`google-genai` `1.2.0`, `gemini-2.5-flash`) | `backend/app/services/ai/gemini_client.py` | Implemented & Tested |
| **TS-08** | Fast Triage & Fallback LLM | Groq (`groq` `0.13.1`, `llama-3.3-70b-versatile`) | `backend/app/services/ai/groq_client.py` | Implemented & Tested |
| **TS-09** | Document & Export Tooling | `pypdf`, `pdfplumber`, `python-docx`, `pillow`, `selectolax`, `beautifulsoup4`, `reportlab` | `backend/requirements.txt` | Implemented & Tested |
| **TS-10** | DevOps & Evaluations | Docker Compose, `frontend/Dockerfile`, `.github/workflows/scheduled-crawl.yml`, `pytest` `8.3.4`, `evals/run_evals.py` | `docker-compose.yml`, `evals/` | Implemented & Tested |

---

## 5. Security & Performance (`SEC-01`–`SEC-09`, `PERF-01`–`PERF-07`)

| ID | Control / Target | Verified Implementation | Test Coverage | Status |
| --- | --- | --- | --- | --- |
| **SEC-01** | JWT Bearer Auth (`HS256`, `passlib[bcrypt]`) | `backend/app/core/security.py`, `auth.py` | `test_security.py`, `test_api_endpoints.py` | Implemented & Tested |
| **SEC-02** | Scheduled Crawl Token (`CRAWL_API_TOKEN`) | `verify_crawl_token` in `security.py` + `knowledge.py` | `test_security.py::test_verify_crawl_token` | Implemented & Tested |
| **SEC-03** | SSRF Prevention (scheme + DNS + redirect re-check) | `validate_crawl_url` in `security.py` + `crawler.py` | `test_security.py` (15 SSRF cases) + `test_knowledge_pipeline.py` | Implemented & Tested |
| **SEC-04** | Upload Validation (`MAX_UPLOAD_SIZE_MB=25`, `sanitize_filename`) | `security.py` + `knowledge.py` | `test_security.py::test_upload_validation_rules` | Implemented & Tested |
| **SEC-05** | Prompt Injection Isolation | `wrap_untrusted_evidence` in `security.py` + `rag.py` | `test_security.py::test_prompt_injection_delimiter_neutralizes_closing_tags` | Implemented & Tested |
| **SEC-06** | Human Approval Gate (No Auto-Send) | `EmailAssistantService` (`auto_send_executed=False`) | `test_email_and_scope.py` | Implemented & Tested |
| **SEC-07** | Secret Isolation (Backend-only keys) | `.gitignore`, `.env.example`, `config.py` | `test_config_and_logging.py` | Implemented & Tested |
| **SEC-08** | CORS Allowlist (`CORS_ORIGINS`) | `CORSMiddleware` in `backend/app/main.py` | `test_config_and_logging.py` | Implemented & Tested |
| **SEC-09** | Safe Structured Logging | `mask_secrets` + JSON formatter in `logging.py` | `test_config_and_logging.py` | Implemented & Tested |
| **PERF-01** | HNSW `Vector(384)` + GIN `tsvector` Indexes | `0001_initial_schema.py` | `test_models_and_alembic.py` | Implemented & Tested |
| **PERF-02** | Batched Local Embeddings (`EMBEDDING_BATCH_SIZE=32`) | `LocalEmbedder` in `embedder.py` | `test_knowledge_pipeline.py` | Implemented & Tested |
| **PERF-03** | Async Non-Blocking I/O (`asyncpg`, `httpx`) | `database.py`, `crawler.py`, AI clients | `pytest-asyncio` suite (62 passed) | Implemented & Tested |
| **PERF-04** | Low-Latency Email Triage via Groq | `AITaskType.EMAIL_CLASSIFY/DRAFT` -> Groq | `test_ai_router.py` | Implemented & Tested |
| **PERF-05** | Bounded Retries & Timeouts (`tenacity`, `AI_REQUEST_TIMEOUT_SECONDS=30`) | `provider_router.py` | `test_ai_router.py` | Implemented & Tested |
| **PERF-06** | Client Caching & Offline Fallback | TanStack Query + `frontend/src/lib/api.ts` | Phase 1 UI build | Implemented & Tested |
| **PERF-07** | Tabular Numeric Telemetry | `JetBrains Mono` + `tabular-nums` | `frontend/src/app/` | Implemented & Tested |

---

## 6. End-to-End Workflows (`WF-A` – `WF-D`)

| Workflow | Flow Summary | Verified Endpoints & Files | Status |
| --- | --- | --- | --- |
| **Workflow A** | Upload/crawl -> `DocumentPage` + `DocumentChunk` (`Vector(384)` + `tsvector`) -> Hybrid RRF -> Gemini RAG with `[n]` citations -> Viewer page jump + `#FEF08A` highlight -> Abstention escalation | `/knowledge`, `POST /knowledge/sources`, `POST /knowledge/query`, `GET /knowledge/documents/{id}/pages`, `GET /knowledge/escalations` | Implemented (Backend Tested; UI Finalizing) |
| **Workflow B** | Manual / `.eml` email intake -> Groq 8-category classification -> `retrieve_evidence` KB grounding -> Groq draft -> Validation -> Edit/Approve/Reject/Regenerate/Escalate -> Streak vs `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5` | `/emails`, `POST /emails/analyze`, `PUT /emails/{id}/draft`, `POST /emails/{id}/approve`, `GET /emails/stats` | Implemented (Backend Tested; UI Finalizing) |
| **Workflow C** | Meeting transcript upload -> Gemini extraction (`confirmed`, `ai_interpretation`, `assumption`, `missing_info`) -> KB feasibility check -> 3-point PERT estimate -> Baseline lock (`approve`) -> Follow-up comparison (`compare`) -> DOCX/PDF export | `/scope`, `POST /scope/meetings`, `POST /scope/projects/{id}/versions/{vid}/approve`, `POST /scope/projects/{id}/compare`, `GET /scope/projects/{id}/versions/{vid}/export` | Implemented (Backend Tested; UI Finalizing) |
| **Workflow D** | GitHub Actions cron -> `POST /api/v1/knowledge/ingestion/run` (`CRAWL_API_TOKEN`) -> Settings provider health check -> `evals/run_evals.py` & `POST /api/v1/evaluations/run` -> `EvaluationRun` + `/dashboard/summary` | `.github/workflows/scheduled-crawl.yml`, `/settings`, `/evaluations`, `/`, `GET /dashboard/summary`, `POST /evaluations/run` | Implemented (Backend & Offline Evals Tested; UI Finalizing) |
