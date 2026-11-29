"""Routes for the /evaluate dashboard and benchmark results API."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, render_template

from app.services.evaluation import load_evaluation_data

evaluation_bp = Blueprint("evaluation", __name__)


@evaluation_bp.route("/evaluate")
def evaluate_page():
    """Render the Evaluation dashboard."""
    results_dir = current_app.config.get("EVALUATION_RESULTS_DIR", "benchmarks/results")
    data = load_evaluation_data(results_dir)
    return render_template("evaluate.html", eval_data=data)


@evaluation_bp.get("/api/evaluation")
def evaluation_api():
    """Return actual saved benchmark results (never invented demo numbers)."""
    results_dir = current_app.config.get("EVALUATION_RESULTS_DIR", "benchmarks/results")
    return jsonify(load_evaluation_data(results_dir))
