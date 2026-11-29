"""Main web page routes for ThesisLens."""

from __future__ import annotations

from flask import Blueprint, current_app, render_template

from app.models.database import get_connection

main_bp = Blueprint("main", __name__)


def _get_status_context() -> dict:
    """Fetch database freshness and count summary for the UI status strip."""
    db_path = current_app.config["DATABASE_PATH"]
    with get_connection(db_path) as conn:
        total_theses = conn.execute("SELECT COUNT(*) FROM theses WHERE deleted = 0").fetchone()[0]
        total_clusters = conn.execute(
            "SELECT COUNT(DISTINCT cluster_id) FROM thesis_clusters"
        ).fetchone()[0]
        last_harvest = conn.execute(
            "SELECT finished_at, status, records_saved FROM harvest_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        emb_model_row = conn.execute(
            "SELECT model_name FROM embeddings LIMIT 1"
        ).fetchone()
        langs = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT language FROM theses WHERE deleted = 0 AND language != '' ORDER BY language"
            ).fetchall()
        ]
        years = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT substr(publication_date, 1, 4) AS yr "
                "FROM theses WHERE deleted = 0 AND length(publication_date) >= 4 ORDER BY yr DESC"
            ).fetchall()
        ]

    provider = current_app.config["LLM_PROVIDER"] or "Not configured"
    model = current_app.config["OLLAMA_MODEL"]
    llm_display = f"{provider} ({model})" if model else provider

    return {
        "total_theses": int(total_theses),
        "total_clusters": int(total_clusters),
        "last_harvest": dict(last_harvest) if last_harvest else None,
        "embedding_model": emb_model_row["model_name"] if emb_model_row else current_app.config["EMBEDDING_MODEL"],
        "llm_provider": llm_display,
        "languages": langs,
        "years": years,
    }


@main_bp.route("/")
@main_bp.route("/research")
def explorer():
    """Render the Research Explorer page with interactive 2D map and search."""
    return render_template("explorer.html", status=_get_status_context())
