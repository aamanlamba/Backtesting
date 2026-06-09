"""Tests for DatabricksPublisher using mocked REST calls."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from insurance_extraction.databricks_publisher import DatabricksPublisher
from insurance_extraction.models import Address, ExtractionResult, InsuredParty, PolicyMetadata


@pytest.fixture
def publisher():
    return DatabricksPublisher(
        host="https://adb-test.1.azuredatabricks.net",
        token="dapi-test-token",
        http_path="/sql/1.0/warehouses/abc123def456",
        catalog="main",
        schema="insurance_extractions",
        table="policy_metadata",
    )


@pytest.fixture
def sample_result():
    m = PolicyMetadata(
        policy_number="TEST-001",
        insurer_name="Test Insurance Co",
        confidence_score=0.9,
        insurer_address=Address(
            street="100 Test St", city="Springfield", state="IL",
            zip_code="62701", address_type="insurer",
        ),
        all_addresses=[
            Address(street="100 Test St", city="Springfield", state="IL"),
            Address(street="200 Main Ave", city="Chicago", state="IL"),
        ],
    )
    return ExtractionResult(
        source_file="test_policy.pdf",
        model_used="claude-opus-4-8",
        input_tokens=500,
        output_tokens=200,
        metadata=m,
    )


class TestDatabricksPublisher:
    def test_warehouse_id_parsed_from_http_path(self, publisher):
        assert publisher._warehouse_id == "abc123def456"

    def test_warehouse_id_explicit_override(self):
        pub = DatabricksPublisher(
            host="https://test.azuredatabricks.net",
            token="tok",
            http_path="/sql/1.0/warehouses/original",
            warehouse_id="override_id",
        )
        assert pub._warehouse_id == "override_id"

    def test_sql_value_none(self, publisher):
        assert publisher._sql_value(None) == "NULL"

    def test_sql_value_int(self, publisher):
        assert publisher._sql_value(42) == "42"

    def test_sql_value_float(self, publisher):
        assert publisher._sql_value(3.14) == "3.14"

    def test_sql_value_bool(self, publisher):
        assert publisher._sql_value(True) == "TRUE"
        assert publisher._sql_value(False) == "FALSE"

    def test_sql_value_string_escaping(self, publisher):
        result = publisher._sql_value("O'Brien & Sons")
        assert result == "'O''Brien & Sons'"

    def test_build_main_row_fields(self, publisher, sample_result):
        row = publisher._build_main_row("test-uuid-123", sample_result)
        assert row["extraction_id"] == "test-uuid-123"
        assert row["policy_number"] == "TEST-001"
        assert row["insurer_name"] == "Test Insurance Co"
        assert row["confidence_score"] == pytest.approx(0.9)
        assert row["input_tokens"] == 500
        assert "raw_metadata_json" in row

    def test_build_main_row_json_serializable(self, publisher, sample_result):
        import json
        row = publisher._build_main_row("test-uuid", sample_result)
        json.loads(row["raw_metadata_json"])  # should not raise

    def test_build_address_rows_count(self, publisher, sample_result):
        rows = publisher._build_address_rows("test-uuid", sample_result)
        # insurer_address (1) + all_addresses deduped (2) = 3 total, but insurer is in all_addresses too
        # dedupe by model_dump so we get the right count
        assert len(rows) >= 2

    def test_build_address_rows_content(self, publisher, sample_result):
        rows = publisher._build_address_rows("test-uuid", sample_result)
        cities = [r["city"] for r in rows]
        assert "Springfield" in cities

    def test_build_address_rows_all_have_extraction_id(self, publisher, sample_result):
        rows = publisher._build_address_rows("my-uuid", sample_result)
        for row in rows:
            assert row["extraction_id"] == "my-uuid"

    def test_execute_raises_on_failure(self, publisher):
        with patch("requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.raise_for_status = MagicMock()
            mock_resp.json.return_value = {
                "statement_id": "stmt-123",
                "status": {"state": "FAILED", "error": {"message": "Table not found"}},
            }
            mock_post.return_value = mock_resp
            with pytest.raises(RuntimeError, match="Table not found"):
                publisher._execute("SELECT * FROM nonexistent")

    def test_publish_calls_insert(self, publisher, sample_result):
        with patch.object(publisher, "_execute") as mock_exec:
            publisher.publish(sample_result)
            assert mock_exec.call_count >= 2  # at least main row + address rows

    def test_publish_returns_uuid(self, publisher, sample_result):
        with patch.object(publisher, "_execute"):
            extraction_id = publisher.publish(sample_result)
            assert len(extraction_id) == 36  # UUID format
            assert extraction_id.count("-") == 4
