# ThesisLens

**ThesisLens** helps Metropolia students, researchers, and RDI staff explore existing Metropolia theses, discover topic clusters, and spot underexplored research directions—backed by real metadata from [Theseus.fi](https://www.theseus.fi) and local-first AI.

---

## Why University Needs This
Metropolia publishes thousands of bachelor's and master's theses in Theseus.fi across engineering, health care, business, social services, and culture. Finding what Metropolia students has already investigated, which degree programmes are involved, and where topic intersections are underrepresented currently requires manual searching across fragmented records. **ThesisLens** turns raw Theseus metadata into a searchable, visual, citation-verified research intelligence workspace.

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

### Three Core Pages
1. **Research Explorer (`/`, `/research`):** Data freshness strip, Hybrid RAG search with year/language/cluster filters, interactive 2D UMAP topic map (SVG Plotly), and thesis detail modal with canonical `theseus.fi/handle/...` links.
2. **Research Analysis (`/analysis`):** Deterministic keyword/subject theme counts, underexplored topic intersections with visible thresholds, side-by-side evidence quality indicators (`Strong` / `Weak` / `Insufficient`), two-tier Degree-Programme Finder (direct metadata vs. `related (inferred)`), and grounded AI Proposal Brief (`Ollama` default or explicit opt-in API).
3. **Evaluation (`/evaluate`):** Reproducible 20-question pilot study comparing an ungrounded Plain LLM baseline against Theseus-grounded RAG.

---

## Data Source & Known Limitations
- **Source:** Live Theseus OAI-PMH endpoint (`https://www.theseus.fi/server/oai/request`), `xoai` format, Metropolia community set `com_11111_52070`.
- **Indexed Sample:** `2,119` unique Metropolia theses (`1,059` Finnish `fin`, `1,059` English `eng`, `1` French `fra`; publication years `2008–2026`; `99.1%` abstracts, `97.9%` degree programmes, `100%` source URLs).
- **Important Limitations:**
  - OAI-PMH `from`/`until` filters by repository modification `datestamp`, not original publication year (`525` theses published in `2024–2026`, `1,594` older theses re-indexed in `2024–2026`).
  - The 50/50 `fin`/`eng` balance overweights English-taught programmes compared to the full archive (~84% Finnish).
  - `57.7%` of indexed records carry YSO/other keywords; theme counts reflect indexed metadata only and **never** prove global research novelty.

---

## AI & Retrieval Pipeline
1. **Embeddings:** `intfloat/multilingual-e5-small` (`384`-dim L2-normalized vectors on CPU, `passage: ` / `query: ` prefixes, SHA-256 `text_hash` caching).
2. **Hybrid RAG:** Fuses dense cosine similarity with built-in SQLite `FTS5` BM25 ranks via Reciprocal Rank Fusion (RRF), with a `BaseReranker` extension hook for future Stage-2 cross-encoder reranking.
3. **Clustering:** `KMeans` (`k=8`) in 384-dim space + `UMAP` 2D projection (`PCA` fallback for `<15` records) + cross-cluster TF-IDF labels.
4. **Grounding & Privacy:** Local `OllamaProvider` (`qwen2.5:1.5b`) is the default; `APIProvider` requires `explicit_api_consent=True` and never acts as a silent fallback. Thesis abstracts are treated as **untrusted data**, all cited `oai_id`s are validated server-side against SQLite, and `Insufficient` evidence triggers a refusal.

---

## Setup & Usage

### 1. Install dependencies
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

### 3. Start Ollama (local LLM)
```bash
ollama pull qwen2.5:1.5b
```
Ensure Ollama is running at `http://localhost:11434`.

### 4. Run the Flask app
```bash
python run.py
```
Open `http://127.0.0.1:5000` in your browser.

### 5. Run automated tests
```bash
pytest -v
```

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

## Documentation
Detailed technical notes in [`docs/`](docs/):
- [`docs/PRODUCT_VISION.md`](docs/PRODUCT_VISION.md)
- [`docs/FINAL_DELIVERY.md`](docs/FINAL_DELIVERY.md)
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`docs/THESEUS_API.md`](docs/THESEUS_API.md)
- [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md)
- [`docs/NORMALIZATION.md`](docs/NORMALIZATION.md)
- [`docs/TESTING.md`](docs/TESTING.md)
