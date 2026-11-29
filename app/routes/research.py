"""Routes for Research Analysis (gap detection, evidence indicators, programme finder, grounded AI)."""

from __future__ import annotations

import os

from flask import Blueprint, current_app, jsonify, render_template, request

from app.routes.main import _get_status_context
from app.services.gap_analysis import analyze_topic
from app.services.grounding import synthesize_grounded_proposal
from app.services.llm_provider import LLMProviderError, create_provider, list_ollama_models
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


@research_bp.get("/api/providers")
def providers():
    """Return live Ollama availability/models and explicit external API status."""
    ollama_url = current_app.config["OLLAMA_BASE_URL"]
    ollama_info = list_ollama_models(ollama_url)
    api_enabled = current_app.config.get("API_ENABLED", False) and bool(os.getenv("API_KEY", "").strip())
    return jsonify(
        {
            "default_provider": "ollama",
            "ollama": {
                **ollama_info,
                "base_url": ollama_url,
                "configured_model": current_app.config.get("OLLAMA_MODEL", ""),
            },
            "api": {
                "enabled": api_enabled,
                "requires_explicit_consent": True,
            },
        }
    )


@research_bp.post("/api/synthesize")
def synthesize():
    """Run grounded LLM proposal synthesis using an explicitly chosen provider."""
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("query") or "").strip()
    if not query:
        return jsonify({"error": "Please enter a non-empty research question."}), 400

    provider_name = str(payload.get("provider") or "ollama").strip().lower()
    model_name = payload.get("model")
    explicit_consent = bool(payload.get("explicit_api_consent", False))

    try:
        top_k = min(max(int(payload.get("top_k", 30)), 5), 60)
        min_theme_count = min(max(int(payload.get("min_theme_count", 3)), 2), 20)
        max_pair_count = min(max(int(payload.get("max_pair_count", 1)), 0), 10)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric analysis parameter."}), 400

    db_path = current_app.config["DATABASE_PATH"]
    emb_model = current_app.config["EMBEDDING_MODEL"]

    try:
        provider = create_provider(
            provider_name=provider_name,
            model=model_name if model_name else None,
            explicit_api_consent=explicit_consent,
            ollama_base_url=current_app.config["OLLAMA_BASE_URL"],
        )
        analysis = analyze_topic(
            query=query,
            db_path=db_path,
            top_k=top_k,
            min_theme_count=min_theme_count,
            max_pair_count=max_pair_count,
            model_name=emb_model,
        )
        result = synthesize_grounded_proposal(analysis, provider)
        return jsonify(result)
    except LLMProviderError as exc:
        return jsonify({"error": str(exc)}), 503
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

