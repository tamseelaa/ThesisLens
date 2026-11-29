"""Unit tests for embeddings, Hybrid RAG retrieval, filtering, and clustering."""

from __future__ import annotations

import json
from unittest.mock import patch

import numpy as np
import pytest

from app import create_app
from app.models.database import get_connection, init_db, rebuild_fts_index, save_thesis
from app.services.clustering import cluster_and_project
from app.services.embeddings import compute_text_hash, prepare_embedding_text
from app.services.retrieval import retrieve_relevant_theses


def _seed_sample_theses(db_path):
    init_db(db_path)
    records = [
        {
            "oai_id": "oai:theseus.fi:1",
            "title": "Predictive Maintenance Using Edge AI in Smart Buildings",
            "abstract": "Sensor data and edge machine learning for HVAC fault detection.",
            "author": "Author One",
            "publication_date": "2025",
            "keywords": json.dumps(["edge ai", "predictive maintenance", "smart buildings"]),
            "subject": json.dumps(["Information Technology"]),
            "degree_program": "Information Technology",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/1",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:2",
            "title": "Sairaanhoitajan perehdytys vuodeosastolla",
            "abstract": "Perehdytysopas ja hoitotyön laatu sairaalaympäristössä.",
            "author": "Author Two",
            "publication_date": "2024",
            "keywords": json.dumps(["hoitotyö", "perehdytys"]),
            "subject": json.dumps(["Health Care"]),
            "degree_program": "Nursing",
            "department": "Metropolia",
            "language": "fin",
            "source_url": "https://www.theseus.fi/handle/2",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:3",
            "title": "Minimal Record Without Abstract",
            "abstract": "",
            "author": "Author Three",
            "publication_date": "2023",
            "keywords": "[]",
            "subject": "[]",
            "degree_program": "",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/3",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
    ]
    vecs = [
        np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
        np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32),
        np.array([0.2, 0.2, 0.9, 0.0], dtype=np.float32),
    ]
    with get_connection(db_path) as conn:
        for rec, vec in zip(records, vecs):
            save_thesis(conn, rec)
            tid = conn.execute("SELECT id FROM theses WHERE oai_id = ?", (rec["oai_id"],)).fetchone()[0]
            norm_vec = vec / np.linalg.norm(vec)
            conn.execute(
                "INSERT INTO embeddings (thesis_id, model_name, dimension, embedding, text_hash, created_at) "
                "VALUES (?, 'test-model', 4, ?, 'hash', '2026-11-28T00:00:00+00:00')",
                (tid, norm_vec.astype(np.float32).tobytes()),
            )
        conn.commit()
        rebuild_fts_index(conn)


def test_prepare_embedding_text_skips_empty_and_authors():
    text = prepare_embedding_text(
        {
            "title": "Edge AI",
            "abstract": "",
            "keywords": '["ai", "iot"]',
            "subject": "[]",
            "degree_program": "IT",
            "author": "Secret Name",
        }
    )
    assert "Title: Edge AI" in text
    assert "Keywords: ai, iot" in text
    assert "Abstract:" not in text
    assert "Secret Name" not in text
    assert len(compute_text_hash(text)) == 64


def test_empty_dataset_retrieval_and_clustering(tmp_path):
    db_path = tmp_path / "empty.db"
    init_db(db_path)
    results = retrieve_relevant_theses(
        "edge ai",
        db_path=db_path,
        model_name="test-model",
        query_encoder=lambda q, m: np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
    )
    assert results == []
    cluster_info = cluster_and_project(db_path=db_path, n_clusters=5, model_name="test-model")
    assert cluster_info["total_clustered"] == 0


def test_empty_query_raises(tmp_path):
    db_path = tmp_path / "empty.db"
    init_db(db_path)
    with pytest.raises(ValueError):
        retrieve_relevant_theses("   ", db_path=db_path)


def test_hybrid_retrieval_filters_and_finnish_query(tmp_path):
    db_path = tmp_path / "sample.db"
    _seed_sample_theses(db_path)

    # English Edge AI query
    res_en = retrieve_relevant_theses(
        "Edge AI smart buildings",
        db_path=db_path,
        top_k=5,
        model_name="test-model",
        query_encoder=lambda q, m: np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
    )
    assert len(res_en) == 3
    assert res_en[0]["oai_id"] == "oai:theseus.fi:1"
    assert res_en[0]["fts_matched"] is True

    # Finnish query + language filter
    res_fi = retrieve_relevant_theses(
        "hoitotyön perehdytys",
        db_path=db_path,
        language="fin",
        model_name="test-model",
        query_encoder=lambda q, m: np.array([0.0, 1.0, 0.0, 0.0], dtype=np.float32),
    )
    assert len(res_fi) == 1
    assert res_fi[0]["oai_id"] == "oai:theseus.fi:2"

    # Year filter
    res_2025 = retrieve_relevant_theses(
        "Edge AI",
        db_path=db_path,
        year_from="2025",
        model_name="test-model",
        query_encoder=lambda q, m: np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
    )
    assert [r["oai_id"] for r in res_2025] == ["oai:theseus.fi:1"]


def test_small_dataset_clustering_and_flask_routes(tmp_path):
    db_path = tmp_path / "sample.db"
    _seed_sample_theses(db_path)
    summary = cluster_and_project(db_path=db_path, n_clusters=2, model_name="test-model")
    assert summary["total_clustered"] == 3
    assert summary["method"] == "pca"

    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_path), "EMBEDDING_MODEL": "test-model"})
    client = app.test_client()

    assert client.get("/").status_code == 200
    assert client.get("/api/health").get_json()["total_theses"] == 3
    assert len(client.get("/api/map").get_json()["points"]) == 3
    assert client.post("/api/search", json={"query": ""}).status_code == 400
    assert client.get("/api/thesis/1").status_code == 200
