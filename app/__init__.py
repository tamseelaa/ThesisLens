"""Flask application factory for ThesisLens."""

from __future__ import annotations

from typing import Optional

from flask import Flask, jsonify

from app.config import Config
from app.models.database import init_db


def create_app(test_config: Optional[dict] = None) -> Flask:
    """Create and configure the ThesisLens Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE_PATH"])

    from app.routes.api import api_bp
    from app.routes.evaluation import evaluation_bp
    from app.routes.main import main_bp
    from app.routes.research import research_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(research_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(500)
    def server_error(_err):
        return jsonify({"error": "An internal server error occurred."}), 500

    return app
