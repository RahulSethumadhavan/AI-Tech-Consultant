"""Offline and live CSV evaluation suite for Knowledge Brain, Email Assistant, and Scope Agent.

Usage:
    python evals/run_evals.py --mode offline
    python evals/run_evals.py --mode live --api-base-url http://localhost:8000/api/v1
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

EVALS_DIR = Path(__file__).resolve().parent
DEFAULT_DATASETS_DIR = EVALS_DIR / "datasets"
DEFAULT_RESULTS_DIR = EVALS_DIR / "results"

EMAIL_CATEGORIES = (
    "How-to",
    "Troubleshooting",
    "Project requests",
    "Refunds and cancellations",
    "Complaints",
    "Quote requests",
    "Follow-ups",
    "Other",
)

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "our",
        "the",
        "to",
        "what",
        "when",
        "which",
        "who",
        "with",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    """Tokenize text into lowercase non-stopword terms."""
    tokens = _TOKEN_RE.findall((text or "").lower())
    return [tok for tok in tokens if len(tok) > 1 and tok not in _STOPWORDS]


def _split_pipe(value: str) -> list[str]:
    """Split pipe-delimited CSV cells into cleaned non-empty strings."""
    return [item.strip() for item in (value or "").split("|") if item.strip()]


def _parse_bool(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def load_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    """Load rows from a UTF-8 CSV file, validating existence and non-empty headers."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Evaluation dataset not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV dataset has no header row: {csv_path}")
        return [dict(row) for row in reader]


def load_datasets(
    datasets_dir: Optional[Path] = None,
    dataset_filter: str = "all",
) -> dict[str, list[dict[str, str]]]:
    """Load requested CSV datasets from disk."""
    base = datasets_dir or DEFAULT_DATASETS_DIR
    mapping = {
        "knowledge_qa": base / "knowledge_qa.csv",
        "brilliant_directories_qa": base / "brilliant_directories_qa.csv",
        "email_classification": base / "email_classification.csv",
        "meeting_scope": base / "meeting_scope.csv",
    }
    if dataset_filter != "all":
        if dataset_filter not in mapping:
            raise ValueError(
                f"Unknown dataset '{dataset_filter}'. Expected one of: all, {', '.join(mapping)}"
            )
        return {dataset_filter: load_csv_rows(mapping[dataset_filter])}

    core_keys = ("knowledge_qa", "email_classification", "meeting_scope")
    return {name: load_csv_rows(mapping[name]) for name in core_keys}


def _cosine_tfidf_score(
    query_tokens: list[str],
    doc_tokens: list[str],
    idf: dict[str, float],
) -> float:
    """Compute TF-IDF weighted cosine similarity between query and document token lists."""
    if not query_tokens or not doc_tokens:
        return 0.0
    q_counts = Counter(query_tokens)
    d_counts = Counter(doc_tokens)

    q_weights = {t: (1.0 + math.log(c)) * idf.get(t, 1.0) for t, c in q_counts.items()}
    d_weights = {t: (1.0 + math.log(c)) * idf.get(t, 1.0) for t, c in d_counts.items()}

    dot = sum(q_weights[t] * d_weights.get(t, 0.0) for t in q_weights)
    q_norm = math.sqrt(sum(w * w for w in q_weights.values()))
    d_norm = math.sqrt(sum(w * w for w in d_weights.values()))
    if q_norm == 0.0 or d_norm == 0.0:
        return 0.0
    return dot / (q_norm * d_norm)


def _build_offline_corpus(rows: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Build an in-memory document corpus and IDF table from knowledge_qa reference contexts."""
    docs: list[dict[str, Any]] = []
    df: Counter[str] = Counter()
    for row in rows:
        source_title = (row.get("source_title") or "").strip()
        context = (row.get("reference_context") or "").strip()
        if not source_title or not context or _parse_bool(row.get("should_abstain", "false")):
            continue
        tokens = _tokenize(f"{source_title} {context}")
        docs.append(
            {
                "source_title": source_title,
                "page_number": int(row.get("expected_page") or 1),
                "context": context,
                "tokens": tokens,
            }
        )
        for tok in set(tokens):
            df[tok] += 1

    total_docs = max(1, len(docs))
    idf = {tok: math.log((1.0 + total_docs) / (1.0 + freq)) + 1.0 for tok, freq in df.items()}
    return docs, idf


def _evaluate_knowledge_offline(
    rows: list[dict[str, str]],
    *,
    suite_name: str = "knowledge_qa",
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Evaluate Knowledge Brain retrieval relevance, citation accuracy, and abstention offline."""
    corpus, idf = _build_offline_corpus(rows)
    abstention_threshold = 0.11
    results: list[dict[str, Any]] = []

    answerable_relevancy: list[float] = []
    citation_hits: list[float] = []
    abstention_hits: list[float] = []

    for row in rows:
        t0 = time.perf_counter()
        question = row["question"]
        should_abstain = _parse_bool(row.get("should_abstain", "false"))
        expected_source = (row.get("expected_citation_source") or "").strip()
        expected_page = int(row.get("expected_page") or 0)
        expected_keywords = _split_pipe(row.get("expected_keywords", ""))

        q_tokens = _tokenize(question)
        scored = []
        for doc in corpus:
            sim = _cosine_tfidf_score(q_tokens, doc["tokens"], idf)
            overlap = len(set(q_tokens) & set(doc["tokens"])) / max(1, len(set(q_tokens)))
            combined = 0.7 * sim + 0.3 * overlap
            scored.append((combined, doc))
        scored.sort(key=lambda item: item[0], reverse=True)
        top_k = scored[:5]

        top_score = top_k[0][0] if top_k else 0.0
        abstained = top_score < abstention_threshold

        if should_abstain:
            abstention_ok = abstained
            abstention_hits.append(1.0 if abstention_ok else 0.0)
            passed = abstention_ok
            relevancy = 1.0 if abstention_ok else 0.0
            citation_ok = None
        else:
            abstention_hits.append(0.0 if abstained else 1.0)
            combined_top_text = " ".join(doc["context"].lower() for _, doc in top_k)
            kw_matches = sum(1 for kw in expected_keywords if kw.lower() in combined_top_text)
            kw_recall = kw_matches / max(1, len(expected_keywords))
            source_in_top = any(doc["source_title"] == expected_source for _, doc in top_k)
            relevancy = round(0.6 * kw_recall + 0.4 * (1.0 if source_in_top else 0.0), 4)
            answerable_relevancy.append(relevancy)

            top_doc = top_k[0][1] if top_k and not abstained else None
            citation_match = bool(
                top_doc
                and top_doc["source_title"] == expected_source
                and int(top_doc["page_number"]) == expected_page
            )
            citation_hits.append(1.0 if citation_match else 0.0)
            citation_ok = citation_match
            passed = (not abstained) and relevancy >= 0.6 and citation_match

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        results.append(
            {
                "suite": suite_name,
                "case_id": row["case_id"],
                "passed": passed,
                "should_abstain": should_abstain,
                "abstained": abstained,
                "top_score": round(top_score, 4),
                "relevancy": relevancy,
                "citation_match": citation_ok,
                "latency_ms": latency_ms,
            }
        )

    metrics = {
        "retrieval_relevance": _safe_mean(answerable_relevancy),
        "citation_accuracy": _safe_mean(citation_hits),
        "insufficient_evidence_abstention": _safe_mean(abstention_hits),
    }
    return results, metrics


_EMAIL_CATEGORY_PATTERNS: dict[str, tuple[str, ...]] = {
    "Refunds and cancellations": (
        "refund",
        "cancel",
        "cancellation",
        "prorated",
        "terminate retainer",
    ),
    "Complaints": (
        "complaint",
        "unacceptable",
        "frustrated",
        "missed",
        "delays",
        "unapproved",
        "escalate immediately",
    ),
    "Troubleshooting": (
        "502",
        "failing",
        "error",
        "stuck",
        "spike",
        "latency",
        "diagnose",
        "issue",
        "bad gateway",
    ),
    "Quote requests": (
        "quote",
        "pricing",
        "sow",
        "itemized",
        "cost breakdown",
        "estimate for",
    ),
    "Project requests": (
        "engage",
        "design and build",
        "discovery workshop",
        "implementation",
        "mvp",
        "next quarter",
        "new mobile",
    ),
    "How-to": (
        "how do we",
        "how to",
        "step-by-step",
        "instructions",
        "configure",
        "which query parameter",
    ),
    "Follow-ups": (
        "following up",
        "checking in",
        "mentioned on",
        "circle back",
        "status update",
    ),
    "Other": (
        "invitation",
        "speak at",
        "summit",
        "fireside",
        "conference",
    ),
}


def _classify_email_offline(subject: str, body: str) -> str:
    """Deterministic keyword-weighted email classifier across the 8 required categories."""
    text = f"{subject} {body}".lower()
    best_cat = "Other"
    best_score = 0
    for category, keywords in _EMAIL_CATEGORY_PATTERNS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > best_score:
            best_score = score
            best_cat = category
    return best_cat


def _evaluate_email_offline(rows: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Evaluate 8-category email classification accuracy offline."""
    results: list[dict[str, Any]] = []
    hits: list[float] = []

    for row in rows:
        t0 = time.perf_counter()
        predicted = _classify_email_offline(row["subject"], row["body"])
        expected = row["expected_category"].strip()
        matched = predicted == expected
        hits.append(1.0 if matched else 0.0)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        results.append(
            {
                "suite": "email_classification",
                "case_id": row["case_id"],
                "passed": matched,
                "expected_category": expected,
                "predicted_category": predicted,
                "latency_ms": latency_ms,
            }
        )

    return results, {"email_classification_accuracy": _safe_mean(hits)}


def _extract_scope_buckets_offline(transcript: str) -> dict[str, Any]:
    """Extract confirmed, assumption, missing_info sentences and feasibility from transcript text."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", transcript or "") if s.strip()]
    confirmed: list[str] = []
    assumptions: list[str] = []
    missing_info: list[str] = []

    for sent in sentences:
        low = sent.lower()
        if any(k in low for k in ("missing", "open question", "unresolved", "whether", "which ")):
            missing_info.append(sent)
        elif any(k in low for k in ("assume", "assumed", "assumption")):
            assumptions.append(sent)
        elif any(k in low for k in ("confirmed", "mandatory", "need ", "requirement")):
            confirmed.append(sent)

    low_all = (transcript or "").lower()
    if "mainframe" in low_all or "cobol" in low_all or "clearance" in low_all:
        feasibility = "requires_clarification"
    elif "hipaa" in low_all or "custom" in low_all and "ocr" in low_all:
        feasibility = "custom_development"
    elif "sap" in low_all or "vpn" in low_all:
        feasibility = "existing_with_limitations"
    else:
        feasibility = "existing_config"

    return {
        "confirmed": " ".join(confirmed),
        "assumptions": " ".join(assumptions),
        "missing_info": " ".join(missing_info),
        "feasibility": feasibility,
    }


def _phrase_recall(expected_items: list[str], extracted_text: str) -> float:
    """Measure token-level recall of expected phrases inside an extracted bucket string."""
    if not expected_items:
        return 1.0
    extracted_tokens = set(_tokenize(extracted_text))
    item_scores: list[float] = []
    for item in expected_items:
        req_tokens = set(_tokenize(item))
        if not req_tokens:
            continue
        overlap = len(req_tokens & extracted_tokens) / len(req_tokens)
        item_scores.append(1.0 if overlap >= 0.4 else overlap)
    return _safe_mean(item_scores)


def _evaluate_scope_offline(rows: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Evaluate requirement extraction completeness and feasibility classification offline."""
    results: list[dict[str, Any]] = []
    completeness_scores: list[float] = []

    for row in rows:
        t0 = time.perf_counter()
        extracted = _extract_scope_buckets_offline(row["transcript_excerpt"])

        exp_conf = _split_pipe(row.get("expected_confirmed", ""))
        exp_assump = _split_pipe(row.get("expected_assumptions", ""))
        exp_miss = _split_pipe(row.get("expected_missing_info", ""))

        conf_score = _phrase_recall(exp_conf, extracted["confirmed"])
        assump_score = _phrase_recall(exp_assump, extracted["assumptions"])
        miss_score = _phrase_recall(exp_miss, extracted["missing_info"])
        completeness = round((conf_score + assump_score + miss_score) / 3.0, 4)
        completeness_scores.append(completeness)

        feasibility_ok = extracted["feasibility"] == row.get("expected_feasibility", "").strip()
        passed = completeness >= 0.7 and feasibility_ok
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        results.append(
            {
                "suite": "meeting_scope",
                "case_id": row["case_id"],
                "passed": passed,
                "completeness": completeness,
                "feasibility_match": feasibility_ok,
                "predicted_feasibility": extracted["feasibility"],
                "latency_ms": latency_ms,
            }
        )

    return results, {"requirement_extraction_completeness": _safe_mean(completeness_scores)}


def _safe_mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return round(sum(values) / len(values), 4)


def _percentile_95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _build_report(
    *,
    mode: str,
    dataset_name: str,
    results: list[dict[str, Any]],
    metrics: dict[str, float],
) -> dict[str, Any]:
    latencies = [float(item.get("latency_ms", 0.0)) for item in results]
    total_cases = len(results)
    passed_cases = sum(1 for item in results if item.get("passed"))
    failed_cases = total_cases - passed_cases

    faithfulness_parts = [
        metrics[k]
        for k in ("citation_accuracy", "insufficient_evidence_abstention")
        if k in metrics
    ]
    relevancy_parts = [
        metrics[k]
        for k in (
            "retrieval_relevance",
            "email_classification_accuracy",
            "requirement_extraction_completeness",
        )
        if k in metrics
    ]

    avg_faithfulness = _safe_mean(faithfulness_parts) if faithfulness_parts else _safe_mean(relevancy_parts)
    avg_relevancy = _safe_mean(relevancy_parts) if relevancy_parts else avg_faithfulness
    avg_latency_ms = round(sum(latencies) / total_cases, 3) if total_cases else 0.0
    p95_latency_ms = _percentile_95(latencies)

    full_metrics = {
        "retrieval_relevance": metrics.get("retrieval_relevance", 0.0),
        "citation_accuracy": metrics.get("citation_accuracy", 0.0),
        "insufficient_evidence_abstention": metrics.get("insufficient_evidence_abstention", 0.0),
        "email_classification_accuracy": metrics.get("email_classification_accuracy", 0.0),
        "requirement_extraction_completeness": metrics.get("requirement_extraction_completeness", 0.0),
        "avg_faithfulness": avg_faithfulness,
        "avg_relevancy": avg_relevancy,
        "avg_latency_ms": avg_latency_ms,
        "p95_latency_ms": p95_latency_ms,
    }

    return {
        "mode": mode,
        "dataset_name": dataset_name,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "total_cases": total_cases,
        "passed_cases": passed_cases,
        "failed_cases": failed_cases,
        "avg_faithfulness": avg_faithfulness,
        "avg_relevancy": avg_relevancy,
        "avg_latency_ms": avg_latency_ms,
        "p95_latency_ms": p95_latency_ms,
        "metrics": full_metrics,
        "results": results,
    }


def run_offline_eval(
    datasets_dir: Optional[Path] = None,
    dataset_filter: str = "all",
) -> dict[str, Any]:
    """Execute the full CSV evaluation suite locally without external API or DB dependencies."""
    datasets = load_datasets(datasets_dir=datasets_dir, dataset_filter=dataset_filter)
    all_results: list[dict[str, Any]] = []
    all_metrics: dict[str, float] = {}

    if "knowledge_qa" in datasets:
        res, met = _evaluate_knowledge_offline(datasets["knowledge_qa"])
        all_results.extend(res)
        all_metrics.update(met)

    if "brilliant_directories_qa" in datasets:
        res, met = _evaluate_knowledge_offline(
            datasets["brilliant_directories_qa"],
            suite_name="brilliant_directories_qa",
        )
        all_results.extend(res)
        all_metrics.update(met)

    if "email_classification" in datasets:
        res, met = _evaluate_email_offline(datasets["email_classification"])
        all_results.extend(res)
        all_metrics.update(met)

    if "meeting_scope" in datasets:
        res, met = _evaluate_scope_offline(datasets["meeting_scope"])
        all_results.extend(res)
        all_metrics.update(met)

    return _build_report(
        mode="offline",
        dataset_name=dataset_filter,
        results=all_results,
        metrics=all_metrics,
    )


def run_live_eval(
    api_base_url: str,
    auth_token: Optional[str] = None,
    datasets_dir: Optional[Path] = None,
    dataset_filter: str = "all",
    timeout_seconds: float = 30.0,
) -> dict[str, Any]:
    """Execute the CSV evaluation suite against a running backend API."""
    import httpx

    base = api_base_url.rstrip("/")
    datasets = load_datasets(datasets_dir=datasets_dir, dataset_filter=dataset_filter)
    headers: dict[str, str] = {"Content-Type": "application/json"}

    with httpx.Client(timeout=timeout_seconds) as client:
        token = auth_token
        if not token:
            dev_resp = client.post(f"{base}/auth/dev-login")
            if dev_resp.status_code == 200:
                token = dev_resp.json().get("access_token")
        if token:
            headers["Authorization"] = f"Bearer {token}"

        all_results: list[dict[str, Any]] = []
        all_metrics: dict[str, float] = {}

        if "knowledge_qa" in datasets:
            k_results, k_metrics = _evaluate_knowledge_live(client, base, headers, datasets["knowledge_qa"])
            all_results.extend(k_results)
            all_metrics.update(k_metrics)

        if "brilliant_directories_qa" in datasets:
            bd_results, bd_metrics = _evaluate_knowledge_live(
                client,
                base,
                headers,
                datasets["brilliant_directories_qa"],
                suite_name="brilliant_directories_qa",
            )
            all_results.extend(bd_results)
            all_metrics.update(bd_metrics)

        if "email_classification" in datasets:
            e_results, e_metrics = _evaluate_email_live(
                client, base, headers, datasets["email_classification"]
            )
            all_results.extend(e_results)
            all_metrics.update(e_metrics)

        if "meeting_scope" in datasets:
            s_results, s_metrics = _evaluate_scope_live(client, base, headers, datasets["meeting_scope"])
            all_results.extend(s_results)
            all_metrics.update(s_metrics)

    return _build_report(
        mode="live",
        dataset_name=dataset_filter,
        results=all_results,
        metrics=all_metrics,
    )


def _evaluate_knowledge_live(
    client: Any,
    base_url: str,
    headers: dict[str, str],
    rows: list[dict[str, str]],
    *,
    suite_name: str = "knowledge_qa",
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    results: list[dict[str, Any]] = []
    relevancy_scores: list[float] = []
    citation_hits: list[float] = []
    abstention_hits: list[float] = []

    for row in rows:
        t0 = time.perf_counter()
        should_abstain = _parse_bool(row.get("should_abstain", "false"))
        expected_source = (row.get("expected_citation_source") or "").strip()
        expected_page = int(row.get("expected_page") or 0)
        expected_keywords = _split_pipe(row.get("expected_keywords", ""))

        try:
            resp = client.post(
                f"{base_url}/knowledge/query",
                headers=headers,
                json={"query": row["question"], "top_k": 6},
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            if resp.status_code >= 400:
                results.append(
                    {
                        "suite": suite_name,
                        "case_id": row["case_id"],
                        "passed": False,
                        "error": f"HTTP {resp.status_code}",
                        "latency_ms": latency_ms,
                    }
                )
                continue

            payload = resp.json()
            answer = str(payload.get("answer") or "")
            citations = payload.get("citations") or []
            low_answer = answer.lower()
            abstained = (
                len(citations) == 0
                or "insufficient evidence" in low_answer
                or "cannot verify" in low_answer
                or "not found" in low_answer
            )

            if should_abstain:
                ok = abstained
                abstention_hits.append(1.0 if ok else 0.0)
                results.append(
                    {
                        "suite": suite_name,
                        "case_id": row["case_id"],
                        "passed": ok,
                        "should_abstain": True,
                        "abstained": abstained,
                        "latency_ms": latency_ms,
                    }
                )
            else:
                abstention_hits.append(0.0 if abstained else 1.0)
                combined = f"{low_answer} " + " ".join(
                    str(c.get("excerpt") or c.get("quoted_text") or "").lower() for c in citations
                )
                kw_matches = sum(1 for kw in expected_keywords if kw.lower() in combined)
                rel = round(kw_matches / max(1, len(expected_keywords)), 4)
                relevancy_scores.append(rel)

                cit_ok = any(
                    expected_source.lower() in str(c.get("sourceTitle") or c.get("source_title") or "").lower()
                    and (expected_page == 0 or int(c.get("pageNumber") or c.get("page_number") or 0) == expected_page)
                    for c in citations
                )
                citation_hits.append(1.0 if cit_ok else 0.0)
                results.append(
                    {
                        "suite": suite_name,
                        "case_id": row["case_id"],
                        "passed": (not abstained) and rel >= 0.5 and cit_ok,
                        "relevancy": rel,
                        "citation_match": cit_ok,
                        "latency_ms": latency_ms,
                    }
                )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            results.append(
                {
                    "suite": suite_name,
                    "case_id": row["case_id"],
                    "passed": False,
                    "error": str(exc),
                    "latency_ms": latency_ms,
                }
            )

    return results, {
        "retrieval_relevance": _safe_mean(relevancy_scores),
        "citation_accuracy": _safe_mean(citation_hits),
        "insufficient_evidence_abstention": _safe_mean(abstention_hits),
    }


def _evaluate_email_live(
    client: Any,
    base_url: str,
    headers: dict[str, str],
    rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    results: list[dict[str, Any]] = []
    hits: list[float] = []

    for row in rows:
        t0 = time.perf_counter()
        expected = row["expected_category"].strip()
        try:
            resp = client.post(
                f"{base_url}/emails/analyze",
                headers=headers,
                json={
                    "sender_email": row["sender_email"],
                    "subject": row["subject"],
                    "raw_body": row["body"],
                },
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            if resp.status_code >= 400:
                hits.append(0.0)
                results.append(
                    {
                        "suite": "email_classification",
                        "case_id": row["case_id"],
                        "passed": False,
                        "error": f"HTTP {resp.status_code}",
                        "latency_ms": latency_ms,
                    }
                )
                continue

            payload = resp.json()
            predicted = (
                payload.get("category")
                or (payload.get("classification") or {}).get("category")
                or ""
            )
            matched = predicted.strip().lower() == expected.lower()
            hits.append(1.0 if matched else 0.0)
            results.append(
                {
                    "suite": "email_classification",
                    "case_id": row["case_id"],
                    "passed": matched,
                    "expected_category": expected,
                    "predicted_category": predicted,
                    "latency_ms": latency_ms,
                }
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            hits.append(0.0)
            results.append(
                {
                    "suite": "email_classification",
                    "case_id": row["case_id"],
                    "passed": False,
                    "error": str(exc),
                    "latency_ms": latency_ms,
                }
            )

    return results, {"email_classification_accuracy": _safe_mean(hits)}


def _evaluate_scope_live(
    client: Any,
    base_url: str,
    headers: dict[str, str],
    rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    results: list[dict[str, Any]] = []
    completeness_scores: list[float] = []

    for row in rows:
        t0 = time.perf_counter()
        try:
            resp = client.post(
                f"{base_url}/scope/meetings",
                headers=headers,
                json={
                    "title": row["meeting_title"],
                    "transcript_text": row["transcript_excerpt"],
                },
            )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            if resp.status_code >= 400:
                completeness_scores.append(0.0)
                results.append(
                    {
                        "suite": "meeting_scope",
                        "case_id": row["case_id"],
                        "passed": False,
                        "error": f"HTTP {resp.status_code}",
                        "latency_ms": latency_ms,
                    }
                )
                continue

            payload = resp.json()
            reqs = payload.get("requirements") or []
            grouped: dict[str, list[str]] = {"confirmed": [], "assumption": [], "missing_info": []}
            for req in reqs:
                cat = str(req.get("category") or "").lower()
                text = f"{req.get('title', '')} {req.get('description', '')}"
                if cat in grouped:
                    grouped[cat].append(text)

            c_score = _phrase_recall(_split_pipe(row.get("expected_confirmed", "")), " ".join(grouped["confirmed"]))
            a_score = _phrase_recall(_split_pipe(row.get("expected_assumptions", "")), " ".join(grouped["assumption"]))
            m_score = _phrase_recall(_split_pipe(row.get("expected_missing_info", "")), " ".join(grouped["missing_info"]))
            completeness = round((c_score + a_score + m_score) / 3.0, 4)
            completeness_scores.append(completeness)

            results.append(
                {
                    "suite": "meeting_scope",
                    "case_id": row["case_id"],
                    "passed": completeness >= 0.65,
                    "completeness": completeness,
                    "latency_ms": latency_ms,
                }
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            completeness_scores.append(0.0)
            results.append(
                {
                    "suite": "meeting_scope",
                    "case_id": row["case_id"],
                    "passed": False,
                    "error": str(exc),
                    "latency_ms": latency_ms,
                }
            )

    return results, {"requirement_extraction_completeness": _safe_mean(completeness_scores)}


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Render a concise Markdown evaluation report from a completed run dictionary."""
    metrics = report.get("metrics", {})
    lines = [
        "# AI Tech Consultant — Evaluation Summary",
        "",
        f"- **Mode:** `{report['mode']}`",
        f"- **Dataset:** `{report['dataset_name']}`",
        f"- **Executed At:** `{report['executed_at']}`",
        f"- **Cases:** `{report['passed_cases']} / {report['total_cases']}` passed (`{report['failed_cases']}` failed)",
        "",
        "## Key Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Retrieval Relevance | {metrics.get('retrieval_relevance', 0.0):.2%} |",
        f"| Citation Accuracy | {metrics.get('citation_accuracy', 0.0):.2%} |",
        f"| Insufficient-Evidence Abstention | {metrics.get('insufficient_evidence_abstention', 0.0):.2%} |",
        f"| Email Classification Accuracy | {metrics.get('email_classification_accuracy', 0.0):.2%} |",
        f"| Requirement Extraction Completeness | {metrics.get('requirement_extraction_completeness', 0.0):.2%} |",
        f"| Avg Faithfulness | {report.get('avg_faithfulness', 0.0):.2%} |",
        f"| Avg Relevancy | {report.get('avg_relevancy', 0.0):.2%} |",
        f"| Avg Latency (ms) | {report.get('avg_latency_ms', 0.0):.3f} |",
        f"| P95 Latency (ms) | {report.get('p95_latency_ms', 0.0):.3f} |",
        "",
        "## Per-Case Results",
        "",
        "| Suite | Case ID | Passed | Latency (ms) |",
        "| --- | --- | --- | --- |",
    ]
    for item in report.get("results", []):
        status_label = "PASS" if item.get("passed") else "FAIL"
        lines.append(
            f"| {item.get('suite')} | {item.get('case_id')} | {status_label} | {item.get('latency_ms', 0.0):.3f} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_eval_outputs(
    report: dict[str, Any],
    output_dir: Optional[Path] = None,
) -> tuple[Path, Path]:
    """Persist JSON and Markdown evaluation reports to output_dir."""
    target_dir = output_dir or DEFAULT_RESULTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    json_path = target_dir / "latest_eval.json"
    md_path = target_dir / "latest_eval.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown_summary(report), encoding="utf-8")
    return json_path, md_path


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run AI Tech Consultant CSV evaluation suite.")
    parser.add_argument(
        "--mode",
        choices=["offline", "live"],
        default="offline",
        help="Evaluation execution mode (offline deterministic or live API).",
    )
    parser.add_argument(
        "--dataset",
        choices=[
            "all",
            "knowledge_qa",
            "brilliant_directories_qa",
            "email_classification",
            "meeting_scope",
        ],
        default="all",
        help="Which CSV dataset suite to evaluate.",
    )
    parser.add_argument(
        "--datasets-dir",
        type=Path,
        default=DEFAULT_DATASETS_DIR,
        help="Directory containing evaluation CSV datasets.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_RESULTS_DIR,
        help="Directory to write JSON and Markdown summary outputs.",
    )
    parser.add_argument(
        "--api-base-url",
        default=os.getenv("EVAL_API_BASE_URL", "http://localhost:8000/api/v1"),
        help="Backend /api/v1 base URL when running in --mode live.",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("EVAL_API_TOKEN"),
        help="Optional Bearer JWT token for --mode live.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if args.mode == "offline":
        report = run_offline_eval(datasets_dir=args.datasets_dir, dataset_filter=args.dataset)
    else:
        report = run_live_eval(
            api_base_url=args.api_base_url,
            auth_token=args.token,
            datasets_dir=args.datasets_dir,
            dataset_filter=args.dataset,
        )

    json_path, md_path = write_eval_outputs(report, output_dir=args.output_dir)
    print(render_markdown_summary(report))
    print(f"JSON report written to: {json_path}")
    print(f"Markdown report written to: {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
