"""REST API endpoints for ThesisLens semantic search and 2D cluster map."""

from __future__ import annotations

import json

from flask import Blueprint, current_app, jsonify, request

from app.models.database import get_connection
from app.services.retrieval import retrieve_relevant_theses

api_bp = Blueprint("api", __name__)


@api_bp.get("/health")
def health():
    """Return service health and dataset counts."""
    db_path = current_app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        theses_count = conn.execute("SELECT COUNT(*) FROM theses WHERE deleted = 0").fetchone()[0]
        emb_count = conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
    return jsonify(
        {
            "status": "ok",
            "total_theses": int(theses_count),
            "total_embeddings": int(emb_count),
        }
    )


@api_bp.get("/map")
def cluster_map():
    """Return 2D thesis coordinates and cluster metadata for Plotly visualization."""
    db_path = current_app.config["DATABASE_PATH"]
    year_from = request.args.get("year_from") or None
    year_to = request.args.get("year_to") or None
    language = request.args.get("language") or None
    cluster_id = request.args.get("cluster_id")

    where = ["t.deleted = 0"]
    params: list = []

    if year_from:
        where.append("substr(t.publication_date, 1, 4) >= ?")
        params.append(year_from[:4])
    if year_to:
        where.append("substr(t.publication_date, 1, 4) <= ?")
        params.append(year_to[:4])
    if language and language.lower() != "all":
        where.append("lower(t.language) = ?")
        params.append(language.strip().lower())
    if cluster_id is not None and cluster_id != "" and cluster_id != "all":
        try:
            where.append("c.cluster_id = ?")
            params.append(int(cluster_id))
        except ValueError:
            return jsonify({"error": "Invalid cluster_id parameter."}), 400

    sql = f"""
        SELECT
            t.id AS thesis_id, t.oai_id, t.title, t.publication_date,
            t.degree_program, t.language, t.source_url,
            c.cluster_id, c.cluster_label, c.x, c.y, c.method
        FROM theses t
        JOIN thesis_clusters c ON c.thesis_id = t.id
        WHERE {' AND '.join(where)}
        ORDER BY c.cluster_id, t.id
    """

    with get_connection(db_path) as conn:
        points = [dict(r) for r in conn.execute(sql, params).fetchall()]
        clusters = [
            dict(r)
            for r in conn.execute(
                "SELECT cluster_id, cluster_label, COUNT(*) AS count "
                "FROM thesis_clusters GROUP BY cluster_id, cluster_label ORDER BY cluster_id"
            ).fetchall()
        ]

    return jsonify({"points": points, "clusters": clusters})


@api_bp.post("/search")
def search():
    """Run Hybrid RAG search and return ranked theses plus approximate 2D query coordinates."""
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("query") or "").strip()
    if not query:
        return jsonify({"error": "Please enter a non-empty research query."}), 400

    try:
        top_k = min(max(int(payload.get("top_k", 10)), 1), 30)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid top_k parameter."}), 400

    cluster_raw = payload.get("cluster_id")
    cluster_id = None
    if cluster_raw not in (None, "", "all"):
        try:
            cluster_id = int(cluster_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid cluster_id parameter."}), 400

    db_path = current_app.config["DATABASE_PATH"]
    model_name = current_app.config["EMBEDDING_MODEL"]

    try:
        results = retrieve_relevant_theses(
            query=query,
            db_path=db_path,
            top_k=top_k,
            year_from=payload.get("year_from") or None,
            year_to=payload.get("year_to") or None,
            language=payload.get("language") or None,
            cluster_id=cluster_id,
            model_name=model_name,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    query_point = None
    if results:
        top_ids = [r["thesis_id"] for r in results[:5]]
        placeholders = ",".join("?" for _ in top_ids)
        with get_connection(db_path) as conn:
            coords = conn.execute(
                f"SELECT thesis_id, x, y FROM thesis_clusters WHERE thesis_id IN ({placeholders})",
                top_ids,
            ).fetchall()
        coord_map = {int(c["thesis_id"]): (float(c["x"]), float(c["y"])) for c in coords}
        weights = []
        xs = []
        ys = []
        for r in results[:5]:
            if r["thesis_id"] in coord_map:
                w = max(float(r["similarity"]), 0.05)
                x, y = coord_map[r["thesis_id"]]
                weights.append(w)
                xs.append(x * w)
                ys.append(y * w)
        if weights:
            w_sum = sum(weights)
            query_point = {"x": round(sum(xs) / w_sum, 4), "y": round(sum(ys) / w_sum, 4), "label": query}

    return jsonify({"query": query, "count": len(results), "results": results, "query_point": query_point})


@api_bp.get("/thesis/<int:thesis_id>")
def thesis_detail(thesis_id: int):
    """Return full details for a single thesis record."""
    db_path = current_app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT t.*, c.cluster_id, c.cluster_label
            FROM theses t
            LEFT JOIN thesis_clusters c ON c.thesis_id = t.id
            WHERE t.id = ? AND t.deleted = 0
            """,
            (thesis_id,),
        ).fetchone()

    if not row:
        return jsonify({"error": "Thesis not found."}), 404

    data = dict(row)
    data["keywords"] = json.loads(data.get("keywords") or "[]")
    data["subject"] = json.loads(data.get("subject") or "[]")
    data.pop("metadata_json", None)
    return jsonify(data)
