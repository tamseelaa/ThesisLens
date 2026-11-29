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
from sklearn.feature_extraction.text import TfidfVectorizer

from app.models.database import get_connection, init_db
from app.services.embeddings import DEFAULT_EMBEDDING_MODEL

_STOPWORDS = {
    "ja", "on", "sekä", "että", "kuin", "tai", "mutta", "myös", "varten", "kautta",
    "the", "and", "of", "in", "to", "for", "with", "using", "based", "from", "into",
    "opinnäytetyö", "tutkimus", "kehittäminen", "suunnittelu", "toteutus", "case", "study",
    "thesis", "development", "design", "analysis", "implementation", "system", "systems",
    "application", "applications", "metropolia", "company", "yritys", "oy", "project",
}


def _extract_all_cluster_labels(grouped: dict[int, list[dict[str, Any]]], k: int) -> dict[int, str]:
    """Generate distinctive cluster labels using TF-IDF across cluster title+keyword corpora."""
    docs: list[str] = []
    for cid in range(k):
        parts: list[str] = []
        for row in grouped[cid]:
            title = str(row.get("title") or "")
            kws = []
            try:
                kws = json.loads(row.get("keywords") or "[]")
            except (json.JSONDecodeError, TypeError):
                kws = []
            parts.append(title)
            if kws:
                parts.append(" ".join(str(x) for x in kws))
        docs.append(" ".join(parts))

    if k <= 1 or not any(d.strip() for d in docs):
        return {cid: f"Topic Group {cid + 1}" for cid in range(k)}

    try:
        vec = TfidfVectorizer(
            stop_words=list(_STOPWORDS),
            token_pattern=r"(?u)\b[A-Za-zÅÄÖåäö]{3,}\b",
            ngram_range=(1, 2),
            max_features=2000,
        )
        tfidf = vec.fit_transform(docs)
        feature_names = vec.get_feature_names_out()
    except ValueError:
        return {cid: f"Topic Group {cid + 1}" for cid in range(k)}

    labels: dict[int, str] = {}
    for cid in range(k):
        row_scores = tfidf[cid].toarray().ravel()
        top_indices = np.argsort(-row_scores)
        chosen: list[str] = []
        for idx in top_indices:
            if row_scores[idx] <= 0:
                break
            term = feature_names[idx]
            # Avoid picking both a unigram and a bigram containing it
            if any(term in existing or existing in term for existing in chosen):
                continue
            chosen.append(term)
            if len(chosen) == 3:
                break
        labels[cid] = " · ".join(t.title() for t in chosen) if chosen else f"Topic Group {cid + 1}"
    return labels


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
            SELECT t.id, t.title, t.keywords, t.subject, t.degree_program, t.language, e.embedding, e.dimension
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

    cluster_names = _extract_all_cluster_labels(grouped, k)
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
