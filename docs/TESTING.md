# Testing Notes & Coverage

Test configuration: `pytest.ini` (`pythonpath = .`, `testpaths = tests`). Run with `.venv/bin/pytest -v`.

## Offline Fixtures (`tests/fixtures/`)
Real XML responses captured from `https://www.theseus.fi/server/oai/request`:
- `sample_identify.xml`
- `sample_formats.xml`
- `sample_sets_page1.xml`
- `sample_list_records_xoai.xml` & `sample_list_records_oai_dc.xml`
- `sample_get_record_xoai.xml` & `sample_get_record_oai_dc.xml`

## Current Test Suites (Day 1)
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

## Planned Test Suites (Days 2–6)
- `tests/test_retrieval.py`: empty dataset, missing abstracts, Finnish/English queries, duplicate filtering.
- `tests/test_grounding.py`: fabricated citations, insufficient evidence refusal, prompt-injection inside abstracts, Ollama/API failure handling.
- `tests/test_api.py`: Flask endpoints, empty DB states, invalid inputs, error handling without tracebacks.
