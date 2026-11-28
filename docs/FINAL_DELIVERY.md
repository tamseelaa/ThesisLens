# ThesisLens — Final Delivery Specification

## Target Application (3 Pages)
1. **Research Explorer (`/`)**
   - Top status strip: total indexed theses, cluster count, last harvest timestamp, embedding model, active LLM provider.
   - Semantic query box + year/language filters.
   - Interactive 2D Plotly cluster map (UMAP + KMeans) with clickable thesis points.
   - Related thesis cards linking directly to canonical Theseus records.
2. **Research Analysis (`/research`)**
   - Research question input.
   - Deterministic theme counts and underexplored topic intersections.
   - Side-by-side evidence quality indicators (mean similarity, supporting record count, year spread, metadata completeness) + calibrated `Strong` / `Weak` / `Insufficient` label.
   - Degree-programme finder (direct `degree_program` metadata first; curated inferred matches clearly labelled `related (inferred)`).
   - Evidence-grounded AI proposal with server-side validated citations.
3. **Evaluation (`/evaluate`)**
   - 20 hand-written benchmark questions across 4 categories.
   - Plain LLM baseline vs. Theseus-grounded RAG comparison.
   - Metrics: Precision@5, citation existence, citation support, unsupported claim rate, refusal correctness, response time.
   - Reproducible JSON exports.

## Delivery Priorities
- **P0 (Must Work):** Real Theseus ingestion, normalization, semantic search, 2D topic map, deterministic gap analysis, server-side citations.
- **P1 (Important):** Degree-programme matching, Ollama local inference, low-evidence refusal, `/evaluate` dashboard.
- **P2 (Optional / Stretch):** RDI project snapshot, explicit external API provider.

## Submission Checklist
- Automated `pytest` suite passing across ingestion, retrieval, grounding, and API routes.
- Screenshots of all core views in `screenshots/`.
- Complete `README.md` with setup, architecture, experimental results, and known limitations.
- Clean-clone installation test before submission.
