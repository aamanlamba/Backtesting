"""Pydantic models for structured extraction of insurance policy metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class Address(BaseModel):
    """Parsed mailing or property address."""

    street: Optional[str] = Field(None, description="Street number and name")
    city: Optional[str] = Field(None, description="City or municipality")
    state: Optional[str] = Field(None, description="State or province (2-letter code where applicable)")
    zip_code: Optional[str] = Field(None, description="ZIP or postal code")
    country: Optional[str] = Field(None, description="Country name or ISO code; default USA if not stated")
    address_type: Optional[str] = Field(
        None,
        description="Type of address: mailing, property, billing, insured, insurer, agent, claimant, lienholder, additional_insured",
    )
    raw: Optional[str] = Field(None, description="Verbatim address string as it appears in the document")


class CoverageDetail(BaseModel):
    """Single coverage line item."""

    coverage_type: Optional[str] = Field(None, description="E.g. liability, collision, comprehensive, medical")
    limit: Optional[str] = Field(None, description="Coverage limit as stated in the document")
    deductible: Optional[str] = Field(None, description="Deductible amount or percentage")
    premium: Optional[str] = Field(None, description="Premium for this specific coverage")


class InsuredParty(BaseModel):
    """Named insured or additional insured."""

    name: Optional[str] = Field(None, description="Full legal name")
    relationship: Optional[str] = Field(None, description="Named insured, additional insured, loss payee, etc.")
    address: Optional[Address] = None
    date_of_birth: Optional[str] = Field(None, description="ISO 8601 date or as stated")
    license_number: Optional[str] = Field(None, description="Driver license or business license number if present")


class PolicyMetadata(BaseModel):
    """
    Comprehensive metadata extracted from an insurance policy document.
    Populate every field that can be found; use null for missing fields.
    """

    # ── Core policy identifiers ──────────────────────────────────────────────
    policy_number: Optional[str] = Field(None, description="Policy or certificate number")
    policy_type: Optional[str] = Field(
        None,
        description="E.g. auto, homeowners, commercial general liability, life, health, renters, umbrella",
    )
    line_of_business: Optional[str] = Field(None, description="Personal, commercial, specialty, etc.")

    # ── Parties ──────────────────────────────────────────────────────────────
    insurer_name: Optional[str] = Field(None, description="Name of the insurance company")
    insurer_address: Optional[Address] = Field(None, description="Registered or mailing address of the insurer")
    insured_parties: list[InsuredParty] = Field(
        default_factory=list, description="All named and additional insureds"
    )

    # ── Agent / broker ───────────────────────────────────────────────────────
    agent_name: Optional[str] = Field(None, description="Issuing agent or broker name")
    agent_license_number: Optional[str] = Field(None, description="Agent license number if present")
    agent_address: Optional[Address] = None
    agent_phone: Optional[str] = None
    agent_email: Optional[str] = None

    # ── Policy dates ─────────────────────────────────────────────────────────
    effective_date: Optional[str] = Field(None, description="Policy effective date (ISO 8601 or as stated)")
    expiration_date: Optional[str] = Field(None, description="Policy expiration date (ISO 8601 or as stated)")
    issue_date: Optional[str] = Field(None, description="Date the policy was issued")

    # ── Financial ────────────────────────────────────────────────────────────
    total_premium: Optional[str] = Field(None, description="Total annual or term premium as stated")
    payment_frequency: Optional[str] = Field(None, description="Annual, semi-annual, quarterly, monthly, etc.")
    coverages: list[CoverageDetail] = Field(
        default_factory=list, description="Individual coverage line items"
    )

    # ── Property / vehicle ───────────────────────────────────────────────────
    insured_property_address: Optional[Address] = Field(
        None, description="Address of the property being insured (home, building, etc.)"
    )
    vehicle_vin: Optional[str] = Field(None, description="VIN for auto policies")
    vehicle_description: Optional[str] = Field(None, description="Year / make / model / trim")

    # ── All addresses (catch-all) ─────────────────────────────────────────────
    all_addresses: list[Address] = Field(
        default_factory=list,
        description="Every distinct address found anywhere in the document, regardless of type",
    )

    # ── Extraction quality ────────────────────────────────────────────────────
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="0.0–1.0 confidence that the extracted data is accurate and complete",
    )
    extraction_notes: Optional[str] = Field(
        None,
        description="Any caveats, ambiguities, or missing sections the extractor noticed",
    )


class ExtractionResult(BaseModel):
    """Wrapper returned by the extractor, including provenance."""

    source_file: str = Field(..., description="File name or path of the source document")
    source_page_count: Optional[int] = None
    extracted_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat() + "Z",
        description="UTC timestamp of extraction",
    )
    model_used: str = Field(..., description="Claude model ID used for extraction")
    input_tokens: int = 0
    output_tokens: int = 0
    metadata: PolicyMetadata
