"""Routes for Research Analysis (gap detection, evidence indicators, programme finder)."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, render_template, request

from app.routes.main import _get_status_context
from app.services.gap_analysis import analyze_topic
from app.services.programmes import find_programmes

research_bp = Blueprint("research", __name__)


@research_bp.route("/analysis")
def analysis_page():
    """Render the Research Analysis page."""
    return render_template("analysis.html", status=_get_status_context())


@research_bp.post("/api/analyze")
def analyze():
    """Run deterministic gap analysis, evidence scoring, and degree-programme matching."""
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("query") or "").strip()
    if not query:
        return jsonify({"error": "Please enter a non-empty research question."}), 400

    try:
        top_k = min(max(int(payload.get("top_k", 30)), 5), 60)
        min_theme_count = min(max(int(payload.get("min_theme_count", 3)), 2), 20)
        max_pair_count = min(max(int(payload.get("max_pair_count", 1)), 0), 10)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric analysis parameter."}), 400

    db_path = current_app.config["DATABASE_PATH"]
    model_name = current_app.config["EMBEDDING_MODEL"]

    try:
        analysis = analyze_topic(
            query=query,
            db_path=db_path,
            top_k=top_k,
            min_theme_count=min_theme_count,
            max_pair_count=max_pair_count,
            model_name=model_name,
        )
        if analysis["evidence_indicators"]["label"] == "Insufficient":
            programmes = {
                "direct_matches": [],
                "inferred_matches": [],
                "note": "Withheld: insufficient evidence in the indexed dataset to recommend degree programmes.",
            }
        else:
            top_theme_names = [t["theme"] for t in analysis.get("themes", [])[:5]]
            programmes = find_programmes(
                query=query,
                related_theses=analysis["related_theses"],
                db_path=db_path,
                model_name=model_name,
                themes=top_theme_names,
            )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    analysis["programmes"] = programmes
    return jsonify(analysis)

