# SQLite Database Schema & Operations

Database file: `data/researchradar.db` (configured via `DATABASE_PATH`).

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

## Planned Tables (Phase 2-5)
- `embeddings`: `thesis_id`, `model_name`, `embedding` (BLOB), `text_hash`, `created_at`
- `programmes`: curated ~10 official Metropolia programmes for inferred matching
- `benchmark_results`: evaluation outputs for baseline vs. grounded RAG
