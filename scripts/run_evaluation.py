"""CLI script to run the 20-question Plain LLM vs. Grounded RAG benchmark."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Config
from app.services.evaluation import run_benchmark
from app.services.llm_provider import create_provider


def main() -> int:
    parser = argparse.ArgumentParser(description="Run ThesisLens evaluation benchmark.")
    parser.add_argument("--questions", default="benchmarks/questions.json")
    parser.add_argument("--db", default=Config.DATABASE_PATH)
    parser.add_argument("--provider", default="ollama")
    parser.add_argument("--model", default="qwen2.5:1.5b")
    parser.add_argument("--results-dir", default="benchmarks/results")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    provider = create_provider(
        provider_name=args.provider,
        model=args.model,
        ollama_base_url=Config.OLLAMA_BASE_URL,
    )
    print(f"Running benchmark with {provider.provider_name} ({provider.model_name}) on {args.db}...")
    result = run_benchmark(
        questions_path=args.questions,
        db_path=args.db,
        provider=provider,
        results_dir=args.results_dir,
        emb_model=Config.EMBEDDING_MODEL,
        limit=args.limit,
    )
    print(json.dumps(result["summary"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
