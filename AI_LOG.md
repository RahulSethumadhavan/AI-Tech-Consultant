# AI Engineering Log — AI Tech Consultant

This log captures key architectural decisions, model-routing choices, design constraints, and engineering milestones across project phases.

---

## Entry 001 — Phase 0: Architecture, Traceability & Design System Baseline

- **Agent Role:** `architect-docs`
- **Scope:** Root documentation baseline (`ARCHITECTURE.md`, `REQUIREMENTS.md`, `DESIGN.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, `AI_LOG.md`), aligned with `.env.example` and `.gitignore`.

### Key Decisions Recorded

1. **ADR-001 — Single Primary Database (PostgreSQL + `pgvector` + `tsvector`/GIN vs. SQLite FTS5):**
   - Resolved the hybrid-search storage conflict by standardizing on **PostgreSQL 16** as the sole primary database.
   - Semantic retrieval uses `pgvector` `Vector(384)` with `HNSW` cosine indexes; lexical retrieval uses native PostgreSQL `TSVECTOR` columns with `GIN` indexes; results are merged via Reciprocal Rank Fusion (`RRF`, $k = 60$).
   - Eliminated SQLite FTS5 to prevent dual-database write drift, split-brain backups, and container synchronization complexity.

2. **AI Provider Routing & Local Embedding Strategy:**
   - **Local Embeddings:** `sentence-transformers` running in-process (`BAAI/bge-small-en-v1.5` default, `all-MiniLM-L6-v2` selectable, 384 dimensions, batch size 32) so indexing never leaks document text to external embedding APIs.
   - **LLM Task Routing:**
     - **Gemini (`gemini-2.5-flash`):** Knowledge Brain RAG synthesis, Multimodal/Vision diagram & slide analysis, Meeting transcript extraction, Requirement feasibility, 3-point estimation, and Proposal generation.
     - **Groq (`llama-3.3-70b-versatile`):** Fast Email classification (8 categories, urgency, sentiment, risk), Email response drafting, and explicit fallback for text generation tasks when Gemini fails.
   - **Auditability:** Every AI call logs provider, model, token/latency telemetry, and explicit fallback flags to `ai_usage_logs`.

3. **Security & Human-in-the-Loop Governance:**
   - Enforced strict SSRF URL validation (blocking private/loopback/link-local/multicast IPs and non-HTTP(S) schemes) for crawled sources.
   - Enforced `<untrusted_data>` delimiter isolation around all retrieved chunks, emails, and transcripts to defend against prompt injection.
   - Enforced explicit human approval before any email draft transitions from `"AI-Generated Draft"` to `"Human-Approved"`, tracking `EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD=5`.

4. **Design System Governance (Unslop + Denser AI):**
   - Locked exact B2B palette (`#2563EB`, `#1D4ED8`, `#F8FAFC`, `#FFFFFF`, `#0F172A`, `#64748B`, `#E2E8F0`, `#16A34A`, `#D97706`, `#DC2626`), 4px spacing grid, `Inter` + `JetBrains Mono` (`tabular-nums`), nested radii, and the 3-panel Knowledge Brain interaction model with citation-to-page jump and `#FEF08A` passage highlighting.
