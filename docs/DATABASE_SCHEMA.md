# SQLite Database Schema & Operations

Database file: `data/thesislens.db` (configured via `DATABASE_PATH`).

## Current Tables (Phase 1)

### `theses`
Stores normalized Metropolia thesis metadata.
- `id` (`INTEGER PRIMARY KEY AUTOINCREMENT`)
- `oai_id` (`TEXT UNIQUE NOT NULL`) — deduplication key (e.g., `oai:theseus.fi:11111/301063`)
- `title` (`TEXT NOT NULL`)
- `abstract` (`TEXT NOT NULL`)
- `author` (`TEXT NOT NULL`) — `; `-separated authors
- `publication_date` (`TEXT NOT NULL`) — `YYYY` or `YYYY-MM-DD`
- `keywords` (`TEXT NOT NULL`) — JSON array string of normalized keywords
- `subject` (`TEXT NOT NULL`) — JSON array string of disciplines/specializations
- `degree_program` (`TEXT NOT NULL`)
- `department` (`TEXT NOT NULL`)
- `language` (`TEXT NOT NULL`) — normalized ISO-639-2 code (`fin`, `eng`, `swe`, etc.)
- `source_url` (`TEXT NOT NULL`) — canonical `https://www.theseus.fi/handle/...` link
- `metadata_json` (`TEXT NOT NULL`) — full parsed snapshot for auditability
- `deleted` (`INTEGER NOT NULL DEFAULT 0`) — `1` if OAI header `status="deleted"`
- `updated_at` (`TEXT NOT NULL`) — UTC ISO-8601 timestamp

**Upsert Strategy:** `INSERT INTO theses (...) VALUES (...) ON CONFLICT(oai_id) DO UPDATE SET ...` inside per-batch transactions. Duplicate `oai_id`s never create duplicate rows.

### `harvest_runs`
Audit log of every ingestion run:
- `id`, `started_at`, `finished_at`, `endpoint`, `metadata_prefix`, `set_spec`
- `records_fetched`, `records_saved`, `records_skipped`, `records_deleted`, `failed_batches`
- `status` (`running`, `completed`, `partial`, `empty`, `failed`), `error_message`

### `embeddings`
Stores cached semantic vectors so unchanged records are never re-encoded:
- `thesis_id` (`INTEGER PRIMARY KEY`, FK -> `theses.id`)
- `model_name` (`TEXT NOT NULL`, e.g., `intfloat/multilingual-e5-small`)
- `dimension` (`INTEGER NOT NULL`, `384`)
- `embedding` (`BLOB NOT NULL`, float32 bytes)
- `text_hash` (`TEXT NOT NULL`, SHA-256 of prepared passage text)
- `created_at` (`TEXT NOT NULL`)

### `thesis_clusters`
Stores KMeans cluster assignments and 2D projection coordinates:
- `thesis_id` (`INTEGER PRIMARY KEY`, FK -> `theses.id`)
- `cluster_id` (`INTEGER NOT NULL`)
- `cluster_label` (`TEXT NOT NULL`, generated via cross-cluster TF-IDF)
- `x`, `y` (`REAL NOT NULL`, UMAP or PCA 2D coordinates)
- `method` (`TEXT NOT NULL`, `'umap'`, `'pca'`, or `'single'`)
- `updated_at` (`TEXT NOT NULL`)

### `theses_fts`
Virtual `FTS5` table (`unicode61` tokenizer) indexing `title`, `abstract`, `keywords`, `subject`, and `degree_program` for fast BM25 lexical matching in Hybrid RAG.

### `programmes`
Stores 10 curated official Metropolia degree programmes used for `related (inferred)` semantic matching:
- `id`, `code` (`UNIQUE`), `name`, `school`, `level`, `description`, `keywords` (JSON array), `source_url`, `last_verified`

### `benchmark_results`
Stores per-question evaluation runs for Baseline A (Plain LLM) vs. Experimental B (Grounded RAG):
- `id`, `run_id`, `question_id`, `category`, `method`, `question`, `expected_behavior`, `status`, `answer_text`, `cited_ids_json`, `valid_citations`, `invalid_citations`, `citation_existence_rate`, `precision_at_5`, `refusal_correct`, `latency_ms`, `provider`, `model`, `created_at`
