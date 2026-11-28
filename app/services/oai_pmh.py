"""OAI-PMH HTTP client and safe XML envelope parser."""

from __future__ import annotations

import time
from typing import Any, Optional

import requests
from lxml import etree

OAI_NS = {"oai": "http://www.openarchives.org/OAI/2.0/"}
SAFE_XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, recover=False)


class OAIError(Exception):
    """Raised when an OAI-PMH response contains an error element or invalid XML."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"OAI-PMH error [{code}]: {message}")


def fetch_oai_response(
    base_url: str,
    params: dict[str, str],
    timeout: int = 20,
    max_retries: int = 3,
    backoff_seconds: float = 1.5,
    session: Optional[requests.Session] = None,
) -> bytes:
    """Fetch raw XML bytes from an OAI-PMH endpoint with bounded retries."""
    client = session or requests
    last_exc: Optional[Exception] = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = client.get(base_url, params=params, timeout=timeout)
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff_seconds * attempt
                if attempt < max_retries:
                    time.sleep(min(wait, 15.0))
                    continue
            resp.raise_for_status()
            return resp.content
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(backoff_seconds * attempt)
                continue
            break

    raise RuntimeError(f"Failed to fetch OAI-PMH response after {max_retries} attempts: {last_exc}") from last_exc


def parse_oai_envelope(
    raw_bytes: bytes,
) -> tuple[list[etree._Element], Optional[str], Optional[tuple[str, str]]]:
    """Parse an OAI-PMH ListRecords XML response safely.

    Returns:
        (records, resumption_token, oai_error)
    """
    try:
        root = etree.fromstring(raw_bytes, parser=SAFE_XML_PARSER)
    except etree.XMLSyntaxError as exc:
        raise OAIError("xml_syntax", f"Invalid XML from OAI-PMH endpoint: {exc}") from exc

    error_el = root.find(".//oai:error", namespaces=OAI_NS)
    if error_el is not None:
        code = error_el.get("code", "unknown")
        msg = (error_el.text or "").strip()
        return [], None, (code, msg)

    records = root.findall(".//oai:ListRecords/oai:record", namespaces=OAI_NS)
    if not records:
        records = root.findall(".//oai:GetRecord/oai:record", namespaces=OAI_NS)

    token_el = root.find(".//oai:ListRecords/oai:resumptionToken", namespaces=OAI_NS)
    token = token_el.text.strip() if token_el is not None and token_el.text else None
    if token == "":
        token = None

    return records, token, None
