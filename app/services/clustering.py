"""Topic clustering (KMeans), 2D projection (UMAP/PCA), labeling, and language audit."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA

from app.models.database import get_connection, init_db
from app.services.embeddings import DEFAULT_EMBEDDING_MODEL

_STOPWORDS = {
    "ja", "on", "sekä", "the", "and", "of", "in", "to", "for", "with", "using",
    "opinnäytetyö", "tutkimus", "kehittäminen", "suunnittelu", "toteutus", "case",
}


def _extract_cluster_label(cluster_rows: list[dict[str, Any]], cluster_id: int) -> str:
    """Generate an interpretable label from top keywords/subjects or title terms."""
    term_counts: Counter[str] = Counter()

    for row in cluster_rows:
        for field in ("keywords", "subject"):
            try:
                items = json.loads(row[field] or "[]")
            except (json.JSONDecodeError, TypeError):
                items = []
            for item in items:
                cleaned = " ".join(str(item).split()).strip()
                if cleaned and len(cleaned) > 2:
                    term_counts[cleaned.lower()] += 2

    if not term_counts:
        for row in cluster_rows:
            for word in re.findall(r"[A-Za-zÅÄÖåäö]{4,}", row["title"] or ""):
                lw = word.lower()
                if lw not in _STOPWORDS:
                    term_counts[lw] += 1

    top_terms = [term for term, _ in term_counts.most_common(3)]
    if not top_terms:
        return f"Topic Group {cluster_id + 1}"
    return " · ".join(t.title() for t in top_terms)


def _reduce_to_2d(vectors: np.ndarray) -> tuple[np.ndarray, str]:
    """Project high-dimensional vectors to 2D using UMAP, falling back to PCA on small sets."""
    n_samples = len(vectors)
    if n_samples == 1:
        return np.array([[0.0, 0.0]], dtype=np.float32), "single"
    if n_samples < 15:
        n_comp = min(2, n_samples, vectors.shape[1])
        coords = PCA(n_components=n_comp, random_state=42).fit_transform(vectors)
        if coords.shape[1] == 1:
            coords = np.hstack([coords, np.zeros((n_samples, 1), dtype=np.float32)])
        return coords.astype(np.float32), "pca"

    import umap

    reducer = umap.UMAP(
        n_components=2,
        n_neighbors=min(15, n_samples - 1),
        min_dist=0.1,
        metric="cosine",
        random_state=42,
    )
    coords = reducer.fit_transform(vectors)
    return np.asarray(coords, dtype=np.float32), "umap"


def cluster_and_project(
    db_path: str | Path,
    n_clusters: int = 8,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
) -> dict[str, Any]:
    """Run KMeans clustering + 2D projection and persist results in thesis_clusters."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT t.id, t.title, t.keywords, t.subject, t.language, e.embedding, e.dimension
            FROM theses t
            JOIN embeddings e ON e.thesis_id = t.id
            WHERE t.deleted = 0 AND e.model_name = ?
            ORDER BY t.id
            """,
            (model_name,),
        ).fetchall()

    n_samples = len(rows)
    if n_samples == 0:
        return {"total_clustered": 0, "clusters": [], "method": "none", "language_audit": {}}

    vectors = np.vstack(
        [np.frombuffer(r["embedding"], dtype=np.float32).reshape(r["dimension"]) for r in rows]
    )
    k = max(1, min(n_clusters, n_samples))
    if k == 1:
        labels = np.zeros((n_samples,), dtype=int)
    else:
        kmeans = KMeans(n_clusters=k, random_state=42, n_init="auto")
        labels = kmeans.fit_predict(vectors)

    coords_2d, method = _reduce_to_2d(vectors)

    grouped: dict[int, list[dict[str, Any]]] = {cid: [] for cid in range(k)}
    for idx, row in enumerate(rows):
        grouped[int(labels[idx])].append(dict(row))

    cluster_names = {cid: _extract_cluster_label(grouped[cid], cid) for cid in range(k)}
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM thesis_clusters")
        for idx, row in enumerate(rows):
            cid = int(labels[idx])
            conn.execute(
                """
                INSERT INTO thesis_clusters (thesis_id, cluster_id, cluster_label, x, y, method, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(row["id"]),
                    cid,
                    cluster_names[cid],
                    float(coords_2d[idx, 0]),
                    float(coords_2d[idx, 1]),
                    method,
                    now_iso,
                ),
            )
        conn.commit()

    cluster_summary = []
    single_lang_dominant = 0
    for cid in range(k):
        items = grouped[cid]
        langs = Counter((item["language"] or "unknown") for item in items)
        top_lang, top_count = langs.most_common(1)[0]
        dominance = round(top_count / len(items), 3) if items else 0.0
        if dominance >= 0.85 and len(items) >= 5:
            single_lang_dominant += 1
        cluster_summary.append(
            {
                "cluster_id": cid,
                "label": cluster_names[cid],
                "count": len(items),
                "languages": dict(langs),
                "top_language_share": dominance,
            }
        )

    return {
        "total_clustered": n_samples,
        "n_clusters": k,
        "method": method,
        "clusters": cluster_summary,
        "language_audit": {
            "clusters_with_85pct_single_language": single_lang_dominant,
            "total_clusters": k,
            "note": "Check whether Finnish and English theses separate by language vs. topic.",
        },
    }
