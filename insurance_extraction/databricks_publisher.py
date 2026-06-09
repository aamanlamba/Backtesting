"""
Publish extracted insurance policy metadata to Databricks Delta tables.

Uses the Databricks Statement Execution REST API — no extra SDK required beyond requests.
Alternatively, falls back to databricks-sql-connector if available.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from .models import Address, ExtractionResult

logger = logging.getLogger(__name__)


# ── Schema definitions ────────────────────────────────────────────────────────

# DDL for the main extraction results table
_CREATE_RESULTS_TABLE = """
CREATE TABLE IF NOT EXISTS {catalog}.{schema}.{table} (
    extraction_id       STRING      NOT NULL,
    source_file         STRING,
    source_page_count   INT,
    extracted_at        TIMESTAMP,
    model_used          STRING,
    input_tokens        BIGINT,
    output_tokens       BIGINT,
    policy_number       STRING,
    policy_type         STRING,
    line_of_business    STRING,
    insurer_name        STRING,
    effective_date      STRING,
    expiration_date     STRING,
    issue_date          STRING,
    total_premium       STRING,
    payment_frequency   STRING,
    agent_name          STRING,
    agent_email         STRING,
    agent_phone         STRING,
    vehicle_vin         STRING,
    vehicle_description STRING,
    confidence_score    DOUBLE,
    extraction_notes    STRING,
    raw_metadata_json   STRING
)
USING DELTA
TBLPROPERTIES ('delta.autoOptimize.optimizeWrite' = 'true')
"""

# DDL for the addresses table (one row per address per policy)
_CREATE_ADDRESSES_TABLE = """
CREATE TABLE IF NOT EXISTS {catalog}.{schema}.{table}_addresses (
    extraction_id   STRING      NOT NULL,
    source_file     STRING,
    address_type    STRING,
    street          STRING,
    city            STRING,
    state           STRING,
    zip_code        STRING,
    country         STRING,
    raw             STRING,
    extracted_at    TIMESTAMP
)
USING DELTA
TBLPROPERTIES ('delta.autoOptimize.optimizeWrite' = 'true')
"""


class DatabricksPublisher:
    """
    Writes ExtractionResult objects to Databricks Delta tables.

    Connection is established via the Databricks Statement Execution REST API
    (https://<host>/api/2.0/sql/statements) using a Personal Access Token.

    Parameters
    ----------
    host : str
        Databricks workspace URL, e.g. "https://adb-1234567890.1.azuredatabricks.net"
    token : str
        Databricks Personal Access Token (PAT) or service principal OAuth token
    http_path : str
        SQL warehouse HTTP path, e.g. "/sql/1.0/warehouses/abc123def456"
    catalog : str
        Unity Catalog name (default "main")
    schema : str
        Schema/database name (default "insurance_extractions")
    table : str
        Target table name (default "policy_metadata")

    Example
    -------
    publisher = DatabricksPublisher(
        host="https://adb-xxxx.azuredatabricks.net",
        token=os.environ["DATABRICKS_TOKEN"],
        http_path="/sql/1.0/warehouses/abc123",
    )
    publisher.ensure_tables()
    publisher.publish(result)
    """

    def __init__(
        self,
        host: str,
        token: str,
        http_path: str,
        catalog: str = "main",
        schema: str = "insurance_extractions",
        table: str = "policy_metadata",
        warehouse_id: str | None = None,
    ) -> None:
        self._host = host.rstrip("/")
        self._token = token
        self._http_path = http_path
        self._catalog = catalog
        self._schema = schema
        self._table = table
        # warehouse_id is extracted from http_path automatically if not provided
        self._warehouse_id = warehouse_id or self._parse_warehouse_id(http_path)
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    # ── Public API ────────────────────────────────────────────────────────────

    def ensure_tables(self) -> None:
        """Create the Delta tables if they don't already exist."""
        self._execute(
            _CREATE_RESULTS_TABLE.format(
                catalog=self._catalog, schema=self._schema, table=self._table
            )
        )
        self._execute(
            _CREATE_ADDRESSES_TABLE.format(
                catalog=self._catalog, schema=self._schema, table=self._table
            )
        )
        logger.info(
            "Tables ready: %s.%s.%s and %s.%s.%s_addresses",
            self._catalog, self._schema, self._table,
            self._catalog, self._schema, self._table,
        )

    def publish(self, result: ExtractionResult) -> str:
        """
        Write a single ExtractionResult to Databricks.
        Returns the extraction_id that was written.
        """
        import uuid
        extraction_id = str(uuid.uuid4())

        # Write main record
        main_row = self._build_main_row(extraction_id, result)
        self._insert_row(
            f"{self._catalog}.{self._schema}.{self._table}",
            main_row,
        )

        # Write address rows
        address_rows = self._build_address_rows(extraction_id, result)
        for row in address_rows:
            self._insert_row(
                f"{self._catalog}.{self._schema}.{self._table}_addresses",
                row,
            )

        logger.info(
            "Published extraction_id=%s (%d addresses) from %s",
            extraction_id, len(address_rows), result.source_file,
        )
        return extraction_id

    def publish_batch(self, results: list[ExtractionResult]) -> list[str]:
        """Publish multiple results. Returns list of extraction IDs."""
        ids = []
        for result in results:
            extraction_id = self.publish(result)
            ids.append(extraction_id)
        return ids

    def query_by_policy_number(self, policy_number: str) -> list[dict]:
        """Convenience method to look up extractions by policy number."""
        sql = f"""
        SELECT * FROM {self._catalog}.{self._schema}.{self._table}
        WHERE policy_number = '{policy_number}'
        ORDER BY extracted_at DESC
        """
        return self._execute_and_fetch(sql)

    def query_addresses(self, extraction_id: str) -> list[dict]:
        """Return all addresses associated with a given extraction_id."""
        sql = f"""
        SELECT * FROM {self._catalog}.{self._schema}.{self._table}_addresses
        WHERE extraction_id = '{extraction_id}'
        """
        return self._execute_and_fetch(sql)

    # ── Row builders ──────────────────────────────────────────────────────────

    def _build_main_row(self, extraction_id: str, result: ExtractionResult) -> dict:
        m = result.metadata
        return {
            "extraction_id": extraction_id,
            "source_file": result.source_file,
            "source_page_count": result.source_page_count,
            "extracted_at": result.extracted_at,
            "model_used": result.model_used,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "policy_number": m.policy_number,
            "policy_type": m.policy_type,
            "line_of_business": m.line_of_business,
            "insurer_name": m.insurer_name,
            "effective_date": m.effective_date,
            "expiration_date": m.expiration_date,
            "issue_date": m.issue_date,
            "total_premium": m.total_premium,
            "payment_frequency": m.payment_frequency,
            "agent_name": m.agent_name,
            "agent_email": m.agent_email,
            "agent_phone": m.agent_phone,
            "vehicle_vin": m.vehicle_vin,
            "vehicle_description": m.vehicle_description,
            "confidence_score": m.confidence_score,
            "extraction_notes": m.extraction_notes,
            "raw_metadata_json": m.model_dump_json(),
        }

    def _build_address_rows(self, extraction_id: str, result: ExtractionResult) -> list[dict]:
        rows: list[dict] = []

        def _row(addr: Address) -> dict:
            return {
                "extraction_id": extraction_id,
                "source_file": result.source_file,
                "address_type": addr.address_type,
                "street": addr.street,
                "city": addr.city,
                "state": addr.state,
                "zip_code": addr.zip_code,
                "country": addr.country,
                "raw": addr.raw,
                "extracted_at": result.extracted_at,
            }

        m = result.metadata

        # Collect all distinct addresses
        seen: set[str] = set()

        def _add(addr: Address | None) -> None:
            if addr is None:
                return
            key = str(addr.model_dump())
            if key not in seen:
                seen.add(key)
                rows.append(_row(addr))

        _add(m.insurer_address)
        _add(m.insured_property_address)
        _add(m.agent_address)

        for party in m.insured_parties:
            _add(party.address)

        for addr in m.all_addresses:
            _add(addr)

        return rows

    # ── Databricks REST API ───────────────────────────────────────────────────

    def _execute(self, sql: str) -> None:
        """Run a DDL or DML statement and wait for completion."""
        import requests  # standard library dependency

        payload = {
            "warehouse_id": self._warehouse_id,
            "statement": sql,
            "wait_timeout": "50s",
            "on_wait_timeout": "CANCEL",
        }
        url = f"{self._host}/api/2.0/sql/statements"
        resp = requests.post(url, headers=self._headers, json=payload, timeout=60)
        resp.raise_for_status()
        result = resp.json()

        status = result.get("status", {}).get("state", "UNKNOWN")
        statement_id = result.get("statement_id", "")

        # Poll until terminal state
        for _ in range(60):
            if status in ("SUCCEEDED", "FAILED", "CANCELED", "CLOSED"):
                break
            time.sleep(1)
            poll_resp = requests.get(
                f"{self._host}/api/2.0/sql/statements/{statement_id}",
                headers=self._headers,
                timeout=30,
            )
            poll_resp.raise_for_status()
            poll_data = poll_resp.json()
            status = poll_data.get("status", {}).get("state", "UNKNOWN")

        if status != "SUCCEEDED":
            error_msg = result.get("status", {}).get("error", {}).get("message", "unknown error")
            raise RuntimeError(f"Databricks statement failed [{status}]: {error_msg}\nSQL: {sql[:200]}")

    def _execute_and_fetch(self, sql: str) -> list[dict]:
        """Execute a SELECT and return rows as list of dicts."""
        import requests

        payload = {
            "warehouse_id": self._warehouse_id,
            "statement": sql,
            "wait_timeout": "50s",
        }
        url = f"{self._host}/api/2.0/sql/statements"
        resp = requests.post(url, headers=self._headers, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()

        columns = [c["name"] for c in data.get("manifest", {}).get("schema", {}).get("columns", [])]
        rows_raw = data.get("result", {}).get("data_array", [])
        return [dict(zip(columns, row)) for row in rows_raw]

    def _insert_row(self, full_table_name: str, row: dict[str, Any]) -> None:
        """Build and execute an INSERT statement for a single row dict."""
        columns = ", ".join(row.keys())
        values = ", ".join(self._sql_value(v) for v in row.values())
        sql = f"INSERT INTO {full_table_name} ({columns}) VALUES ({values})"
        self._execute(sql)

    @staticmethod
    def _sql_value(v: Any) -> str:
        if v is None:
            return "NULL"
        if isinstance(v, bool):
            return "TRUE" if v else "FALSE"
        if isinstance(v, (int, float)):
            return str(v)
        # Escape single quotes in strings
        escaped = str(v).replace("'", "''").replace("\\", "\\\\")
        return f"'{escaped}'"

    @staticmethod
    def _parse_warehouse_id(http_path: str) -> str:
        # /sql/1.0/warehouses/<warehouse_id>
        parts = http_path.rstrip("/").split("/")
        return parts[-1]
