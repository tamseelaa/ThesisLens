"""SQLite database connection, schema initialization, and thesis upserts."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Optional

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS theses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    oai_id TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    abstract TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    publication_date TEXT NOT NULL DEFAULT '',
    keywords TEXT NOT NULL DEFAULT '[]',
    subject TEXT NOT NULL DEFAULT '[]',
    degree_program TEXT NOT NULL DEFAULT '',
    department TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    deleted INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS harvest_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    endpoint TEXT NOT NULL,
    metadata_prefix TEXT NOT NULL,
    set_spec TEXT NOT NULL,
    records_fetched INTEGER NOT NULL DEFAULT 0,
    records_saved INTEGER NOT NULL DEFAULT 0,
    records_skipped INTEGER NOT NULL DEFAULT 0,
    records_deleted INTEGER NOT NULL DEFAULT 0,
    failed_batches INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'running',
    error_message TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS embeddings (
    thesis_id INTEGER PRIMARY KEY,
    model_name TEXT NOT NULL,
    dimension INTEGER NOT NULL,
    embedding BLOB NOT NULL,
    text_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (thesis_id) REFERENCES theses(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS thesis_clusters (
    thesis_id INTEGER PRIMARY KEY,
    cluster_id INTEGER NOT NULL,
    cluster_label TEXT NOT NULL DEFAULT '',
    x REAL NOT NULL,
    y REAL NOT NULL,
    method TEXT NOT NULL DEFAULT 'umap',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (thesis_id) REFERENCES theses(id) ON DELETE CASCADE
);

CREATE VIRTUAL TABLE IF NOT EXISTS theses_fts USING fts5(
    thesis_id UNINDEXED,
    title,
    abstract,
    keywords,
    subject,
    degree_program,
    tokenize='unicode61'
);

CREATE TABLE IF NOT EXISTS programmes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    school TEXT NOT NULL,
    level TEXT NOT NULL,
    description TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '[]',
    source_url TEXT NOT NULL,
    last_verified TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS benchmark_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    category TEXT NOT NULL,
    method TEXT NOT NULL,
    question TEXT NOT NULL,
    expected_behavior TEXT NOT NULL,
    status TEXT NOT NULL,
    answer_text TEXT NOT NULL DEFAULT '',
    cited_ids_json TEXT NOT NULL DEFAULT '[]',
    valid_citations INTEGER NOT NULL DEFAULT 0,
    invalid_citations INTEGER NOT NULL DEFAULT 0,
    citation_existence_rate REAL,
    precision_at_5 REAL,
    refusal_correct INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def rebuild_fts_index(conn: sqlite3.Connection) -> int:
    """Rebuild the FTS5 lexical search index from active thesis records."""
    conn.execute("DELETE FROM theses_fts")
    conn.execute(
        """
        INSERT INTO theses_fts (thesis_id, title, abstract, keywords, subject, degree_program)
        SELECT id, title, abstract, keywords, subject, degree_program
        FROM theses
        WHERE deleted = 0
        """
    )
    conn.commit()
    return int(conn.execute("SELECT COUNT(*) FROM theses_fts").fetchone()[0])


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with row_factory and foreign keys enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | Path) -> None:
    """Initialize database tables if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)


def save_thesis(conn: sqlite3.Connection, thesis: dict[str, Any]) -> None:
    """Insert or update a normalized thesis record keyed on oai_id."""
    conn.execute(
        """
        INSERT INTO theses (
            oai_id, title, abstract, author, publication_date,
            keywords, subject, degree_program, department,
            language, source_url, metadata_json, deleted, updated_at
        ) VALUES (
            :oai_id, :title, :abstract, :author, :publication_date,
            :keywords, :subject, :degree_program, :department,
            :language, :source_url, :metadata_json, :deleted, :updated_at
        )
        ON CONFLICT(oai_id) DO UPDATE SET
            title = excluded.title,
            abstract = excluded.abstract,
            author = excluded.author,
            publication_date = excluded.publication_date,
            keywords = excluded.keywords,
            subject = excluded.subject,
            degree_program = excluded.degree_program,
            department = excluded.department,
            language = excluded.language,
            source_url = excluded.source_url,
            metadata_json = excluded.metadata_json,
            deleted = excluded.deleted,
            updated_at = excluded.updated_at
        """,
        thesis,
    )


def create_harvest_run(
    conn: sqlite3.Connection,
    started_at: str,
    endpoint: str,
    metadata_prefix: str,
    set_spec: str,
) -> int:
    """Insert a new harvest_runs row and return its ID."""
    cur = conn.execute(
        """
        INSERT INTO harvest_runs (started_at, endpoint, metadata_prefix, set_spec, status)
        VALUES (?, ?, ?, ?, 'running')
        """,
        (started_at, endpoint, metadata_prefix, set_spec),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_harvest_run(
    conn: sqlite3.Connection,
    run_id: int,
    finished_at: str,
    records_fetched: int,
    records_saved: int,
    records_skipped: int,
    records_deleted: int,
    failed_batches: int,
    status: str,
    error_message: str = "",
) -> None:
    """Update a harvest_runs row with final counts and status."""
    conn.execute(
        """
        UPDATE harvest_runs
        SET finished_at = ?,
            records_fetched = ?,
            records_saved = ?,
            records_skipped = ?,
            records_deleted = ?,
            failed_batches = ?,
            status = ?,
            error_message = ?
        WHERE id = ?
        """,
        (
            finished_at,
            records_fetched,
            records_saved,
            records_skipped,
            records_deleted,
            failed_batches,
            status,
            error_message,
            run_id,
        ),
    )
    conn.commit()
