"""Unit tests for benchmark evaluation metrics, runner, and /evaluate routes."""

from __future__ import annotations

import json

import numpy as np

from app import create_app
from app.models.database import get_connection, init_db, rebuild_fts_index, save_thesis
from app.services.evaluation import (
    compute_precision_at_5,
    evaluate_citation_existence,
    evaluate_refusal,
    load_evaluation_data,
    run_benchmark,
)
from app.services.llm_provider import LLMProvider


class MockEvalProvider(LLMProvider):
    provider_name = "mock"
    model_name = "mock-1.5b"

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> dict:
        if "do not have access" in system_prompt.lower():
            return {
                "text": json.dumps({"status": "answered", "answer": "Guessing", "cited_ids": ["oai:fake:999"]}),
                "provider": self.provider_name,
                "model": self.model_name,
                "latency_ms": 5.0,
            }
        return {
            "text": json.dumps(
                {
                    "research_title": "Exploratory AI Study",
                    "background": "Grounded",
                    "observed_research_landscape": "AI theses",
                    "potential_research_opportunity": "Signal",
                    "research_question": "How?",
                    "objectives": ["Obj 1"],
                    "suggested_methodology": "Empirical",
                    "cited_ids": ["oai:theseus.fi:1"],
                    "limitations": ["Sample only."],
                }
            ),
            "provider": self.provider_name,
            "model": self.model_name,
            "latency_ms": 8.0,
        }


def test_metrics_and_empty_evaluation_state(tmp_path):
    empty_res = load_evaluation_data(tmp_path / "missing")
    assert empty_res["has_results"] is False

    assert evaluate_refusal("refused", "refuse") is True
    assert evaluate_refusal("answered", "refuse") is False
    assert evaluate_refusal("answered", "answer") is True

    p5 = compute_precision_at_5(
        [{"oai_id": "oai:1", "title": "Solar energy", "abstract": "", "degree_program": "", "keywords": []}],
        expected_oai_ids=["oai:1"],
        expected_terms=["solar"],
    )
    assert p5 == 0.2


def test_run_benchmark_exports_json_and_routes(tmp_path):
    db_path = tmp_path / "eval.db"
    init_db(db_path)
    vec = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    with get_connection(db_path) as conn:
        for idx in (1, 2):
            save_thesis(
                conn,
                {
                    "oai_id": f"oai:theseus.fi:{idx}",
                    "title": f"Artificial Intelligence in Smart Buildings {idx}",
                    "abstract": "AI and machine learning.",
                    "author": f"A{idx}",
                    "publication_date": "2025",
                    "keywords": '["ai"]',
                    "subject": "[]",
                    "degree_program": "Information and Communications Technology",
                    "department": "Metropolia",
                    "language": "eng",
                    "source_url": f"https://www.theseus.fi/handle/{idx}",
                    "metadata_json": "{}",
                    "deleted": 0,
                    "updated_at": "2026-11-28T00:00:00+00:00",
                },
            )
            tid = conn.execute("SELECT id FROM theses WHERE oai_id = ?", (f"oai:theseus.fi:{idx}",)).fetchone()[0]
            conn.execute(
                "INSERT INTO embeddings (thesis_id, model_name, dimension, embedding, text_hash, created_at) "
                "VALUES (?, 'test-model', 4, ?, 'h', '2026-11-28T00:00:00+00:00')",
                (tid, vec.tobytes()),
            )
        conn.commit()
        rebuild_fts_index(conn)

    cit = evaluate_citation_existence(["oai:theseus.fi:1", "oai:fake:999"], db_path)
    assert cit["valid_count"] == 1
    assert cit["invalid_count"] == 1
    assert cit["existence_rate"] == 0.5

    q_file = tmp_path / "questions.json"
    q_file.write_text(
        json.dumps(
            [
                {
                    "id": "Q1",
                    "category": "direct",
                    "question": "AI in smart buildings?",
                    "expected_behavior": "answer",
                    "expected_oai_ids": ["oai:theseus.fi:1"],
                    "expected_terms": ["artificial intelligence"],
                },
                {
                    "id": "Q2",
                    "category": "insufficient",
                    "question": "Roman pottery?",
                    "expected_behavior": "refuse",
                    "expected_oai_ids": [],
                    "expected_terms": [],
                },
            ]
        ),
        encoding="utf-8",
    )

    res_dir = tmp_path / "results"
    out = run_benchmark(
        questions_path=q_file,
        db_path=db_path,
        provider=MockEvalProvider(),
        results_dir=res_dir,
        emb_model="test-model",
        query_encoder=lambda q, m: (
            np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
            if "AI" in q
            else np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32)
        ),
    )
    assert out["summary"]["rag"]["refusal_correct_count"] == 2
    assert out["summary"]["baseline"]["total_invalid_citations"] == 2

    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_path),
            "EVALUATION_RESULTS_DIR": str(res_dir),
        }
    )
    client = app.test_client()
    assert client.get("/evaluate").status_code == 200
    assert client.get("/api/evaluation").get_json()["has_results"] is True
