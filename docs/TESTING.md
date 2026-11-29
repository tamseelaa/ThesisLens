# Testing Notes & Coverage

Test configuration: `pytest.ini` (`pythonpath = .`, `testpaths = tests`). Run with `.venv/bin/pytest -v`.

## Offline Fixtures (`tests/fixtures/`)
Real XML responses captured from `https://www.theseus.fi/server/oai/request`:
- `sample_identify.xml`
- `sample_formats.xml`
- `sample_sets_page1.xml`
- `sample_list_records_xoai.xml` & `sample_list_records_oai_dc.xml`
- `sample_get_record_xoai.xml` & `sample_get_record_oai_dc.xml`

## Current Test Suites (32 Passing Tests)
1. **`tests/test_parser.py`**
   - Parses real `xoai` and `oai_dc` fixtures end-to-end.
   - Verifies missing abstract handling and multi-author preservation.
   - Verifies records missing a title are rejected.
   - Verifies deleted record flagging and duplicate `oai_id` upsert behavior in SQLite.
   - Verifies multilingual `fi=|sv=|en=` parsing and language-code normalization.
2. **`tests/test_oai_pmh.py`**
   - Verifies `OAIError` on malformed XML.
   - Verifies `noRecordsMatch` empty collection handling.
   - Verifies multi-page `resumptionToken` pagination with mocked OAI responses.
   - Verifies bounded retry failure when repository is unreachable.
3. **`tests/test_retrieval.py`**
   - Verifies `prepare_embedding_text()` skips empty fields and excludes personal author names.
   - Verifies empty dataset handling for retrieval and clustering, plus `ValueError` on empty queries.
   - Verifies Hybrid RAG ranking (`Dense + FTS5 + RRF`), Finnish queries, language filters, and year filters.
   - Verifies small-dataset PCA clustering fallback and Flask routes (`/`, `/api/health`, `/api/map`, `/api/search`, `/api/thesis/<id>`).
4. **`tests/test_gap_analysis.py`**
   - Verifies theme extraction, co-occurrence intersection detection, and `Strong`/`Weak`/`Insufficient` evidence labels.
   - Verifies direct `degree_program` metadata vs. `related (inferred)` programme separation.
   - Verifies `/analysis` and `POST /api/analyze` routes, plus withholding gap/theme noise on `Insufficient` queries.
5. **`tests/test_grounding.py`**
   - Verifies fabricated citations are rejected and valid `oai_id`s resolve to SQLite `source_url`s.
   - Verifies `Insufficient` evidence refuses without calling the LLM and `Weak` evidence qualifies conclusions.
   - Verifies prompt-injection text inside abstracts is treated as untrusted data.
   - Verifies JSON-repair retry, Ollama unavailability errors, explicit API consent enforcement, string-to-list coercion for objectives/limitations, and `/api/providers` + `/api/synthesize` routes.
6. **`tests/test_evaluation.py`**
   - Verifies empty evaluation state handling, refusal correctness, Precision@5, SQLite citation existence, JSON export, and `/evaluate` + `/api/evaluation` routes.
7. **`tests/test_api.py`**
   - Verifies all 3 UI pages (`/`, `/analysis`, `/evaluate`) render cleanly on an empty database and all 400/404/503 JSON errors hide Python tracebacks.
