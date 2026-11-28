"""Unit tests for OAI-PMH XML parsing, normalization, and SQLite upserts."""

from __future__ import annotations

import json
from pathlib import Path

from lxml import etree

from app.models.database import get_connection, init_db, save_thesis
from app.services.metadata_parser import parse_record
from app.services.normalizer import normalize_record, parse_multilingual_value
from app.services.oai_pmh import parse_oai_envelope

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_real_xoai_fixture():
    raw = (FIXTURES / "sample_get_record_xoai.xml").read_bytes()
    records, token, err = parse_oai_envelope(raw)
    assert err is None
    assert token is None
    assert len(records) == 1

    parsed = parse_record(records[0])
    assert parsed["oai_id"] == "oai:theseus.fi:11111/301063"
    assert parsed["format"] == "xoai"

    norm = normalize_record(parsed)
    assert norm is not None
    assert norm["title"] == "Tahtituotanto korjausrakentamisessa"
    assert norm["author"] == "Palonen, Jani"
    assert norm["publication_date"] == "2025"
    assert norm["language"] == "fin"
    assert norm["degree_program"] == "Civil and Construction Engineering"
    assert norm["source_url"] == "https://www.theseus.fi/handle/11111/301063"
    assert json.loads(norm["keywords"]) == ["rakentaminen", "korjausrakentaminen"]


def test_parse_real_oai_dc_fixture():
    raw = (FIXTURES / "sample_get_record_oai_dc.xml").read_bytes()
    records, _, err = parse_oai_envelope(raw)
    assert err is None
    parsed = parse_record(records[0])
    assert parsed["format"] == "oai_dc"
    norm = normalize_record(parsed)
    assert norm is not None
    assert norm["title"] == "Tahtituotanto korjausrakentamisessa"
    assert norm["author"] == "Palonen, Jani"


def test_missing_abstract_and_multiple_authors():
    xml = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords><record>
        <header><identifier>oai:theseus.fi:11111/999</identifier></header>
        <metadata>
          <metadata xmlns="http://www.lyncode.com/xoai">
            <element name="title"><element name="-"><field name="value">Edge AI Test</field></element></element>
            <element name="contributor"><element name="author"><element name="none">
              <field name="value">Virtanen, Matti</field>
              <field name="value">Korhonen, Anna</field>
            </element></element></element>
          </metadata>
        </metadata>
      </record></ListRecords>
    </OAI-PMH>"""
    records, _, _ = parse_oai_envelope(xml)
    norm = normalize_record(parse_record(records[0]))
    assert norm is not None
    assert norm["abstract"] == ""
    assert norm["author"] == "Virtanen, Matti; Korhonen, Anna"


def test_missing_title_is_rejected():
    xml = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords><record>
        <header><identifier>oai:theseus.fi:11111/bad</identifier></header>
        <metadata><metadata xmlns="http://www.lyncode.com/xoai"></metadata></metadata>
      </record></ListRecords>
    </OAI-PMH>"""
    records, _, _ = parse_oai_envelope(xml)
    assert normalize_record(parse_record(records[0])) is None


def test_deleted_record_and_duplicate_upsert(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)

    active = {
        "oai_id": "oai:theseus.fi:11111/123",
        "title": "First Title",
        "abstract": "Abstract 1",
        "author": "Author A",
        "publication_date": "2024",
        "keywords": '["ai"]',
        "subject": "[]",
        "degree_program": "Information Technology",
        "department": "Metropolia",
        "language": "eng",
        "source_url": "https://www.theseus.fi/handle/11111/123",
        "metadata_json": "{}",
        "deleted": 0,
        "updated_at": "2026-11-28T00:00:00+00:00",
    }
    updated = {**active, "title": "Updated Title", "deleted": 1}

    with get_connection(db_path) as conn:
        save_thesis(conn, active)
        save_thesis(conn, updated)
        conn.commit()
        rows = conn.execute("SELECT title, deleted FROM theses WHERE oai_id = ?", (active["oai_id"],)).fetchall()

    assert len(rows) == 1
    assert rows[0]["title"] == "Updated Title"
    assert rows[0]["deleted"] == 1


def test_parse_multilingual_value():
    raw = "fi=Tietotekniikka|sv=Informationsteknik|en=Information Technology|"
    assert parse_multilingual_value(raw) == "Information Technology"
    assert parse_multilingual_value("Plain Finnish") == "Plain Finnish"


def test_language_code_normalization():
    norm = normalize_record(
        {
            "oai_id": "oai:theseus.fi:11111/lang1",
            "titles": ["Test Thesis"],
            "languages": ["fi"],
        }
    )
    assert norm is not None
    assert norm["language"] == "fin"
