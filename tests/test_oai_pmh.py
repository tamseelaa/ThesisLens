"""Unit tests for OAI-PMH client, error handling, pagination, and ingestion."""

from __future__ import annotations

from unittest.mock import patch

import pytest
import requests

from app.models.database import get_connection
from app.services.ingestion import harvest_theses
from app.services.oai_pmh import OAIError, fetch_oai_response, parse_oai_envelope


def test_invalid_xml_raises_oai_error():
    with pytest.raises(OAIError):
        parse_oai_envelope(b"<OAI-PMH><unclosed></OAI-PMH>")


def test_empty_collection_oai_error(tmp_path):
    empty_xml = (
        b'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
        b'<error code="noRecordsMatch">No matching records</error>'
        b"</OAI-PMH>"
    )
    db_path = tmp_path / "empty.db"
    with patch("app.services.ingestion.fetch_oai_response", return_value=empty_xml):
        summary = harvest_theses(db_path=db_path, raw_dir=None)
    assert summary["status"] == "empty"
    assert summary["records_saved"] == 0


def test_multiple_pagination_pages(tmp_path):
    page1 = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords>
        <record>
          <header><identifier>oai:theseus.fi:1</identifier></header>
          <metadata><metadata xmlns="http://www.lyncode.com/xoai">
            <element name="title"><element name="-"><field name="value">Thesis One</field></element></element>
          </metadata></metadata>
        </record>
        <resumptionToken>page2token</resumptionToken>
      </ListRecords>
    </OAI-PMH>"""

    page2 = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords>
        <record>
          <header><identifier>oai:theseus.fi:2</identifier></header>
          <metadata><metadata xmlns="http://www.lyncode.com/xoai">
            <element name="title"><element name="-"><field name="value">Thesis Two</field></element></element>
          </metadata></metadata>
        </record>
        <resumptionToken/>
      </ListRecords>
    </OAI-PMH>"""

    db_path = tmp_path / "paged.db"
    with patch("app.services.ingestion.fetch_oai_response", side_effect=[page1, page2]):
        summary = harvest_theses(db_path=db_path, max_records=10, raw_dir=None)

    assert summary["status"] == "completed"
    assert summary["pages"] == 2
    assert summary["records_saved"] == 2
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM theses").fetchone()[0]
    assert count == 2


def test_repository_unavailable_raises():
    class FailingSession:
        def get(self, *args, **kwargs):
            raise requests.ConnectionError("Service unreachable")

    with pytest.raises(RuntimeError):
        fetch_oai_response(
            "https://www.theseus.fi/server/oai/request",
            {"verb": "Identify"},
            max_retries=2,
            backoff_seconds=0.01,
            session=FailingSession(),
        )
