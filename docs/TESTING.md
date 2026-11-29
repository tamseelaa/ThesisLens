# Testing Notes & Coverage

Test configuration: `pytest.ini` (`pythonpath = .`, `testpaths = tests`). Run with `.venv/bin/pytest -v`.

## Offline Fixtures (`tests/fixtures/`)
Real XML responses captured from `https://www.theseus.fi/server/oai/request`:
- `sample_identify.xml`
- `sample_formats.xml`
- `sample_sets_page1.xml`
- `sample_list_records_xoai.xml` & `sample_list_records_oai_dc.xml`
- `sample_get_record_xoai.xml` & `sample_get_record_oai_dc.xml`

## Current Test Suites (21 Passing Tests)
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

## Planned Test Suites (Next Milestones)
- `tests/test_grounding.py`: fabricated citations, insufficient evidence refusal, prompt-injection inside abstracts, Ollama/API failure handling.
