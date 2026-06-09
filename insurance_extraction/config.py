"""Configuration loaded from environment variables or .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Config:
    # ── Anthropic ─────────────────────────────────────────────────────────────
    anthropic_api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    claude_model: str = field(
        default_factory=lambda: os.environ.get("CLAUDE_MODEL", "claude-opus-4-8")
    )

    # ── Databricks ────────────────────────────────────────────────────────────
    databricks_host: str = field(
        default_factory=lambda: os.environ.get("DATABRICKS_HOST", "")
    )
    databricks_token: str = field(
        default_factory=lambda: os.environ.get("DATABRICKS_TOKEN", "")
    )
    databricks_http_path: str = field(
        default_factory=lambda: os.environ.get("DATABRICKS_HTTP_PATH", "")
    )
    databricks_catalog: str = field(
        default_factory=lambda: os.environ.get("DATABRICKS_CATALOG", "main")
    )
    databricks_schema: str = field(
        default_factory=lambda: os.environ.get("DATABRICKS_SCHEMA", "insurance_extractions")
    )
    databricks_table: str = field(
        default_factory=lambda: os.environ.get("DATABRICKS_TABLE", "policy_metadata")
    )

    # ── Pipeline ──────────────────────────────────────────────────────────────
    batch_size: int = field(
        default_factory=lambda: int(os.environ.get("BATCH_SIZE", "10"))
    )

    def validate(self) -> None:
        missing = []
        if not self.anthropic_api_key:
            missing.append("ANTHROPIC_API_KEY")
        if not self.databricks_host:
            missing.append("DATABRICKS_HOST")
        if not self.databricks_token:
            missing.append("DATABRICKS_TOKEN")
        if not self.databricks_http_path:
            missing.append("DATABRICKS_HTTP_PATH")
        if missing:
            raise EnvironmentError(
                f"Missing required environment variables: {', '.join(missing)}\n"
                "Set them in your environment or in a .env file."
            )

    @classmethod
    def from_env(cls) -> "Config":
        """Load config from environment (optionally reading a .env file first)."""
        try:
            from dotenv import load_dotenv  # type: ignore
            load_dotenv()
        except ImportError:
            pass  # dotenv is optional
        return cls()
