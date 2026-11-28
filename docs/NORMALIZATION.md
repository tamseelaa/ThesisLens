# Metadata Normalization Notes

Implemented in `app/services/normalizer.py`.

## Rules Applied to Every Record
1. **Required Fields & Quarantine:**
   - Records missing `oai_id` are rejected (`None`).
   - Active records missing `title` are rejected (`None`) and counted in `records_skipped`.
   - Records with OAI `header status="deleted"` are preserved with `deleted=1` so deletions propagate on re-harvest.
2. **Multilingual Pipe-Delimited Fields:**
   - Theseus encodes multilingual labels as `fi=...|sv=...|en=...|`.
   - `parse_multilingual_value()` extracts clean text, preferring `en` -> `fi` -> `sv` -> raw fallback.
3. **Language Code Standardization:**
   - Maps ISO-639-1 codes (`fi`, `en`, `sv`, `fr`) to ISO-639-2 (`fin`, `eng`, `swe`, `fra`) so filters and language audits remain consistent.
4. **Deduplication:**
   - `_dedupe_list()` removes case-insensitive duplicates across `authors`, `keywords`, `subjects`, `degree_programs`, and `departments` while preserving order.
5. **Date & URL Selection:**
   - `_extract_year_or_date()` prefers 4-digit issued years (`YYYY`) or `YYYY-MM-DD`.
   - `_pick_source_url()` prefers `https://www.theseus.fi/handle/...` over secondary item/UUID URLs.
6. **Raw Snapshot Retention:**
   - Full parsed JSON is stored in `metadata_json` so normalization bugs can be investigated without re-harvesting.
