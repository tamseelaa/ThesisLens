"""Integration tests for Flask pages, empty-database states, and JSON error handling."""

from __future__ import annotations

from app import create_app


def test_all_three_pages_render_on_empty_database(tmp_path):
    empty_db = tmp_path / "empty.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(empty_db),
            "EVALUATION_RESULTS_DIR": str(tmp_path / "no_results"),
        }
    )
    client = app.test_client()

    for route in ("/", "/research", "/analysis", "/evaluate"):
        resp = client.get(route)
        assert resp.status_code == 200, f"{route} returned {resp.status_code}"
        assert b"Traceback" not in resp.data

    health = client.get("/api/health").get_json()
    assert health == {"status": "ok", "total_theses": 0, "total_embeddings": 0}

    map_data = client.get("/api/map").get_json()
    assert map_data == {"points": [], "clusters": []}


def test_error_responses_never_expose_tracebacks(tmp_path):
    empty_db = tmp_path / "empty.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(empty_db)})
    client = app.test_client()

    bad_requests = [
        ("GET", "/api/thesis/99999", None, 404),
        ("GET", "/api/map?cluster_id=notanint", None, 400),
        ("POST", "/api/search", {"query": ""}, 400),
        ("POST", "/api/search", {"query": "ai", "cluster_id": "bad"}, 400),
        ("POST", "/api/analyze", {"query": ""}, 400),
        ("POST", "/api/analyze", {"query": "ai", "top_k": "bad"}, 400),
        ("POST", "/api/synthesize", {"query": ""}, 400),
        ("POST", "/api/synthesize", {"query": "ai", "provider": "invalid"}, 503),
    ]
    for method, url, body, expected_status in bad_requests:
        resp = client.get(url) if method == "GET" else client.post(url, json=body)
        assert resp.status_code == expected_status
        data = resp.get_json()
        assert isinstance(data, dict) and "error" in data
        assert "Traceback" not in str(data)
