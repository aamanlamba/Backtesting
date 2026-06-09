"""
Tests for PolicyExtractor using a mocked Anthropic client.
No real API calls — verifies message construction and result parsing.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from insurance_extraction.extractor import PolicyExtractor
from insurance_extraction.models import Address, ExtractionResult, InsuredParty, PolicyMetadata

SAMPLE = Path(__file__).parent.parent / "samples" / "sample_policy.txt"


def _make_mock_metadata() -> PolicyMetadata:
    return PolicyMetadata(
        policy_number="CGL-2024-00789-TX",
        policy_type="Commercial General Liability",
        insurer_name="Acme Insurance Company",
        effective_date="2024-01-01",
        expiration_date="2025-01-01",
        total_premium="$4,525.00",
        payment_frequency="Annual",
        confidence_score=0.97,
        insurer_address=Address(
            street="One Financial Plaza, Suite 1200",
            city="Hartford",
            state="CT",
            zip_code="06103",
            address_type="insurer",
        ),
        insured_parties=[
            InsuredParty(
                name="TechBuild Solutions LLC",
                relationship="Named Insured",
                address=Address(
                    street="4821 Innovation Drive, Suite 300",
                    city="Austin",
                    state="TX",
                    zip_code="78701",
                    address_type="insured",
                ),
            )
        ],
        all_addresses=[
            Address(street="4821 Innovation Drive, Suite 300", city="Austin", state="TX", zip_code="78701"),
            Address(street="One Financial Plaza, Suite 1200", city="Hartford", state="CT", zip_code="06103"),
            Address(street="9900 Capital of Texas Hwy N", city="Austin", state="TX"),
            Address(street="701 Brazos Street", city="Austin", state="TX"),
            Address(street="2500 W William Cannon Dr", city="Austin", state="TX"),
        ],
    )


@pytest.fixture
def extractor():
    return PolicyExtractor(api_key="test-key", model="claude-opus-4-8")


@pytest.fixture
def mock_parse_response(extractor):
    """Patch client.messages.parse to return a controlled response."""
    metadata = _make_mock_metadata()
    mock_resp = MagicMock()
    mock_resp.parsed_output = metadata
    mock_resp.usage.input_tokens = 1200
    mock_resp.usage.output_tokens = 450

    with patch.object(extractor._client.messages, "parse", return_value=mock_resp) as mock:
        yield mock


class TestPolicyExtractor:
    def test_extract_returns_extraction_result(self, extractor, mock_parse_response):
        result = extractor.extract(SAMPLE)
        assert isinstance(result, ExtractionResult)
        assert result.source_file == str(SAMPLE)
        assert result.model_used == "claude-opus-4-8"

    def test_extract_token_counts(self, extractor, mock_parse_response):
        result = extractor.extract(SAMPLE)
        assert result.input_tokens == 1200
        assert result.output_tokens == 450

    def test_extract_metadata_fields(self, extractor, mock_parse_response):
        result = extractor.extract(SAMPLE)
        m = result.metadata
        assert m.policy_number == "CGL-2024-00789-TX"
        assert m.insurer_name == "Acme Insurance Company"
        assert m.confidence_score == pytest.approx(0.97)
        assert len(m.all_addresses) == 5
        assert len(m.insured_parties) == 1

    def test_extract_addresses_present(self, extractor, mock_parse_response):
        result = extractor.extract(SAMPLE)
        cities = [a.city for a in result.metadata.all_addresses]
        assert "Austin" in cities
        assert "Hartford" in cities

    def test_parse_called_with_correct_model(self, extractor, mock_parse_response):
        extractor.extract(SAMPLE)
        call_kwargs = mock_parse_response.call_args.kwargs
        assert call_kwargs["model"] == "claude-opus-4-8"

    def test_parse_called_with_structured_output_format(self, extractor, mock_parse_response):
        extractor.extract(SAMPLE)
        call_kwargs = mock_parse_response.call_args.kwargs
        assert call_kwargs["output_format"] is PolicyMetadata

    def test_extract_from_text(self, extractor, mock_parse_response):
        result = extractor.extract_from_text("Policy No: TEST-001", source_label="test_label")
        assert result.source_file == "test_label"
        assert result.metadata.policy_number == "CGL-2024-00789-TX"  # from mock

    def test_page_count_from_text_file(self, extractor, mock_parse_response):
        result = extractor.extract(SAMPLE)
        # .txt files have no page count
        assert result.source_page_count is None
