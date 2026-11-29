"""Unit tests for deterministic gap analysis, evidence indicators, and programme finder."""

from __future__ import annotations

import json

import numpy as np

from app import create_app
from app.models.database import get_connection, init_db, rebuild_fts_index, save_thesis
from app.services.gap_analysis import analyze_topic, compute_evidence_indicators
from app.services.programmes import find_programmes, seed_curated_programmes


def _seed_gap_db(db_path):
    init_db(db_path)
    theses = [
        {
            "oai_id": "oai:theseus.fi:10",
            "title": "Smart Buildings HVAC Automation",
            "abstract": "Automation and energy efficiency in smart buildings.",
            "author": "A1",
            "publication_date": "2024",
            "keywords": json.dumps(["smart buildings", "automation"]),
            "subject": json.dumps(["Building Services"]),
            "degree_program": "Civil and Construction Engineering",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/10",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:11",
            "title": "Smart Buildings IoT Sensors",
            "abstract": "IoT sensors for smart buildings.",
            "author": "A2",
            "publication_date": "2025",
            "keywords": json.dumps(["smart buildings", "iot"]),
            "subject": json.dumps(["Building Services"]),
            "degree_program": "Information and Communications Technology",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/11",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:12",
            "title": "Smart Buildings Digital Twin",
            "abstract": "Digital twin visualization for smart buildings.",
            "author": "A3",
            "publication_date": "2025",
            "keywords": json.dumps(["smart buildings"]),
            "subject": json.dumps(["Building Services"]),
            "degree_program": "Civil and Construction Engineering",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/12",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:13",
            "title": "Edge AI Anomaly Detection",
            "abstract": "Edge AI for industrial predictive maintenance.",
            "author": "A4",
            "publication_date": "2025",
            "keywords": json.dumps(["edge ai", "predictive maintenance"]),
            "subject": json.dumps(["Information Technology"]),
            "degree_program": "Information and Communications Technology",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/13",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:14",
            "title": "Edge AI Microcontroller Deployment",
            "abstract": "TinyML and edge ai inference.",
            "author": "A5",
            "publication_date": "2026",
            "keywords": json.dumps(["edge ai"]),
            "subject": json.dumps(["Information Technology"]),
            "degree_program": "Information and Communications Technology",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/14",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
        {
            "oai_id": "oai:theseus.fi:15",
            "title": "Edge AI Vision Systems",
            "abstract": "Computer vision on edge ai devices.",
            "author": "A6",
            "publication_date": "2026",
            "keywords": json.dumps(["edge ai"]),
            "subject": json.dumps(["Information Technology"]),
            "degree_program": "Information and Communications Technology",
            "department": "Metropolia",
            "language": "eng",
            "source_url": "https://www.theseus.fi/handle/15",
            "metadata_json": "{}",
            "deleted": 0,
            "updated_at": "2026-11-28T00:00:00+00:00",
        },
    ]
    vec = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    with get_connection(db_path) as conn:
        for t in theses:
            save_thesis(conn, t)
            tid = conn.execute("SELECT id FROM theses WHERE oai_id = ?", (t["oai_id"],)).fetchone()[0]
            conn.execute(
                "INSERT INTO embeddings (thesis_id, model_name, dimension, embedding, text_hash, created_at) "
                "VALUES (?, 'test-model', 4, ?, 'h', '2026-11-28T00:00:00+00:00')",
                (tid, vec.tobytes()),
            )
        conn.commit()
        rebuild_fts_index(conn)


def test_theme_extraction_and_intersections(tmp_path):
    db_path = tmp_path / "gap.db"
    _seed_gap_db(db_path)

    result = analyze_topic(
        query="smart buildings edge ai",
        db_path=db_path,
        top_k=10,
        min_theme_count=3,
        max_pair_count=0,
        model_name="test-model",
        query_encoder=lambda q, m: np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
    )

    pairs = {(i["theme_a"], i["theme_b"]) for i in result["intersections"]}
    assert ("edge ai", "smart buildings") in pairs
    assert result["evidence_indicators"]["label"] == "Strong"
    assert len(result["proposal_template"]["supporting_thesis_references"]) == 5


def test_evidence_indicator_labels():
    insufficient = compute_evidence_indicators([{"similarity": 0.72, "publication_date": "2024"}])
    assert insufficient["label"] == "Insufficient"

    weak = compute_evidence_indicators(
        [
            {"similarity": 0.835, "publication_date": "2024", "abstract": "a", "degree_program": "IT", "fts_matched": True},
            {"similarity": 0.830, "publication_date": "2025", "abstract": "b", "degree_program": "IT", "fts_matched": False},
        ]
    )
    assert weak["label"] == "Weak"


def test_programme_finder_separates_direct_and_inferred(tmp_path):
    db_path = tmp_path / "prog.db"
    init_db(db_path)
    assert seed_curated_programmes(db_path) == 10

    related = [
        {"oai_id": "oai:1", "title": "T1", "source_url": "https://theseus.fi/1", "degree_program": "Information and Communications Technology", "similarity": 0.88},
        {"oai_id": "oai:2", "title": "T2", "source_url": "https://theseus.fi/2", "degree_program": "", "similarity": 0.85},
    ]
    res = find_programmes(
        query="edge ai",
        related_theses=related,
        db_path=db_path,
        model_name="test-model",
        query_encoder=lambda q, m: np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
        passage_encoder=lambda texts, m: np.tile(np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32), (len(texts), 1)),
    )
    assert len(res["direct_matches"]) == 1
    assert res["direct_matches"][0]["match_type"] == "direct_metadata"
    assert all(m["match_type"] == "related (inferred)" for m in res["inferred_matches"])


def test_analysis_routes(tmp_path):
    db_path = tmp_path / "routes.db"
    _seed_gap_db(db_path)
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_path), "EMBEDDING_MODEL": "test-model"})
    client = app.test_client()

    assert client.get("/analysis").status_code == 200
    assert client.post("/api/analyze", json={"query": ""}).status_code == 400


def test_insufficient_evidence_withholds_noise(tmp_path):
    db_path = tmp_path / "insuff.db"
    _seed_gap_db(db_path)

    # Orthogonal query -> similarity 0.0 -> Insufficient
    result = analyze_topic(
        query="ancient roman pottery archaeology",
        db_path=db_path,
        top_k=10,
        model_name="test-model",
        query_encoder=lambda q, m: np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32),
    )
    assert result["evidence_indicators"]["label"] == "Insufficient"
    assert result["intersections"] == []
    assert result["themes"] == []
