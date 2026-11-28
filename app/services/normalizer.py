"""Normalize parsed OAI-PMH thesis records into the ThesisLens schema."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

_LANG_SEGMENT_RE = re.compile(r"(?:^|\|)(fi|sv|en)=([^|]+)")
_LANG_CODE_MAP = {
    "fi": "fin",
    "en": "eng",
    "sv": "swe",
    "fr": "fra",
    "de": "deu",
}


def _normalize_language(code: str) -> str:
    """Normalize ISO-639-1/2 language codes to lowercase 3-letter codes."""
    cleaned = code.strip().lower()
    return _LANG_CODE_MAP.get(cleaned, cleaned)


def parse_multilingual_value(raw: str, preferred_order: tuple[str, ...] = ("en", "fi", "sv")) -> str:
    """Extract a clean label from Theseus 'fi=...|sv=...|en=...|' strings."""
    text = " ".join(raw.split()).strip()
    if "=" not in text or "|" not in text:
        return text

    parts = {lang: val.strip() for lang, val in _LANG_SEGMENT_RE.findall(text) if val.strip()}
    if not parts:
        return text

    for lang in preferred_order:
        if lang in parts:
            return parts[lang]
    return next(iter(parts.values()))


def _clean_text(value: str) -> str:
    """Normalize internal whitespace and strip surrounding space."""
    return " ".join(value.split()).strip()


def _extract_year_or_date(dates: list[str]) -> str:
    """Pick the cleanest publication date/year from candidate date strings."""
    for d in dates:
        cleaned = _clean_text(d)
        if re.fullmatch(r"\d{4}", cleaned):
            return cleaned
    for d in dates:
        cleaned = _clean_text(d)
        match = re.match(r"(\d{4}-\d{2}-\d{2})", cleaned)
        if match:
            return match.group(1)
        match_year = re.match(r"(\d{4})", cleaned)
        if match_year:
            return match_year.group(1)
    return ""


def _pick_source_url(identifiers: list[str]) -> str:
    """Select the canonical HTTP(S) handle/item URL from identifiers."""
    for ident in identifiers:
        cleaned = ident.strip()
        if cleaned.startswith("https://www.theseus.fi/handle/"):
            return cleaned
    for ident in identifiers:
        cleaned = ident.strip()
        if cleaned.startswith("http://") or cleaned.startswith("https://"):
            return cleaned
    return ""


def _dedupe_list(items: list[str]) -> list[str]:
    """Deduplicate strings while preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = parse_multilingual_value(item)
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            result.append(cleaned)
    return result


def normalize_record(parsed: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Convert a parsed OAI-PMH record into a normalized thesis dict.

    Returns None if the record lacks a required oai_id or (for active records) title.
    """
    oai_id = _clean_text(str(parsed.get("oai_id", "")))
    if not oai_id:
        return None

    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if parsed.get("deleted"):
        return {
            "oai_id": oai_id,
            "title": "",
            "abstract": "",
            "author": "",
            "publication_date": "",
            "keywords": "[]",
            "subject": "[]",
            "degree_program": "",
            "department": "",
            "language": "",
            "source_url": "",
            "metadata_json": json.dumps(parsed, ensure_ascii=False),
            "deleted": 1,
            "updated_at": now_iso,
        }

    titles = [_clean_text(t) for t in parsed.get("titles", []) if _clean_text(t)]
    if not titles:
        return None

    abstracts = [_clean_text(a) for a in parsed.get("abstracts", []) if _clean_text(a)]
    authors = _dedupe_list(parsed.get("authors", []))
    keywords = _dedupe_list(parsed.get("keywords", []))
    subjects = _dedupe_list(parsed.get("subjects", []))
    degree_programs = _dedupe_list(parsed.get("degree_programs", []))
    departments = _dedupe_list(parsed.get("organizations", []))
    languages = _dedupe_list(parsed.get("languages", []))

    return {
        "oai_id": oai_id,
        "title": titles[0],
        "abstract": "\n\n".join(abstracts),
        "author": "; ".join(authors),
        "publication_date": _extract_year_or_date(parsed.get("dates", [])),
        "keywords": json.dumps(keywords, ensure_ascii=False),
        "subject": json.dumps(subjects, ensure_ascii=False),
        "degree_program": "; ".join(degree_programs),
        "department": "; ".join(departments),
        "language": _normalize_language(languages[0]) if languages else "",
        "source_url": _pick_source_url(parsed.get("identifiers", [])),
        "metadata_json": json.dumps(parsed, ensure_ascii=False),
        "deleted": 0,
        "updated_at": now_iso,
    }
