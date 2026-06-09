"""Tests for Pydantic models — no API calls needed."""

import pytest
from pydantic import ValidationError

from insurance_extraction.models import Address, CoverageDetail, InsuredParty, PolicyMetadata, ExtractionResult


class TestAddress:
    def test_all_fields(self):
        addr = Address(
            street="123 Main St",
            city="Austin",
            state="TX",
            zip_code="78701",
            country="USA",
            address_type="insured",
            raw="123 Main St, Austin, TX 78701",
        )
        assert addr.city == "Austin"
        assert addr.state == "TX"

    def test_partial_address(self):
        addr = Address(street="100 Broadway", city="New York")
        assert addr.state is None
        assert addr.zip_code is None


class TestPolicyMetadata:
    def test_valid_minimal(self):
        m = PolicyMetadata(confidence_score=0.85)
        assert m.confidence_score == 0.85
        assert m.insured_parties == []
        assert m.all_addresses == []

    def test_confidence_score_bounds(self):
        with pytest.raises(ValidationError):
            PolicyMetadata(confidence_score=1.5)
        with pytest.raises(ValidationError):
            PolicyMetadata(confidence_score=-0.1)

    def test_full_metadata(self):
        m = PolicyMetadata(
            policy_number="CGL-2024-00789",
            policy_type="Commercial General Liability",
            insurer_name="Acme Insurance Company",
            effective_date="2024-01-01",
            expiration_date="2025-01-01",
            total_premium="$4,525.00",
            payment_frequency="Annual",
            confidence_score=0.95,
            insurer_address=Address(
                street="One Financial Plaza",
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
                        street="4821 Innovation Drive",
                        city="Austin",
                        state="TX",
                        zip_code="78701",
                        address_type="insured",
                    ),
                )
            ],
            all_addresses=[
                Address(street="4821 Innovation Drive", city="Austin", state="TX", address_type="insured"),
                Address(street="One Financial Plaza", city="Hartford", state="CT", address_type="insurer"),
            ],
        )
        assert m.policy_number == "CGL-2024-00789"
        assert len(m.insured_parties) == 1
        assert len(m.all_addresses) == 2

    def test_serialization(self):
        m = PolicyMetadata(confidence_score=0.9, policy_number="POL-001")
        json_str = m.model_dump_json()
        assert "POL-001" in json_str
        assert "confidence_score" in json_str


class TestExtractionResult:
    def test_result_creation(self):
        m = PolicyMetadata(confidence_score=0.8)
        result = ExtractionResult(
            source_file="test.pdf",
            model_used="claude-opus-4-8",
            metadata=m,
        )
        assert result.source_file == "test.pdf"
        assert result.model_used == "claude-opus-4-8"
        assert result.extracted_at.endswith("Z")

    def test_token_defaults(self):
        m = PolicyMetadata(confidence_score=0.7)
        result = ExtractionResult(source_file="x.txt", model_used="claude-opus-4-8", metadata=m)
        assert result.input_tokens == 0
        assert result.output_tokens == 0
