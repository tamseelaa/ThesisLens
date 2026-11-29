"""CLI script to generate thesis embeddings, rebuild FTS5, and compute 2D clusters."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.clustering import cluster_and_project
from app.services.embeddings import DEFAULT_EMBEDDING_MODEL, generate_and_store_embeddings


def main() -> int:
    parser = argparse.ArgumentParser(description="Build embeddings and 2D clusters for ThesisLens.")
    parser.add_argument("--db", default="data/researchradar.db", help="SQLite database path.")
    parser.add_argument("--model", default=DEFAULT_EMBEDDING_MODEL, help="SentenceTransformer model.")
    parser.add_argument("--clusters", type=int, default=8, help="Number of KMeans clusters.")
    args = parser.parse_args()

    print(f"Generating embeddings using {args.model}...")
    emb_summary = generate_and_store_embeddings(db_path=args.db, model_name=args.model)
    print(json.dumps(emb_summary, indent=2, ensure_ascii=False))

    print(f"\nRunning KMeans (k={args.clusters}) + 2D projection...")
    cluster_summary = cluster_and_project(db_path=args.db, n_clusters=args.clusters, model_name=args.model)
    print(json.dumps(cluster_summary, indent=2, ensure_ascii=False))

    out_path = Path("data/processed/cluster_audit.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cluster_summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
