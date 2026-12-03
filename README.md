# ThesisLens

**ThesisLens** helps Metropolia students, researchers, and RDI staff explore existing Metropolia theses, discover topic clusters, and identify underexplored research directions—backed by real metadata from [Theseus.fi](https://www.theseus.fi) and local-first AI.

---

## Why Metropolia Needs This

Metropolia publishes thousands of bachelor's and master's theses in Theseus.fi across engineering, health care, business, social services, and culture. Finding what students have already investigated, which degree programmes are involved, and where topic intersections are underrepresented currently requires manual searching across fragmented records. **ThesisLens** turns raw Theseus OAI-PMH metadata into a searchable, visual, citation-verified research intelligence workspace.

---

## What We Built

- **OAI-PMH Ingestion & Normalization Pipeline:** Harvests live `xoai` XML records from Theseus.fi (`com_11111_52070`), extracts multilingual titles, abstracts, subjects/YSO keywords, authors, publication dates, and canonical `theseus.fi/handle/...` URLs into SQLite + `FTS5`.
- **Hybrid RAG & 2D Topic Map (`/`, `/research`):** Combines `intfloat/multilingual-e5-small` (`384`-dim CPU embeddings) with SQLite `FTS5` BM25 via Reciprocal Rank Fusion (RRF), plus `KMeans` (`k=8`) + `UMAP` 2D interactive visualization and year/language/cluster filtering.
- **Research Gap & Programme Analysis (`/analysis`):**
  - Compact query + threshold toolbar (`Top-k`, `Min theme`, `Max overlap`).
  - Unified **Evidence Quality Strip** (`Strong` / `Weak` / `Insufficient`, Top-5 Similarity, Supporting Records, Year Spread, Completeness).
  - Deterministic theme frequency & underexplored co-occurrence intersection analysis.
  - Two-tier **Degree-Programme Finder** separating direct thesis metadata matches from inferred programme similarity matches.
  - **Grounded Research Proposal Brief** powered by local Ollama by default (with strict server-side `oai_id` citation validation, prompt-injection defense, and `Insufficient`-evidence refusal).
- **Reproducible Evaluation Dashboard (`/evaluate`):** 20-question pilot benchmark comparing an ungrounded Plain LLM baseline against Theseus-grounded RAG.

---

## Screenshots

### 1. Research Explorer (`/research`)
Hybrid semantic + FTS5 search across 2,119 Metropolia theses with an interactive 8-cluster 2D UMAP topic map and ranked results:

![Research Explorer — 2D UMAP Topic Map and Hybrid Search](docs/screenshots/01-research-explorer-map.png)

Cross-lingual retrieval (English query `"Artificial Intelligence"` matching Finnish theses) with year, language, and topic-cluster filters:

![Research Explorer — Cross-Lingual Filtered Search](docs/screenshots/02-research-explorer-filtered.png)

### 2. Research Gap & Programme Analysis (`/analysis`)
Compact query & threshold toolbar, unified **Evidence Level** strip (`Strong` / `Weak` / `Insufficient`), deterministic theme counts, and two-tier **Degree-Programme Finder** (direct metadata vs. inferred matches):

![Research Analysis — Evidence Quality, Themes, and Programme Finder](docs/screenshots/04-research-analysis-gap-and-programmes.png)

Local-first grounded AI proposal synthesis via Ollama (`qwen2.5:1.5b`) with server-side `oai_id` citation verification:

![Research Analysis — Grounded AI Proposal Brief](docs/screenshots/07-proposal-ai-grounded-result.png)

### 3. Evaluation Dashboard (`/evaluate`)
20-question pilot benchmark comparing Plain LLM (Baseline A) against Theseus-Grounded RAG (Experimental B):

![Evaluation Dashboard — Summary Metrics and Chart](docs/screenshots/08-evaluation-dashboard-summary.png)

> [!TIP]
> **Want to see more?** Expand the section below for guardrail states, live Ollama synthesis, and the full 20-question benchmark table.

<details>
<summary><h3>More Screenshots (Guardrails, Proposal Synthesis States, and Full 20-Question Table)</h3></summary>

- **Low-similarity filter guardrail (`/research`):**
  ![Low-Similarity Filter Guardrail](docs/screenshots/03-research-explorer-low-similarity-guard.png)
- **Deterministic proposal template before AI synthesis (`/analysis`):**
  ![Deterministic Proposal Template](docs/screenshots/05-proposal-template-deterministic.png)
- **Live local Ollama synthesis in progress (`/analysis`):**
  ![AI Synthesis In Progress](docs/screenshots/06-proposal-ai-synthesizing.png)
- **Question-level benchmark table (`Q01–Q13`):**
  ![Evaluation Table Part 1](docs/screenshots/09-evaluation-questions-part1.png)
- **Question-level benchmark table (`Q07–Q20`, including out-of-scope refusal checks):**
  ![Evaluation Table Part 2](docs/screenshots/10-evaluation-questions-part2.png)

</details>

---

## Architecture

```mermaid
flowchart LR
    A["Theseus OAI-PMH (xoai)"] --> B["oai_pmh + metadata_parser + normalizer"]
    B --> C["SQLite + FTS5 (theses, embeddings, thesis_clusters, programmes)"]
    C --> D["Hybrid RAG (multilingual-e5-small + FTS5 RRF)"]
    D --> E["KMeans + UMAP 2D Map (/research)"]
    D --> F["Deterministic Gap Engine + Programme Finder (/analysis)"]
    F --> G["Local Ollama / Explicit API + Citation Validator"]
    G --> H["20-Question Benchmark Dashboard (/evaluate)"]
```

---

## Getting Started

### Prerequisites
- **Python 3.9+**
- **Ollama** installed locally ([ollama.com](https://ollama.com)) for grounded AI proposal generation

### 1. Clone & install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. Harvest Theseus metadata & build embeddings
```bash
python scripts/harvest.py --from-date 2024-01-01 --until-date 2026-11-23 --target-per-lang 1059 --max-records 8000
python scripts/build_embeddings.py --clusters 8
```
> **Note:** On the very first run, `sentence-transformers` downloads `intfloat/multilingual-e5-small` (~470 MB) into `~/.cache/huggingface`. Subsequent runs load automatically from the local cache snapshot without requiring internet access.

### 3. Start Ollama & pull the default local model
In a terminal, ensure the Ollama daemon is running and pull `qwen2.5:1.5b`:
```bash
ollama serve
ollama pull qwen2.5:1.5b
```
*(You can also set `OLLAMA_MODEL` in `.env` or switch between any installed local Ollama models directly in the `/analysis` UI.)*

### 4. Start the Flask application
```bash
python run.py
```
Open **[http://127.0.0.1:5000](http://127.0.0.1:5000)** in your browser:
- `/research` — Research Explorer & 2D Topic Map
- `/analysis` — Research Gap, Programme Finder & Grounded Proposal Brief
- `/evaluate` — 20-Question Benchmark Results

### 5. Run automated tests
```bash
pytest -v
```

---

## AI & Retrieval Pipeline

1. **Embeddings:** `intfloat/multilingual-e5-small` (`384`-dim L2-normalized vectors on CPU, `passage: ` / `query: ` prefixes, SHA-256 `text_hash` caching).
2. **Hybrid RAG:** Fuses dense cosine similarity with built-in SQLite `FTS5` BM25 ranks via Reciprocal Rank Fusion (RRF), with a `BaseReranker` extension hook for future Stage-2 cross-encoder reranking.
3. **Clustering:** `KMeans` (`k=8`) in 384-dim space + `UMAP` 2D projection (`PCA` fallback for `<15` records) + cross-cluster TF-IDF labels.
4. **Grounding & Privacy:** Local `OllamaProvider` (`qwen2.5:1.5b`) is the default; `APIProvider` requires `explicit_api_consent=True` and never acts as a silent fallback. Thesis abstracts are treated as **untrusted data**, all cited `oai_id`s are validated server-side against SQLite, and `Insufficient` evidence triggers a refusal.

---

## Data Source & Known Limitations

- **Source:** Live Theseus OAI-PMH endpoint (`https://www.theseus.fi/server/oai/request`), `xoai` format, Metropolia community set `com_11111_52070`.
- **Indexed Sample:** `2,119` unique Metropolia theses (`1,059` Finnish `fin`, `1,059` English `eng`, `1` French `fra`; publication years `2008–2026`; `99.1%` abstracts, `97.9%` degree programmes, `100%` source URLs).
- **Important Limitations:**
  - OAI-PMH `from`/`until` filters by repository modification `datestamp`, not original publication year (`525` theses published in `2024–2026`, `1,594` older theses re-indexed in `2024–2026`).
  - The 50/50 `fin`/`eng` balance overweights English-taught programmes compared to the full archive (~84% Finnish).
  - `57.7%` of indexed records carry YSO/other keywords; theme counts reflect indexed metadata only and **never** prove global research novelty.

---

## Experimental Evaluation (20-Question Pilot Study)

Evaluated on 20 hand-written Metropolia questions (`benchmarks/questions.json`) using `ollama` (`qwen2.5:1.5b`, `temperature=0.0`):

| Metric | Plain LLM (Baseline A) | Theseus-Grounded RAG (Experimental B) |
| --- | --- | --- |
| **Citation Existence** | `0.0%` (`0` valid, `29` fabricated) | **`100.0%`** (`96` valid, `0` invalid) |
| **Precision@5** (`Q01–Q15`) | `n/a` | **`93.3%`** (`0.9333`) |
| **Refusal Correctness** | `17 / 20` (`85.0%`) | `15 / 20` (`75.0%`) |
| **Mean Latency** | `5.6 s` | `60.4 s` |

Reproduce with:
```bash
python scripts/run_evaluation.py --model qwen2.5:1.5b
```
Results are exported to `benchmarks/results/` (`benchmark_questions.json`, `baseline_results.json`, `rag_results.json`, `evaluation_summary.json`).

---

## Troubleshooting

| Issue | Cause & Fix |
| --- | --- |
| **Empty search results or empty 2D map** | The SQLite database (`data/thesislens.db`) has not been populated yet. Run `scripts/harvest.py` followed by `scripts/build_embeddings.py`. |
| **"Ollama unavailable" or no models listed** | Ensure the Ollama daemon is running (`ollama serve`) on `http://localhost:11434` and at least one model is pulled (`ollama pull qwen2.5:1.5b`). |
| **Slow proposal generation (~40–60s)** | Local LLM inference on CPU (`qwen2.5:1.5b`) typically takes 40–60 seconds (`timeout=150s` is configured). Larger models (e.g., `qwen2.5:3b`) will take longer on CPU. |
| **HuggingFace connection / DNS error on startup** | `get_embedding_model()` loads from the local HuggingFace cache snapshot automatically once downloaded. If running for the first time, ensure internet access so `intfloat/multilingual-e5-small` can download once. |
| **`numpy` / `torch` import errors on macOS** | `torch==2.2.2` on macOS x86_64 requires `numpy<2.0.0` (pinned in `requirements.txt`). Reinstall inside `.venv` with `pip install "numpy>=1.24.0,<2.0.0"`. |
| **Port 5000 already in use (macOS)** | macOS AirPlay Receiver uses port 5000 by default. Either disable AirPlay Receiver in *System Settings → General → AirDrop & Handoff* or run `flask --app run.py run --port 5001`. |
| **External API option disabled** | External API calls are disabled by default for privacy. Set `API_ENABLED=true` and `API_KEY=...` in `.env`, then check the explicit consent box in the `/analysis` UI. |

---

## Documentation

Detailed technical notes in [`docs/`](docs/):
- [`docs/PRODUCT_VISION.md`](docs/PRODUCT_VISION.md)
- [`docs/FINAL_DELIVERY.md`](docs/FINAL_DELIVERY.md)
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`docs/THESEUS_API.md`](docs/THESEUS_API.md)
- [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md)
- [`docs/NORMALIZATION.md`](docs/NORMALIZATION.md)
- [`docs/TESTING.md`](docs/TESTING.md)
