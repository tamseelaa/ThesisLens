"""Inspect live Theseus OAI-PMH endpoints, formats, sets, and sample records."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Optional

import requests
from lxml import etree

CANDIDATE_ENDPOINTS = [
    "https://www.theseus.fi/server/oai/request",
    "https://www.theseus.fi/oai/request",
    "http://publications.theseus.fi/oai/request",
]

OAI_NS = {"oai": "http://www.openarchives.org/OAI/2.0/"}
FIXTURES_DIR = Path("tests/fixtures")
AUDIT_PATH = Path("data/processed/source_audit.json")

SAFE_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, recover=False)


def fetch_xml(endpoint: str, params: dict[str, str], timeout: int = 20) -> tuple[int, bytes]:
    """Perform an OAI-PMH GET request and return status code and raw bytes."""
    resp = requests.get(endpoint, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp.status_code, resp.content


def parse_xml(raw_bytes: bytes) -> etree._Element:
    """Parse XML bytes safely without external entity resolution."""
    return etree.fromstring(raw_bytes, parser=SAFE_PARSER)


def save_fixture(name: str, raw_bytes: bytes) -> None:
    """Save raw XML response to tests/fixtures for offline unit tests."""
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURES_DIR / name).write_bytes(raw_bytes)


def find_working_endpoint() -> Optional[str]:
    """Test candidate endpoints with verb=Identify and return the first working URL."""
    for url in CANDIDATE_ENDPOINTS:
        print(f"Testing endpoint: {url}")
        try:
            _, content = fetch_xml(url, {"verb": "Identify"}, timeout=15)
            root = parse_xml(content)
            repo_name = root.findtext(".//oai:Identify/oai:repositoryName", namespaces=OAI_NS)
            if repo_name:
                print(f"  -> SUCCESS: repositoryName = {repo_name}")
                save_fixture("sample_identify.xml", content)
                return url
            print("  -> Responded with XML, but no repositoryName found.")
        except Exception as exc:
            print(f"  -> FAILED: {exc}")
    return None


def inspect_formats(endpoint: str) -> list[str]:
    """List supported metadata prefixes."""
    _, content = fetch_xml(endpoint, {"verb": "ListMetadataFormats"})
    save_fixture("sample_formats.xml", content)
    root = parse_xml(content)
    prefixes = [
        el.text.strip()
        for el in root.findall(".//oai:metadataFormat/oai:metadataPrefix", namespaces=OAI_NS)
        if el.text
    ]
    print(f"Supported metadata formats ({len(prefixes)}): {prefixes}")
    return prefixes


def inspect_sets(endpoint: str, keyword: str = "metropolia") -> list[dict[str, str]]:
    """List sets and filter for those matching the given keyword."""
    matches: list[dict[str, str]] = []
    params: dict[str, str] = {"verb": "ListSets"}
    page = 1
    total_sets = 0

    while True:
        _, content = fetch_xml(endpoint, params)
        if page == 1:
            save_fixture("sample_sets_page1.xml", content)
        root = parse_xml(content)
        sets = root.findall(".//oai:ListSets/oai:set", namespaces=OAI_NS)
        total_sets += len(sets)

        for s in sets:
            spec = s.findtext("oai:setSpec", default="", namespaces=OAI_NS).strip()
            name = s.findtext("oai:setName", default="", namespaces=OAI_NS).strip()
            if keyword.lower() in spec.lower() or keyword.lower() in name.lower():
                matches.append({"setSpec": spec, "setName": name})

        token_el = root.find(".//oai:ListSets/oai:resumptionToken", namespaces=OAI_NS)
        token = token_el.text.strip() if token_el is not None and token_el.text else ""
        if not token:
            break
        params = {"verb": "ListSets", "resumptionToken": token}
        page += 1
        if page > 20:
            print("  -> Stopping ListSets pagination after 20 pages.")
            break

    print(f"Scanned {total_sets} sets across {page} page(s). Matches for '{keyword}': {len(matches)}")
    for m in matches[:25]:
        print(f"  - {m['setSpec']} :: {m['setName']}")
    return matches


def inspect_records(endpoint: str, metadata_prefix: str, set_spec: str) -> dict[str, object]:
    """Fetch one page of ListRecords, test resumptionToken pagination, and test GetRecord."""
    params = {"verb": "ListRecords", "metadataPrefix": metadata_prefix}
    if set_spec:
        params["set"] = set_spec

    _, content = fetch_xml(endpoint, params)
    save_fixture(f"sample_list_records_{metadata_prefix}.xml", content)
    root = parse_xml(content)

    error_el = root.find(".//oai:error", namespaces=OAI_NS)
    if error_el is not None:
        print(f"ListRecords error ({error_el.get('code')}): {error_el.text}")
        return {"records_count": 0, "pagination_works": False, "get_record_works": False}

    records = root.findall(".//oai:ListRecords/oai:record", namespaces=OAI_NS)
    print(f"ListRecords ({metadata_prefix}, set={set_spec}): {len(records)} records on page 1")

    token_el = root.find(".//oai:ListRecords/oai:resumptionToken", namespaces=OAI_NS)
    token = token_el.text.strip() if token_el is not None and token_el.text else ""
    pagination_works = False
    if token:
        print(f"  -> Found resumptionToken: {token[:40]}...")
        _, page2_content = fetch_xml(
            endpoint, {"verb": "ListRecords", "resumptionToken": token}
        )
        page2_root = parse_xml(page2_content)
        page2_records = page2_root.findall(".//oai:ListRecords/oai:record", namespaces=OAI_NS)
        print(f"  -> Page 2 returned {len(page2_records)} records.")
        pagination_works = len(page2_records) > 0

    get_record_works = False
    first_id = None
    if records:
        first_id = records[0].findtext("oai:header/oai:identifier", namespaces=OAI_NS)
        if first_id:
            _, rec_content = fetch_xml(
                endpoint,
                {"verb": "GetRecord", "identifier": first_id, "metadataPrefix": metadata_prefix},
            )
            save_fixture(f"sample_get_record_{metadata_prefix}.xml", rec_content)
            rec_root = parse_xml(rec_content)
            fetched_id = rec_root.findtext(
                ".//oai:GetRecord/oai:record/oai:header/oai:identifier", namespaces=OAI_NS
            )
            get_record_works = fetched_id == first_id
            print(f"  -> GetRecord({first_id}) works: {get_record_works}")

    return {
        "records_count": len(records),
        "pagination_works": pagination_works,
        "get_record_works": get_record_works,
        "sample_identifier": first_id,
    }


def main() -> int:
    endpoint = find_working_endpoint()
    if not endpoint:
        print("ERROR: No OAI-PMH endpoint responded.")
        return 1

    formats = inspect_formats(endpoint)
    metropolia_sets = inspect_sets(endpoint, keyword="metropolia")

    chosen_prefix = "oai_dc" if "oai_dc" in formats else (formats[0] if formats else "")
    chosen_set = metropolia_sets[0]["setSpec"] if metropolia_sets else ""

    # Prefer a set that looks like thesis/opinnaytetyo or top-level Metropolia community if multiple exist
    for s in metropolia_sets:
        if "com_" in s["setSpec"]:
            chosen_set = s["setSpec"]
            break

    print(f"\nTesting ListRecords with prefix='{chosen_prefix}', set='{chosen_set}'...")
    rec_info = inspect_records(endpoint, chosen_prefix, chosen_set)

    # Also sample richer format if available (e.g. xoai or kk or dim)
    for extra_prefix in ("xoai", "kk", "dim"):
        if extra_prefix in formats and extra_prefix != chosen_prefix:
            print(f"\nAlso sampling richer format '{extra_prefix}'...")
            inspect_records(endpoint, extra_prefix, chosen_set)
            break

    audit = {
        "source": "Theseus",
        "protocol": "OAI-PMH",
        "endpoint": endpoint,
        "supported_formats": formats,
        "metadata_prefix": chosen_prefix,
        "metropolia_sets": metropolia_sets,
        "metropolia_set": chosen_set,
        "verified_at": date.today().isoformat(),
        "records_tested": rec_info["records_count"],
        "pagination_works": rec_info["pagination_works"],
        "get_record_works": rec_info["get_record_works"],
    }
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_PATH.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved source audit to {AUDIT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
