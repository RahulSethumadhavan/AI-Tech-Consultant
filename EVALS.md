# Evaluations — AI Tech Consultant

This document describes the CSV evaluation datasets, deterministic offline vs. live scoring methodology in [`evals/run_evals.py`](evals/run_evals.py), and the latest observed offline benchmark run stored in [`evals/results/latest_eval.md`](evals/results/latest_eval.md) and [`evals/results/latest_eval.json`](evals/results/latest_eval.json).

---

## 1. Evaluation Datasets (`evals/datasets/`)

| Dataset File | Suite Name | Rows | Scope & Ground Truth Fields |
| --- | --- | --- | --- |
| [`evals/datasets/knowledge_qa.csv`](evals/datasets/knowledge_qa.csv) | `knowledge_qa` | **12** (`KQA-001`–`KQA-012`) | 10 answerable questions + 2 abstention cases (`should_abstain=true`); checks `expected_keywords`, `expected_citation_source`, `expected_page`, `reference_context`, and `reference_answer`. |
| [`evals/datasets/email_classification.csv`](evals/datasets/email_classification.csv) | `email_classification` | **12** (`EMC-001`–`EMC-012`) | Covers all 8 Email Assistant triage categories (`How-to`, `Troubleshooting`, `Project requests`, `Refunds and cancellations`, `Complaints`, `Quote requests`, `Follow-ups`, `Other`) with `expected_urgency` and `expected_risk`. |
| [`evals/datasets/meeting_scope.csv`](evals/datasets/meeting_scope.csv) | `meeting_scope` | **8** (`MSC-001`–`MSC-008`) | Client meeting transcript excerpts validating `expected_confirmed`, `expected_assumptions`, `expected_missing_info`, `expected_feasibility` (`existing_config`, `existing_with_limitations`, `custom_development`, `requires_clarification`), and PERT hour bounds. |
| **Total** | **`all`** | **32** | Combined cross-module benchmark executed via `--mode offline` or `--mode live`. |

---

## 2. Scoring Methodology (`evals/run_evals.py`)

### 2.1 Offline Benchmark Mode (`--mode offline`)

Offline mode validates retrieval ranking, citation/page matching, abstention thresholds, 8-category classification, and structured bucket extraction deterministically with zero external LLM calls or database dependency:

1. **Knowledge Q&A (`_evaluate_knowledge_offline`):**
   - Builds an in-memory TF-IDF corpus from `reference_context` rows where `should_abstain=false`.
   - Scores each document via $0.7 \times \text{TF-IDF cosine} + 0.3 \times \text{token overlap}$ and selects top-5 hits.
   - Applies an abstention threshold of `0.11` (`abstained = top_score < 0.11`).
   - For answerable cases, computes `relevancy = 0.6 * kw_recall + 0.4 * source_in_top` and checks whether the top-1 hit matches both `expected_citation_source` and `expected_page`. Passes when `not abstained`, `relevancy >= 0.6`, and `citation_match` is `True`.
   - For unanswerable cases (`should_abstain=true`), passes when `abstained` is `True`.
2. **Email Classification (`_evaluate_email_offline`):**
   - Runs keyword-weighted pattern classification across the 8 required categories and checks exact match against `expected_category`.
3. **Meeting & Scope Extraction (`_evaluate_scope_offline`):**
   - Splits `transcript_excerpt` into sentences and assigns them to `confirmed`, `assumptions`, and `missing_info` buckets plus deterministic `feasibility`.
   - Measures pipe-delimited phrase recall per bucket (token overlap $\ge 0.4$ counts as recalled) and averages across the 3 buckets to compute `completeness`. Passes when `completeness >= 0.7` and `predicted_feasibility == expected_feasibility`.

### 2.2 Live Mode (`--mode live`)

When executed with `--mode live --api-base-url http://localhost:8000/api/v1` (or triggered via `POST /api/v1/evaluations/run`), the runner sends real requests to `/api/v1/knowledge/query`, `/api/v1/emails/analyze`, and `/api/v1/scope/meetings` and scores live PostgreSQL + Gemini/Groq responses.

---

## 3. Observed Offline Benchmark Results

> **Mode Notice:** The metrics below are **offline benchmark results** observed directly from [`evals/results/latest_eval.md`](evals/results/latest_eval.md) and [`evals/results/latest_eval.json`](evals/results/latest_eval.json). They verify deterministic offline scoring logic and dataset integrity, not live Gemini/Groq API latency or quality.

- **Executed At:** `2026-12-11T09:58:18.414613+00:00`
- **Mode / Dataset:** `offline` / `all`
- **Cases Passed:** **`32 / 32`** (`0` failed)

### Aggregate Metrics

| Metric | Observed Value (Offline Mode) |
| --- | --- |
| Retrieval Relevance | **98.50%** |
| Citation Accuracy | **100.00%** |
| Insufficient-Evidence Abstention | **100.00%** |
| Email Classification Accuracy | **100.00%** |
| Requirement Extraction Completeness | **96.53%** |
| Avg Faithfulness | **100.00%** |
| Avg Relevancy | **98.34%** |
| Avg Latency | **0.095 ms** |
| P95 Latency | **0.196 ms** |

### Suite Breakdown

| Suite | Cases Passed | Notes |
| --- | --- | --- |
| `knowledge_qa` | `12 / 12` (`KQA-001`–`KQA-012`) | `KQA-008` relevancy `0.85`; all other cases `1.0`; `KQA-011` and `KQA-012` correctly abstained (`abstained: true`). |
| `email_classification` | `12 / 12` (`EMC-001`–`EMC-012`) | 100% category match across all 8 triage categories. |
| `meeting_scope` | `8 / 8` (`MSC-001`–`MSC-008`) | `MSC-002` completeness `0.8333`, `MSC-004` completeness `0.8889`, remaining 6 cases `1.0`; 8/8 feasibility matches. |

---

## 4. Running Evaluations

```powershell
# CLI offline run (writes evals/results/latest_eval.json and evals/results/latest_eval.md)
backend\.venv\Scripts\python.exe evals/run_evals.py --mode offline

# CLI live run against running FastAPI server
backend\.venv\Scripts\python.exe evals/run_evals.py --mode live --api-base-url http://localhost:8000/api/v1

# Persisted API run (when backend + PostgreSQL are running)
# POST /api/v1/evaluations/run {"mode": "offline", "dataset_name": "all"}
```
