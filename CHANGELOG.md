# Changelog — AI Tech Consultant

All notable changes to this project will be documented in this file.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

- **In Progress (Phase 1):** Next.js App Router enterprise frontend shell, Unslop design primitives, and Denser AI 3-panel Knowledge Brain workspace under `frontend/`.
- **In Progress (Phases 2–3):** FastAPI core, PostgreSQL + `pgvector` + `tsvector` schema & Alembic migrations, security guards, and Gemini/Groq `AIProviderRouter` under `backend/`.

---

## [0.1.0-phase0] — Phase 0 Baseline

### Added
- **Repository Baseline:** Initialized `.gitignore`, `.env.example`, and `backend/storage/.gitkeep`.
- **Architecture Specification (`ARCHITECTURE.md`):** Added end-to-end Mermaid system diagram, ADR-001 (single PostgreSQL 16 + `pgvector` + native `tsvector`/GIN database replacing dual SQLite FTS5), `/api/v1` endpoint contracts, Gemini/Groq routing table, local `sentence-transformers` pipeline (`BAAI/bge-small-en-v1.5` / `all-MiniLM-L6-v2`), JWT/SSRF/prompt-injection security strategy, and Docker Compose + GitHub Actions deployment topology.
- **Requirements Traceability (`REQUIREMENTS.md`):** Documented traceability matrix covering Module 1 (22 capabilities), Module 2 (18 capabilities + 8 categories), Module 3 (20 capabilities), Tech Stack, Security, Performance, and Workflows A–D.
- **Design System (`DESIGN.md`):** Documented Unslop + Denser AI visual discipline, exact color tokens (`#2563EB`, `#1D4ED8`, `#F8FAFC`, `#FFFFFF`, `#0F172A`, `#64748B`, `#E2E8F0`, `#16A34A`, `#D97706`, `#DC2626`), 4px spacing scale, `Inter` + `JetBrains Mono` (`tabular-nums`) typography, nested radii, and 3-panel Knowledge Brain interaction specification.
- **Project Governance (`PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, `AI_LOG.md`):** Established accurate Phase 0 baseline tracking across Phases 0–11.
