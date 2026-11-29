"""CLI entrypoint to harvest Metropolia theses from Theseus OAI-PMH."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.ingestion import generate_quality_report, harvest_theses


def main() -> int:
    parser = argparse.ArgumentParser(description="Harvest Metropolia theses from Theseus.")
    parser.add_argument("--db", default="data/researchradar.db", help="SQLite database path.")
    parser.add_argument(
        "--endpoint",
        default="https://www.theseus.fi/server/oai/request",
        help="OAI-PMH endpoint URL.",
    )
    parser.add_argument("--prefix", default="xoai", help="Metadata prefix (e.g. xoai, oai_dc).")
    parser.add_argument("--set", dest="set_spec", default="com_11111_52070", help="OAI setSpec.")
    parser.add_argument("--max-records", type=int, default=300, help="Max records to harvest.")
    parser.add_argument("--from-date", default=None, help="OAI-PMH from datestamp (YYYY-MM-DD).")
    parser.add_argument("--until-date", default=None, help="OAI-PMH until datestamp (YYYY-MM-DD).")
    parser.add_argument("--target-per-lang", type=int, default=None, help="Target equal count per language (fin/eng).")
    parser.add_argument("--reset", action="store_true", help="Clear existing theses before harvesting.")
    args = parser.parse_args()

    summary = harvest_theses(
        db_path=args.db,
        endpoint=args.endpoint,
        metadata_prefix=args.prefix,
        set_spec=args.set_spec,
        max_records=args.max_records,
        from_date=args.from_date,
        until_date=args.until_date,
        reset_db=args.reset,
        target_per_lang=args.target_per_lang,
    )
    print("Harvest summary:")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    report = generate_quality_report(args.db)
    print("\nData quality report:")
    print(json.dumps(report, indent=2, ensure_ascii=False))

    report_path = Path("data/processed/data_quality_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    return 0 if summary["status"] in ("completed", "empty") else 1


if __name__ == "__main__":
    sys.exit(main())
