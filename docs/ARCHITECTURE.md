# ThesisLens — Architectural Notes

## System Layers
```text
Frontend:     Jinja2 templates + Vanilla JS + Plotly.js
API / Web:    Flask routes (thin controllers; no business logic in routes)
Services:     oai_pmh -> metadata_parser -> normalizer -> ingestion
              embeddings -> retrieval -> clustering
              gap_analysis -> programmes -> grounding -> llm_provider -> evaluation
Storage:      SQLite (data/researchradar.db)
Local AI:     Sentence Transformers (multilingual) + Ollama (http://localhost:11434)
```

## Module Responsibilities (Day 1 Implemented)
- `app/services/oai_pmh.py`: HTTP client with bounded retries, rate-limit backoff (`429`/`5xx`), and XXE-safe `lxml` XML envelope parsing.
- `app/services/metadata_parser.py`: Extracts structured fields from `xoai` XML (with `oai_dc` fallback) without performing HTTP or DB calls.
- `app/services/normalizer.py`: Standardizes multilingual `fi=|sv=|en=` strings, language codes, dates, canonical URLs, and deduplicated keyword/subject lists.
- `app/models/database.py`: Manages SQLite connections, schema initialization (`theses`, `harvest_runs`), and transactional `ON CONFLICT(oai_id) DO UPDATE` upserts.
- `app/services/ingestion.py`: Orchestrates `resumptionToken` pagination, `from`/`until` date bounds, per-batch commits, and data-quality reporting.

## Key Engineering Rules
- Separate HTTP, XML parsing, normalization, and database writes into distinct functions.
- Never allow an LLM to generate or resolve source URLs—all citations are validated server-side against retrieved `oai_id`s.
- Treat retrieved thesis abstracts as untrusted data in all prompts, never as instructions.
