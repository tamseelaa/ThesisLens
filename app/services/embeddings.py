"""Embedding text preparation, model caching, and SQLite vector persistence."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

from app.models.database import get_connection, init_db, rebuild_fts_index

DEFAULT_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
_MODEL_CACHE: dict[str, Any] = {}


def _parse_json_list(raw: Any) -> list[str]:
    """Parse a JSON list string or return a list of strings."""
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if not raw:
        return []
    try:
        parsed = json.loads(str(raw))
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except (json.JSONDecodeError, TypeError):
        pass
    return [str(raw).strip()] if str(raw).strip() else []


def prepare_embedding_text(thesis: dict[str, Any]) -> str:
    """Build normalized document text for embedding without personal author fields."""
    parts: list[str] = []

    title = " ".join(str(thesis.get("title") or "").split()).strip()
    abstract = " ".join(str(thesis.get("abstract") or "").split()).strip()
    keywords = ", ".join(_parse_json_list(thesis.get("keywords")))
    subject = ", ".join(_parse_json_list(thesis.get("subject")))
    programme = " ".join(str(thesis.get("degree_program") or "").split()).strip()

    if title:
        parts.append(f"Title: {title}")
    if abstract:
        parts.append(f"Abstract: {abstract}")
    if keywords:
        parts.append(f"Keywords: {keywords}")
    if subject:
        parts.append(f"Subject: {subject}")
    if programme:
        parts.append(f"Programme: {programme}")

    return "\n".join(parts)


def compute_text_hash(text: str) -> str:
    """Compute SHA-256 hash of prepared embedding text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_embedding_model(model_name: str = DEFAULT_EMBEDDING_MODEL) -> Any:
    """Load and cache a SentenceTransformer model on CPU, preferring local cache first."""
    if model_name not in _MODEL_CACHE:
        from sentence_transformers import SentenceTransformer

        try:
            from huggingface_hub import snapshot_download

            local_path = snapshot_download(model_name, local_files_only=True)
            _MODEL_CACHE[model_name] = SentenceTransformer(
                local_path, device="cpu", local_files_only=True
            )
        except Exception:
            _MODEL_CACHE[model_name] = SentenceTransformer(model_name, device="cpu")
    return _MODEL_CACHE[model_name]


def _uses_e5_prefix(model_name: str) -> bool:
    return "e5" in model_name.lower()


def encode_passages(texts: list[str], model_name: str = DEFAULT_EMBEDDING_MODEL) -> np.ndarray:
    """Encode document passages into L2-normalized float32 embeddings."""
    if not texts:
        return np.empty((0, 0), dtype=np.float32)
    model = get_embedding_model(model_name)
    prefixed = [f"passage: {t}" for t in texts] if _uses_e5_prefix(model_name) else texts
    vectors = model.encode(prefixed, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vectors, dtype=np.float32)


def encode_query(query: str, model_name: str = DEFAULT_EMBEDDING_MODEL) -> np.ndarray:
    """Encode a search query into a 1D L2-normalized float32 vector."""
    cleaned = " ".join(query.split()).strip()
    if not cleaned:
        raise ValueError("Query must not be empty.")
    model = get_embedding_model(model_name)
    text = f"query: {cleaned}" if _uses_e5_prefix(model_name) else cleaned
    vector = model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
    return np.asarray(vector, dtype=np.float32)


def generate_and_store_embeddings(
    db_path: str | Path,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    batch_size: int = 16,
) -> dict[str, Any]:
    """Generate embeddings for new or changed theses and rebuild the FTS5 index."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, title, abstract, keywords, subject, degree_program "
            "FROM theses WHERE deleted = 0 ORDER BY id"
        ).fetchall()
        existing = {
            int(r["thesis_id"]): (r["model_name"], r["text_hash"])
            for r in conn.execute("SELECT thesis_id, model_name, text_hash FROM embeddings").fetchall()
        }

    to_encode: list[tuple[int, str, str]] = []
    skipped_unchanged = 0
    skipped_empty = 0

    for row in rows:
        thesis_dict = dict(row)
        text = prepare_embedding_text(thesis_dict)
        if not text:
            skipped_empty += 1
            continue
        text_hash = compute_text_hash(text)
        tid = int(row["id"])
        prev = existing.get(tid)
        if prev == (model_name, text_hash):
            skipped_unchanged += 1
            continue
        to_encode.append((tid, text, text_hash))

    encoded_count = 0
    dimension = 0
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for start in range(0, len(to_encode), batch_size):
        chunk = to_encode[start : start + batch_size]
        texts = [item[1] for item in chunk]
        vectors = encode_passages(texts, model_name=model_name)
        dimension = int(vectors.shape[1]) if vectors.ndim == 2 and len(vectors) > 0 else dimension

        with get_connection(db_path) as conn:
            for (tid, _, text_hash), vec in zip(chunk, vectors):
                conn.execute(
                    """
                    INSERT INTO embeddings (thesis_id, model_name, dimension, embedding, text_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(thesis_id) DO UPDATE SET
                        model_name = excluded.model_name,
                        dimension = excluded.dimension,
                        embedding = excluded.embedding,
                        text_hash = excluded.text_hash,
                        created_at = excluded.created_at
                    """,
                    (tid, model_name, dimension, vec.astype(np.float32).tobytes(), text_hash, now_iso),
                )
            conn.commit()
        encoded_count += len(chunk)

    with get_connection(db_path) as conn:
        fts_count = rebuild_fts_index(conn)
        total_embeddings = int(conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0])

    return {
        "model_name": model_name,
        "total_active_theses": len(rows),
        "encoded_now": encoded_count,
        "skipped_unchanged": skipped_unchanged,
        "skipped_empty": skipped_empty,
        "total_embeddings": total_embeddings,
        "fts_indexed": fts_count,
    }
