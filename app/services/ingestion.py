"""Paginated OAI-PMH harvesting and data-quality reporting."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.models.database import (
    create_harvest_run,
    finish_harvest_run,
    get_connection,
    init_db,
    save_thesis,
)
from app.services.metadata_parser import parse_record
from app.services.normalizer import normalize_record
from app.services.oai_pmh import OAIError, fetch_oai_response, parse_oai_envelope


def harvest_theses(
    db_path: str | Path,
    endpoint: str = "https://www.theseus.fi/server/oai/request",
    metadata_prefix: str = "xoai",
    set_spec: str = "com_11111_52070",
    max_records: Optional[int] = 300,
    raw_dir: Optional[str | Path] = "data/raw",
    from_date: Optional[str] = None,
    until_date: Optional[str] = None,
    reset_db: bool = False,
    target_per_lang: Optional[int] = None,
) -> dict[str, Any]:
    """Harvest thesis records from OAI-PMH into SQLite with pagination and resume safety."""
    init_db(db_path)
    lang_counts: dict[str, int] = {"fin": 0, "eng": 0}
    existing_oai_ids: set[str] = set()
    if reset_db:
        with get_connection(db_path) as conn:
            conn.execute("DELETE FROM theses")
            conn.execute("DELETE FROM harvest_runs")
            conn.commit()
    elif target_per_lang is not None:
        with get_connection(db_path) as conn:
            for r in conn.execute(
                "SELECT oai_id, language FROM theses WHERE deleted = 0"
            ).fetchall():
                existing_oai_ids.add(r["oai_id"])
                if r["language"] in lang_counts:
                    lang_counts[r["language"]] += 1

    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with get_connection(db_path) as conn:
        run_id = create_harvest_run(conn, started_at, endpoint, metadata_prefix, set_spec)

    params: dict[str, str] = {"verb": "ListRecords", "metadataPrefix": metadata_prefix}
    if set_spec:
        params["set"] = set_spec
    if from_date:
        params["from"] = from_date
    if until_date:
        params["until"] = until_date

    records_fetched = 0
    records_saved = 0
    records_skipped = 0
    records_deleted = 0
    failed_batches = 0
    page = 1
    status = "completed"
    error_message = ""

    raw_path = Path(raw_dir) if raw_dir else None
    if raw_path:
        raw_path.mkdir(parents=True, exist_ok=True)

    try:
        while True:
            raw_bytes = fetch_oai_response(endpoint, params)
            if raw_path:
                (raw_path / f"batch_{run_id}_page_{page}.xml").write_bytes(raw_bytes)

            xml_records, token, oai_err = parse_oai_envelope(raw_bytes)
            if oai_err:
                code, msg = oai_err
                if code == "noRecordsMatch" and page == 1:
                    status = "empty"
                    error_message = msg
                    break
                raise OAIError(code, msg)

            batch_to_save: list[dict[str, Any]] = []
            for xml_rec in xml_records:
                if max_records is not None and records_fetched >= max_records:
                    break
                records_fetched += 1
                try:
                    parsed = parse_record(xml_rec)
                    normalized = normalize_record(parsed)
                except Exception:
                    records_skipped += 1
                    continue

                if normalized is None:
                    records_skipped += 1
                    continue

                if target_per_lang is not None and not normalized["deleted"]:
                    if normalized["oai_id"] in existing_oai_ids:
                        continue
                    lang = normalized["language"]
                    if lang not in lang_counts or lang_counts[lang] >= target_per_lang:
                        continue
                    lang_counts[lang] += 1
                    existing_oai_ids.add(normalized["oai_id"])

                if normalized["deleted"]:
                    records_deleted += 1
                batch_to_save.append(normalized)

            if batch_to_save:
                with get_connection(db_path) as conn:
                    for item in batch_to_save:
                        save_thesis(conn, item)
                    conn.commit()
                records_saved += len(batch_to_save)

            if target_per_lang is not None and all(v >= target_per_lang for v in lang_counts.values()):
                break
            if max_records is not None and records_fetched >= max_records:
                break
            if not token:
                break

            params = {"verb": "ListRecords", "resumptionToken": token}
            page += 1
    except Exception as exc:
        failed_batches += 1
        status = "partial" if records_saved > 0 else "failed"
        error_message = str(exc)

    finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with get_connection(db_path) as conn:
        finish_harvest_run(
            conn=conn,
            run_id=run_id,
            finished_at=finished_at,
            records_fetched=records_fetched,
            records_saved=records_saved,
            records_skipped=records_skipped,
            records_deleted=records_deleted,
            failed_batches=failed_batches,
            status=status,
            error_message=error_message,
        )

    return {
        "run_id": run_id,
        "status": status,
        "pages": page,
        "records_fetched": records_fetched,
        "records_saved": records_saved,
        "records_skipped": records_skipped,
        "records_deleted": records_deleted,
        "failed_batches": failed_batches,
        "error_message": error_message,
    }


def generate_quality_report(db_path: str | Path) -> dict[str, Any]:
    """Compute a data-quality summary over active thesis records in SQLite."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT title, abstract, keywords, subject, degree_program, language, publication_date, source_url "
            "FROM theses WHERE deleted = 0"
        ).fetchall()

    total = len(rows)
    if total == 0:
        return {"total_active": 0}

    with_abstract = sum(1 for r in rows if r["abstract"].strip())
    with_degree = sum(1 for r in rows if r["degree_program"].strip())
    with_url = sum(1 for r in rows if r["source_url"].strip())
    with_date = sum(1 for r in rows if r["publication_date"].strip())
    with_keywords = sum(1 for r in rows if json.loads(r["keywords"] or "[]"))

    langs = Counter((r["language"] or "unknown") for r in rows)
    years = sorted(r["publication_date"][:4] for r in rows if len(r["publication_date"]) >= 4)

    return {
        "total_active": total,
        "pct_with_abstract": round(100.0 * with_abstract / total, 1),
        "pct_with_keywords": round(100.0 * with_keywords / total, 1),
        "pct_with_degree_program": round(100.0 * with_degree / total, 1),
        "pct_with_source_url": round(100.0 * with_url / total, 1),
        "pct_with_date": round(100.0 * with_date / total, 1),
        "languages": dict(langs.most_common()),
        "year_range": [years[0], years[-1]] if years else [],
    }
