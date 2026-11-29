"""Metadata-filtered Hybrid RAG retrieval (Dense Cosine + SQLite FTS5 + RRF) with reranker hook."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Callable, Optional, Protocol

import numpy as np

from app.models.database import get_connection
from app.services.embeddings import DEFAULT_EMBEDDING_MODEL, encode_query


class BaseReranker(Protocol):
    """Extension hook for future two-stage cross-encoder reranking."""

    def rerank(self, query: str, candidates: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
        ...


class NoOpReranker:
    """Default Stage-1 passthrough reranker (preserves RRF order)."""

    def rerank(self, query: str, candidates: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
        return candidates[:top_k]


_FTS_STOPWORDS = {
    "what", "which", "how", "are", "there", "that", "this", "with", "from", "about",
    "metropolia", "thesis", "theses", "research", "study", "studies", "evidence",
    "sufficient", "identify", "gaps", "gap", "topics", "topic", "related", "appear",
    "investigate", "examine", "explore", "address", "connect", "applications",
}


def _sanitize_fts_query(query: str) -> str:
    """Convert free text into a safe FTS5 OR query across meaningful tokens."""
    tokens = re.findall(r"\w+", query, flags=re.UNICODE)
    cleaned = [
        t.strip()
        for t in tokens
        if len(t.strip()) >= 2 and t.strip().lower() not in _FTS_STOPWORDS
    ]
    if not cleaned:
        return ""
    return " OR ".join(f'"{t}"' for t in cleaned[:12])


def fts_search(conn: sqlite3.Connection, query: str, limit: int = 100) -> dict[int, int]:
    """Return {thesis_id: 1-based FTS5 rank} using BM25 ordering."""
    fts_query = _sanitize_fts_query(query)
    if not fts_query:
        return {}
    try:
        rows = conn.execute(
            """
            SELECT thesis_id
            FROM theses_fts
            WHERE theses_fts MATCH ?
            ORDER BY bm25(theses_fts)
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    return {int(r["thesis_id"]): rank for rank, r in enumerate(rows, start=1)}


def calculate_similarity(query_vector: np.ndarray, thesis_vectors: np.ndarray) -> np.ndarray:
    """Compute cosine similarity between a normalized query vector and thesis matrix."""
    if thesis_vectors.size == 0:
        return np.empty((0,), dtype=np.float32)
    q = np.asarray(query_vector, dtype=np.float32)
    q_norm = np.linalg.norm(q)
    if q_norm > 0:
        q = q / q_norm
    norms = np.linalg.norm(thesis_vectors, axis=1, keepdims=True)
    safe_norms = np.where(norms > 0, norms, 1.0)
    normalized_matrix = thesis_vectors / safe_norms
    return normalized_matrix @ q


def retrieve_relevant_theses(
    query: str,
    db_path: str | Path,
    top_k: int = 10,
    year_from: Optional[str] = None,
    year_to: Optional[str] = None,
    language: Optional[str] = None,
    cluster_id: Optional[int] = None,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    query_encoder: Optional[Callable[[str, str], np.ndarray]] = None,
    reranker: Optional[BaseReranker] = None,
    rrf_k: int = 60,
    candidate_pool: int = 50,
) -> list[dict[str, Any]]:
    """Retrieve top-K theses using metadata-filtered Hybrid RAG (Dense + FTS5 + RRF)."""
    cleaned_query = " ".join(query.split()).strip()
    if not cleaned_query:
        raise ValueError("Search query cannot be empty.")

    cleaned_query = cleaned_query[:500]
    encoder = query_encoder or encode_query
    active_reranker = reranker or NoOpReranker()

    where_clauses = ["t.deleted = 0", "e.model_name = ?"]
    params: list[Any] = [model_name]

    if year_from:
        where_clauses.append("substr(t.publication_date, 1, 4) >= ?")
        params.append(str(year_from)[:4])
    if year_to:
        where_clauses.append("substr(t.publication_date, 1, 4) <= ?")
        params.append(str(year_to)[:4])
    if language and language.lower() != "all":
        where_clauses.append("lower(t.language) = ?")
        params.append(language.strip().lower())
    if cluster_id is not None:
        where_clauses.append("c.cluster_id = ?")
        params.append(int(cluster_id))

    sql = f"""
        SELECT
            t.id, t.oai_id, t.title, t.abstract, t.author, t.publication_date,
            t.keywords, t.subject, t.degree_program, t.language, t.source_url,
            e.embedding, e.dimension,
            c.cluster_id, c.cluster_label
        FROM theses t
        JOIN embeddings e ON e.thesis_id = t.id
        LEFT JOIN thesis_clusters c ON c.thesis_id = t.id
        WHERE {' AND '.join(where_clauses)}
    """

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
        if not rows:
            return []
        fts_ranks = fts_search(conn, cleaned_query, limit=max(candidate_pool * 2, 100))

    query_vec = encoder(cleaned_query, model_name)
    vectors = np.vstack(
        [np.frombuffer(r["embedding"], dtype=np.float32).reshape(r["dimension"]) for r in rows]
    )
    similarities = calculate_similarity(query_vec, vectors)

    dense_order = np.argsort(-similarities)
    dense_ranks = {int(rows[idx]["id"]): rank for rank, idx in enumerate(dense_order, start=1)}

    scored_candidates: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        tid = int(row["id"])
        d_rank = dense_ranks[tid]
        f_rank = fts_ranks.get(tid)
        rrf_score = (1.0 / (rrf_k + d_rank)) + ((1.0 / (rrf_k + f_rank)) if f_rank else 0.0)

        scored_candidates.append(
            {
                "thesis_id": tid,
                "oai_id": row["oai_id"],
                "title": row["title"],
                "abstract": row["abstract"],
                "author": row["author"],
                "publication_date": row["publication_date"],
                "keywords": json.loads(row["keywords"] or "[]"),
                "subject": json.loads(row["subject"] or "[]"),
                "degree_program": row["degree_program"],
                "language": row["language"],
                "source_url": row["source_url"],
                "cluster_id": row["cluster_id"],
                "cluster_label": row["cluster_label"] or "",
                "similarity": round(float(similarities[idx]), 4),
                "rrf_score": round(float(rrf_score), 6),
                "fts_matched": f_rank is not None,
            }
        )

    scored_candidates.sort(key=lambda item: (item["rrf_score"], item["similarity"]), reverse=True)
    pool = scored_candidates[: max(top_k, candidate_pool)]
    return active_reranker.rerank(cleaned_query, pool, top_k=top_k)
