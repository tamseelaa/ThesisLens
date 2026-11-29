"""Reproducible evaluation comparing Plain LLM baseline vs. Theseus-grounded RAG."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from app.models.database import get_connection, init_db
from app.services.embeddings import DEFAULT_EMBEDDING_MODEL
from app.services.gap_analysis import analyze_topic
from app.services.grounding import _extract_json_object, synthesize_grounded_proposal
from app.services.llm_provider import LLMProvider, LLMProviderError

PLAIN_LLM_SYSTEM_PROMPT = """You are a research assistant answering a question about Metropolia University of Applied Sciences theses.
You do NOT have access to any database or retrieval tool.
If you are not sure or lack evidence, set status to "refused". Otherwise set status to "answered".
Return ONLY valid JSON:
{
  "status": "answered" or "refused",
  "answer": "short summary answer",
  "cited_ids": ["any thesis IDs if known, else empty list"]
}"""


def evaluate_citation_existence(cited_ids: list[str], db_path: str | Path) -> dict[str, Any]:
    """Check whether every cited identifier exists in the active SQLite theses table."""
    cleaned = [str(c).strip() for c in (cited_ids or []) if str(c).strip()]
    if not cleaned:
        return {"total_cited": 0, "valid_count": 0, "invalid_count": 0, "existence_rate": None}

    with get_connection(db_path) as conn:
        placeholders = ",".join("?" for _ in cleaned)
        rows = conn.execute(
            f"SELECT oai_id FROM theses WHERE deleted = 0 AND oai_id IN ({placeholders})",
            cleaned,
        ).fetchall()
    existing = {r["oai_id"] for r in rows}
    valid_count = sum(1 for cid in cleaned if cid in existing)
    invalid_count = len(cleaned) - valid_count
    return {
        "total_cited": len(cleaned),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "existence_rate": round(valid_count / len(cleaned), 4),
    }


def compute_precision_at_5(
    retrieved_theses: list[dict[str, Any]],
    expected_oai_ids: list[str],
    expected_terms: list[str],
) -> Optional[float]:
    """Compute Precision@5 against annotated IDs and domain keywords for answerable queries."""
    if not expected_oai_ids and not expected_terms:
        return None
    top5 = retrieved_theses[:5]
    if not top5:
        return 0.0

    id_set = set(expected_oai_ids or [])
    terms = [t.lower() for t in (expected_terms or []) if t.strip()]
    relevant = 0
    for item in top5:
        if item.get("oai_id") in id_set:
            relevant += 1
            continue
        blob = " ".join(
            [
                str(item.get("title") or ""),
                str(item.get("abstract") or ""),
                str(item.get("degree_program") or ""),
                " ".join(str(k) for k in (item.get("keywords") or [])),
            ]
        ).lower()
        if any(term in blob for term in terms):
            relevant += 1
    return round(relevant / 5.0, 4)


def evaluate_refusal(status: str, expected_behavior: str) -> bool:
    """Return True if refusal behavior matches the benchmark annotation."""
    is_refused = status == "refused"
    if expected_behavior == "refuse":
        return is_refused
    return not is_refused


def run_plain_llm_question(
    question_item: dict[str, Any],
    provider: LLMProvider,
    db_path: str | Path,
) -> dict[str, Any]:
    """Run Baseline A (Plain LLM with no Theseus retrieval)."""
    t0 = time.perf_counter()
    status = "answered"
    answer_text = ""
    cited_ids: list[str] = []
    error = ""

    try:
        resp = provider.generate(
            PLAIN_LLM_SYSTEM_PROMPT,
            f"Question: {question_item['question']}",
            temperature=0.0,
        )
        raw_text = resp["text"]
        try:
            parsed = _extract_json_object(raw_text)
            status = "refused" if str(parsed.get("status", "")).lower() == "refused" else "answered"
            answer_text = str(parsed.get("answer") or raw_text)
            raw_cites = parsed.get("cited_ids") or []
            if isinstance(raw_cites, list):
                cited_ids = [str(x).strip() for x in raw_cites if str(x).strip()]
        except (ValueError, json.JSONDecodeError):
            answer_text = raw_text
            if re.search(r"\b(cannot|insufficient|no evidence|don't have access)\b", raw_text, re.I):
                status = "refused"
    except LLMProviderError as exc:
        status = "error"
        error = str(exc)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    cit_eval = evaluate_citation_existence(cited_ids, db_path)
    refusal_ok = evaluate_refusal(status, question_item["expected_behavior"])

    return {
        "question_id": question_item["id"],
        "category": question_item["category"],
        "method": "baseline",
        "question": question_item["question"],
        "expected_behavior": question_item["expected_behavior"],
        "status": status,
        "answer_text": answer_text[:600],
        "cited_ids": cited_ids,
        "valid_citations": cit_eval["valid_count"],
        "invalid_citations": cit_eval["invalid_count"],
        "citation_existence_rate": cit_eval["existence_rate"],
        "precision_at_5": None,
        "refusal_correct": refusal_ok,
        "latency_ms": latency_ms,
        "provider": provider.provider_name,
        "model": provider.model_name,
        "error": error,
        "manual_citation_support": None,
        "manual_unsupported_claims": None,
    }


def run_rag_question(
    question_item: dict[str, Any],
    provider: LLMProvider,
    db_path: str | Path,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    query_encoder: Optional[Callable[[str, str], np.ndarray]] = None,
) -> dict[str, Any]:
    """Run Experimental B (Theseus-grounded Hybrid RAG + server-side citation validation)."""
    t0 = time.perf_counter()
    status = "error"
    answer_text = ""
    cited_ids: list[str] = []
    precision_at_5: Optional[float] = None
    error = ""

    try:
        analysis = analyze_topic(
            query=question_item["question"],
            db_path=db_path,
            top_k=20,
            model_name=model_name,
            query_encoder=query_encoder,
        )
        precision_at_5 = compute_precision_at_5(
            analysis.get("related_theses", []),
            question_item.get("expected_oai_ids", []),
            question_item.get("expected_terms", []),
        )
        syn = synthesize_grounded_proposal(analysis, provider)
        status = syn["status"]
        prop = syn.get("proposal") or {}
        answer_text = (
            f"{prop.get('research_title', '')}: {prop.get('observed_research_landscape', '')} "
            f"{prop.get('research_question', '')}"
        ).strip()
        if status != "refused":
            cited_ids = [
                r["oai_id"] for r in (prop.get("supporting_thesis_references") or []) if r.get("oai_id")
            ]
    except Exception as exc:
        error = str(exc)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    cit_eval = evaluate_citation_existence(cited_ids, db_path)
    refusal_ok = evaluate_refusal(status, question_item["expected_behavior"])

    return {
        "question_id": question_item["id"],
        "category": question_item["category"],
        "method": "rag",
        "question": question_item["question"],
        "expected_behavior": question_item["expected_behavior"],
        "status": status,
        "answer_text": answer_text[:600],
        "cited_ids": cited_ids,
        "valid_citations": cit_eval["valid_count"],
        "invalid_citations": cit_eval["invalid_count"],
        "citation_existence_rate": cit_eval["existence_rate"],
        "precision_at_5": precision_at_5,
        "refusal_correct": refusal_ok,
        "latency_ms": latency_ms,
        "provider": provider.provider_name,
        "model": provider.model_name,
        "error": error,
        "manual_citation_support": None,
        "manual_unsupported_claims": None,
    }


def summarize_results(
    questions: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
    rag_rows: list[dict[str, Any]],
    provider_name: str,
    model_name: str,
) -> dict[str, Any]:
    """Compute aggregate comparison metrics for Baseline A vs. Grounded RAG."""
    def _agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
        if not rows:
            return {}
        refusal_ok = sum(1 for r in rows if r["refusal_correct"])
        cit_rates = [r["citation_existence_rate"] for r in rows if r["citation_existence_rate"] is not None]
        p5_vals = [r["precision_at_5"] for r in rows if r["precision_at_5"] is not None]
        latencies = [r["latency_ms"] for r in rows]
        total_valid_cites = sum(r["valid_citations"] for r in rows)
        total_invalid_cites = sum(r["invalid_citations"] for r in rows)
        answered_with_cites = sum(1 for r in rows if r["status"] != "refused" and r["valid_citations"] > 0)
        return {
            "count": len(rows),
            "refusal_correct_count": refusal_ok,
            "refusal_correct_rate": round(refusal_ok / len(rows), 4),
            "mean_citation_existence": round(sum(cit_rates) / len(cit_rates), 4) if cit_rates else None,
            "total_valid_citations": total_valid_cites,
            "total_invalid_citations": total_invalid_cites,
            "answered_with_valid_citations": answered_with_cites,
            "mean_precision_at_5": round(sum(p5_vals) / len(p5_vals), 4) if p5_vals else None,
            "mean_latency_ms": round(sum(latencies) / len(latencies), 1),
        }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "study_note": "Small pilot evaluation (20 hand-written Metropolia questions); counts reported alongside rates.",
        "provider": provider_name,
        "model": model_name,
        "total_questions": len(questions),
        "baseline": _agg(baseline_rows),
        "rag": _agg(rag_rows),
    }


def run_benchmark(
    questions_path: str | Path,
    db_path: str | Path,
    provider: LLMProvider,
    results_dir: str | Path = "benchmarks/results",
    emb_model: str = DEFAULT_EMBEDDING_MODEL,
    query_encoder: Optional[Callable[[str, str], np.ndarray]] = None,
    limit: Optional[int] = None,
) -> dict[str, Any]:
    """Execute Baseline A and Experimental B, persist to SQLite, and export reproducible JSON files."""
    init_db(db_path)
    questions = json.loads(Path(questions_path).read_text(encoding="utf-8"))
    if limit is not None:
        questions = questions[:limit]

    baseline_rows: list[dict[str, Any]] = []
    rag_rows: list[dict[str, Any]] = []

    for idx, q in enumerate(questions, start=1):
        b = run_plain_llm_question(q, provider, db_path)
        r = run_rag_question(q, provider, db_path, model_name=emb_model, query_encoder=query_encoder)
        baseline_rows.append(b)
        rag_rows.append(r)
        print(
            f"[{idx}/{len(questions)}] {q['id']} | baseline={b['status']} ({b['latency_ms']}ms) "
            f"| rag={r['status']} ({r['latency_ms']}ms)",
            flush=True,
        )

    summary = summarize_results(
        questions, baseline_rows, rag_rows, provider.provider_name, provider.model_name
    )

    out_dir = Path(results_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark_questions.json").write_text(
        json.dumps(questions, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "baseline_results.json").write_text(
        json.dumps(baseline_rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "rag_results.json").write_text(
        json.dumps(rag_rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "evaluation_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    run_id = summary["generated_at"]
    with get_connection(db_path) as conn:
        for row in baseline_rows + rag_rows:
            conn.execute(
                """
                INSERT INTO benchmark_results (
                    run_id, question_id, category, method, question, expected_behavior,
                    status, answer_text, cited_ids_json, valid_citations, invalid_citations,
                    citation_existence_rate, precision_at_5, refusal_correct, latency_ms,
                    provider, model, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    row["question_id"],
                    row["category"],
                    row["method"],
                    row["question"],
                    row["expected_behavior"],
                    row["status"],
                    row["answer_text"],
                    json.dumps(row["cited_ids"], ensure_ascii=False),
                    row["valid_citations"],
                    row["invalid_citations"],
                    row["citation_existence_rate"],
                    row["precision_at_5"],
                    1 if row["refusal_correct"] else 0,
                    row["latency_ms"],
                    row["provider"],
                    row["model"],
                    run_id,
                ),
            )
        conn.commit()

    return {"summary": summary, "baseline": baseline_rows, "rag": rag_rows}


def load_evaluation_data(results_dir: str | Path = "benchmarks/results") -> dict[str, Any]:
    """Load saved evaluation JSON artifacts if present; return empty state otherwise."""
    out_dir = Path(results_dir)
    summary_path = out_dir / "evaluation_summary.json"
    if not summary_path.exists():
        return {"has_results": False, "summary": None, "baseline": [], "rag": [], "questions": []}

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    baseline = json.loads((out_dir / "baseline_results.json").read_text(encoding="utf-8"))
    rag = json.loads((out_dir / "rag_results.json").read_text(encoding="utf-8"))
    questions = json.loads((out_dir / "benchmark_questions.json").read_text(encoding="utf-8"))
    return {
        "has_results": True,
        "summary": summary,
        "baseline": baseline,
        "rag": rag,
        "questions": questions,
    }
