"""XML metadata parser for Theseus OAI-PMH records (xoai and oai_dc)."""

from __future__ import annotations

from typing import Any

from lxml import etree

OAI_NS = {"oai": "http://www.openarchives.org/OAI/2.0/"}
XOAI_NS = {"xoai": "http://www.lyncode.com/xoai"}
DC_NS = {
    "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/",
    "dc": "http://purl.org/dc/elements/1.1/",
}


def _xoai_values(metadata_el: etree._Element, path: str) -> list[str]:
    """Extract non-empty field values from an xoai element path."""
    values: list[str] = []
    for field_el in metadata_el.findall(path, namespaces=XOAI_NS):
        if field_el.text and field_el.text.strip():
            values.append(field_el.text.strip())
    return values


def _parse_xoai_metadata(metadata_el: etree._Element) -> dict[str, Any]:
    """Extract structured fields from an xoai metadata block."""
    dc_root = metadata_el.find("./xoai:element[@name='dc']", namespaces=XOAI_NS)
    root = dc_root if dc_root is not None else metadata_el

    titles = _xoai_values(root, "./xoai:element[@name='title']//xoai:field[@name='value']")
    abstracts = _xoai_values(
        root, "./xoai:element[@name='description']/xoai:element[@name='abstract']//xoai:field[@name='value']"
    )
    if not abstracts:
        abstracts = _xoai_values(
            root, "./xoai:element[@name='description']//xoai:field[@name='value']"
        )

    authors = _xoai_values(
        root, "./xoai:element[@name='contributor']/xoai:element[@name='author']//xoai:field[@name='value']"
    )
    organizations = _xoai_values(
        root,
        "./xoai:element[@name='contributor']/xoai:element[@name='organization']//xoai:field[@name='value']",
    )

    issued_dates = _xoai_values(
        root, "./xoai:element[@name='date']/xoai:element[@name='issued']//xoai:field[@name='value']"
    )
    accessioned_dates = _xoai_values(
        root, "./xoai:element[@name='date']/xoai:element[@name='accessioned']//xoai:field[@name='value']"
    )

    yso_keywords = _xoai_values(
        root, "./xoai:element[@name='subject']/xoai:element[@name='yso']//xoai:field[@name='value']"
    )
    other_keywords = _xoai_values(
        root, "./xoai:element[@name='subject']/xoai:element[@name='other']//xoai:field[@name='value']"
    )
    degree_programs = _xoai_values(
        root, "./xoai:element[@name='subject']/xoai:element[@name='degreeprogram']//xoai:field[@name='value']"
    )
    disciplines = _xoai_values(
        root, "./xoai:element[@name='subject']/xoai:element[@name='discipline']//xoai:field[@name='value']"
    )
    specializations = _xoai_values(
        root,
        "./xoai:element[@name='subject']/xoai:element[@name='specialization']//xoai:field[@name='value']",
    )

    languages = _xoai_values(
        root, "./xoai:element[@name='language']/xoai:element[@name='iso']//xoai:field[@name='value']"
    )
    uris = _xoai_values(
        root, "./xoai:element[@name='identifier']/xoai:element[@name='uri']//xoai:field[@name='value']"
    )
    alt_urls = _xoai_values(
        metadata_el, "./xoai:element[@name='others']/xoai:element[@name='identifier']/xoai:field[@name='url']"
    )
    rights = _xoai_values(
        root, "./xoai:element[@name='rights']/xoai:element[@name='accesslevel']//xoai:field[@name='value']"
    )
    thesis_types = _xoai_values(
        root, "./xoai:element[@name='type']//xoai:field[@name='value']"
    )

    return {
        "titles": titles,
        "abstracts": abstracts,
        "authors": authors,
        "organizations": organizations,
        "dates": issued_dates or accessioned_dates,
        "keywords": yso_keywords + other_keywords,
        "subjects": disciplines + specializations,
        "degree_programs": degree_programs,
        "languages": languages,
        "identifiers": uris + alt_urls,
        "rights": rights,
        "thesis_types": thesis_types,
    }


def _dc_values(dc_el: etree._Element, tag: str) -> list[str]:
    """Extract non-empty Dublin Core tag values."""
    return [
        el.text.strip()
        for el in dc_el.findall(f"dc:{tag}", namespaces=DC_NS)
        if el.text and el.text.strip()
    ]


def _parse_dc_metadata(dc_el: etree._Element) -> dict[str, Any]:
    """Fallback extractor for oai_dc metadata."""
    return {
        "titles": _dc_values(dc_el, "title"),
        "abstracts": _dc_values(dc_el, "description"),
        "authors": _dc_values(dc_el, "creator"),
        "organizations": _dc_values(dc_el, "contributor"),
        "dates": _dc_values(dc_el, "date"),
        "keywords": _dc_values(dc_el, "subject"),
        "subjects": [],
        "degree_programs": [],
        "languages": _dc_values(dc_el, "language"),
        "identifiers": _dc_values(dc_el, "identifier"),
        "rights": _dc_values(dc_el, "rights"),
        "thesis_types": _dc_values(dc_el, "type"),
    }


def parse_record(xml_record: etree._Element) -> dict[str, Any]:
    """Parse a single OAI-PMH <record> element into an intermediate dict."""
    header = xml_record.find("oai:header", namespaces=OAI_NS)
    if header is None:
        raise ValueError("OAI-PMH record is missing <header>")

    oai_id = (header.findtext("oai:identifier", default="", namespaces=OAI_NS) or "").strip()
    datestamp = (header.findtext("oai:datestamp", default="", namespaces=OAI_NS) or "").strip()
    is_deleted = header.get("status", "").lower() == "deleted"
    set_specs = [
        el.text.strip()
        for el in header.findall("oai:setSpec", namespaces=OAI_NS)
        if el.text and el.text.strip()
    ]

    base: dict[str, Any] = {
        "oai_id": oai_id,
        "datestamp": datestamp,
        "set_specs": set_specs,
        "deleted": is_deleted,
    }
    if is_deleted:
        return base

    xoai_el = xml_record.find(".//xoai:metadata", namespaces=XOAI_NS)
    if xoai_el is not None:
        base.update(_parse_xoai_metadata(xoai_el))
        base["format"] = "xoai"
        return base

    dc_el = xml_record.find(".//oai_dc:dc", namespaces=DC_NS)
    if dc_el is not None:
        base.update(_parse_dc_metadata(dc_el))
        base["format"] = "oai_dc"
        return base

    base["format"] = "unknown"
    return base
