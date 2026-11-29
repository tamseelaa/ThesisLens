# ThesisLens — Architectural Notes

## System Layers
```text
Frontend:     Jinja2 templates + Vanilla JS + Plotly.js
API / Web:    Flask routes (thin controllers; no business logic in routes)
Services:     oai_pmh -> metadata_parser -> normalizer -> ingestion
              embeddings -> retrieval -> clustering
              gap_analysis -> programmes -> grounding -> llm_provider -> evaluation
Storage:      SQLite (data/thesislens.db)
Local AI:     Sentence Transformers (multilingual) + Ollama (http://localhost:11434)
```

## Module Responsibilities

### Ingestion & Storage
- `app/services/oai_pmh.py`: HTTP client with bounded retries, rate-limit backoff (`429`/`5xx`), and XXE-safe `lxml` XML envelope parsing.
- `app/services/metadata_parser.py`: Extracts structured fields from `xoai` XML (with `oai_dc` fallback) without performing HTTP or DB calls.
- `app/services/normalizer.py`: Standardizes multilingual `fi=|sv=|en=` strings, language codes, dates, canonical URLs, and deduplicated keyword/subject lists.
- `app/models/database.py`: Manages SQLite connections, schema initialization (`theses`, `harvest_runs`, `embeddings`, `thesis_clusters`, `theses_fts`), and transactional `ON CONFLICT` upserts.
- `app/services/ingestion.py`: Orchestrates `resumptionToken` pagination, `from`/`until` date bounds, balanced `--target-per-lang` harvesting, per-batch commits, and data-quality reporting.

### Semantic Search, Clustering & Explorer UI
- `app/services/embeddings.py`: Prepares normalized `Title + Abstract + Keywords + Subject + Programme` text (excluding personal author fields), caches SHA-256 `text_hash`, and encodes `384`-dim L2-normalized vectors on CPU with `intfloat/multilingual-e5-small`.
- `app/services/retrieval.py`: Metadata-filtered Hybrid RAG combining dense cosine similarity with SQLite `FTS5` BM25 ranks via Reciprocal Rank Fusion (RRF), plus a `BaseReranker` extension hook for future Stage-2 cross-encoder reranking.
- `app/services/clustering.py`: Runs `KMeans` (`k=8`) in 384-dim space, `UMAP` 2D projection (with `PCA` fallback for `<15` records), cross-cluster TF-IDF label generation, and Finnish/English language-separation auditing.
- `app/routes/main.py` & `app/routes/api.py`: Thin Flask controllers serving `/`, `/research`, `/api/health`, `/api/map`, `/api/search`, and `/api/thesis/<id>`.
- `app/templates/` & `app/static/`: Linear/Notion/ResearchRabbit-inspired Explorer UI with SVG Plotly scatter map (`scatter`), Topic Constellation brand icon, skeleton loading, and thesis detail modal.

### Research Gap Analysis, Programme Finder & Grounded AI
- `app/services/gap_analysis.py`: Deterministic theme extraction (excluding degree-programme/meta-tag noise), pair co-occurrence intersection detection, side-by-side evidence indicators (`Strong`/`Weak`/`Insufficient`), noise withholding on `Insufficient`, and 9-section Proposal Brief skeleton.
- `app/services/programmes.py`: Two-tier Degree-Programme Finder separating direct `degree_program` thesis metadata from curated `related (inferred)` semantic matches (`>= 0.80` similarity).
- `app/services/llm_provider.py`: `LLMProvider` abstraction (`OllamaProvider` default, `APIProvider` requiring explicit consent, dynamic model discovery via `/api/tags`).
- `app/services/grounding.py`: Evidence-packet builder, strict grounding + prompt-injection defense, JSON retry, server-side citation validation (`oai_id` -> SQLite `source_url`), verbatim-title guard, and `Insufficient`/`Weak` refusal & qualification.
- `app/routes/research.py`: Serves `/analysis`, `POST /api/analyze`, `GET /api/providers`, and `POST /api/synthesize` with `analysis.html` and `analysis.js`.

### Evaluation Benchmark & Dashboard
- `app/services/evaluation.py` & `scripts/run_evaluation.py`: Executes 20 hand-written benchmark questions (`benchmarks/questions.json`) comparing Plain LLM (Baseline A) vs. Theseus-grounded RAG (Experimental B), measuring Precision@5, citation existence, refusal correctness, and latency, and exporting reproducible JSONs to `benchmarks/results/`.
- `app/routes/evaluation.py`: Serves `/evaluate` and `GET /api/evaluation` with `evaluate.html` and `evaluate.js`.

## Key Engineering Rules
- Separate HTTP, XML parsing, normalization, and database writes into distinct functions.
- Never allow an LLM to generate or resolve source URLs—all citations are validated server-side against retrieved `oai_id`s.
- Treat retrieved thesis abstracts as untrusted data in all prompts, never as instructions.
