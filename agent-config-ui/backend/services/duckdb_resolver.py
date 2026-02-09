"""DuckDB resolver backend for local development/testing.

Implements the ResolverBackend interface using DuckDB as a local
data store, allowing the Agent Config UI to work without external
database connections.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import duckdb

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parents[2] / "seed" / "agent_config.duckdb"


class DuckDBResolver:
    """Local DuckDB resolver for development/testing.

    Implements the same interface as ResolverBackend from enrichmcp
    but works with a local DuckDB file.
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        table_mapping: dict[str, str] | None = None,
    ) -> None:
        self.db_path = str(db_path or DB_PATH)
        self.table_mapping = table_mapping or {}
        self._ensure_db()

    def _ensure_db(self) -> None:
        """Create the database file and seed tables if needed."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(self.db_path)
        try:
            # Check if tables exist
            tables = con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
            ).fetchall()
            if not tables:
                self._seed(con)
        finally:
            con.close()

    def _seed(self, con: duckdb.DuckDBPyConnection) -> None:
        """Create seed tables with mock FIBO data."""
        logger.info("Seeding DuckDB with mock data at %s", self.db_path)

        con.execute("""
            CREATE TABLE IF NOT EXISTS credit_cards (
                id VARCHAR PRIMARY KEY,
                card_type VARCHAR,
                network VARCHAR,
                primary_account_number VARCHAR,
                expiration_date VARCHAR,
                verification_code VARCHAR,
                is_active BOOLEAN,
                credit_limit DOUBLE,
                currency VARCHAR DEFAULT 'USD',
                issuing_institution VARCHAR,
                cardholder_id VARCHAR,
                fibo_uri VARCHAR DEFAULT 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/CreditCard'
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS credit_card_accounts (
                id VARCHAR PRIMARY KEY,
                account_number VARCHAR,
                account_type VARCHAR DEFAULT 'credit',
                credit_limit DOUBLE,
                current_balance DOUBLE,
                available_credit DOUBLE,
                minimum_payment DOUBLE,
                payment_due_date VARCHAR,
                interest_rate_apr DOUBLE,
                cardholder_id VARCHAR,
                card_id VARCHAR,
                status VARCHAR DEFAULT 'active',
                fibo_uri VARCHAR DEFAULT 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/CreditCardAccount'
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS cardholders (
                id VARCHAR PRIMARY KEY,
                first_name VARCHAR,
                last_name VARCHAR,
                email VARCHAR,
                phone VARCHAR,
                address VARCHAR,
                date_of_birth VARCHAR,
                ssn_last_four VARCHAR,
                credit_score INTEGER,
                fibo_uri VARCHAR DEFAULT 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/Cardholder'
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS credit_card_agreements (
                id VARCHAR PRIMARY KEY,
                agreement_type VARCHAR,
                effective_date VARCHAR,
                expiration_date VARCHAR,
                interest_rate_apr DOUBLE,
                annual_fee DOUBLE,
                late_payment_fee DOUBLE,
                cardholder_id VARCHAR,
                issuing_institution VARCHAR,
                is_commercial BOOLEAN DEFAULT FALSE,
                fibo_uri VARCHAR DEFAULT 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/CreditCardAgreement'
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS issuing_institutions (
                id VARCHAR PRIMARY KEY,
                name VARCHAR,
                lei VARCHAR,
                country VARCHAR DEFAULT 'US',
                institution_type VARCHAR DEFAULT 'bank',
                fibo_uri VARCHAR DEFAULT 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/IssuingFinancialInstitution'
            )
        """)

        # Seed data
        con.execute("""
            INSERT INTO issuing_institutions VALUES
            ('inst-001', 'Chase Bank', '7H6GLXDRUGQFU57RNE97', 'US', 'bank', 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/IssuingFinancialInstitution'),
            ('inst-002', 'Bank of America', '9DI7HKBROCL7JILFBR46', 'US', 'bank', 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/IssuingFinancialInstitution'),
            ('inst-003', 'Citibank', 'E57ODZWZ7FF32TWEFA76', 'US', 'bank', 'https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/IssuingFinancialInstitution')
        """)

        con.execute("""
            INSERT INTO cardholders VALUES
            ('ch-001', 'Alice', 'Johnson', 'alice@example.com', '555-0101', '123 Main St, NY', '1985-03-15', '1234', 780),
            ('ch-002', 'Bob', 'Smith', 'bob@example.com', '555-0102', '456 Oak Ave, CA', '1990-07-22', '5678', 720),
            ('ch-003', 'Carol', 'Williams', 'carol@example.com', '555-0103', '789 Pine Rd, TX', '1978-11-08', '9012', 800),
            ('ch-004', 'David', 'Brown', 'david@example.com', '555-0104', '321 Elm Blvd, FL', '1995-01-30', '3456', 690),
            ('ch-005', 'Eve', 'Davis', 'eve@example.com', '555-0105', '654 Maple Dr, WA', '1988-06-12', '7890', 750)
        """)

        con.execute("""
            INSERT INTO credit_cards VALUES
            ('cc-001', 'Visa Signature', 'VISA', '4111111111111111', '2027-12', '123', true, 15000.00, 'USD', 'inst-001', 'ch-001'),
            ('cc-002', 'Mastercard World', 'MASTERCARD', '5500000000000004', '2026-08', '456', true, 10000.00, 'USD', 'inst-002', 'ch-002'),
            ('cc-003', 'Amex Platinum', 'AMEX', '378282246310005', '2028-03', '7890', true, 25000.00, 'USD', 'inst-001', 'ch-003'),
            ('cc-004', 'Visa Classic', 'VISA', '4012888888881881', '2026-11', '321', true, 5000.00, 'USD', 'inst-003', 'ch-004'),
            ('cc-005', 'Mastercard Gold', 'MASTERCARD', '5105105105105100', '2027-06', '654', true, 12000.00, 'USD', 'inst-002', 'ch-005'),
            ('cc-006', 'Chase Sapphire', 'VISA', '4222222222222', '2028-01', '987', true, 20000.00, 'USD', 'inst-001', 'ch-001'),
            ('cc-007', 'Discover It', 'DISCOVER', '6011111111111117', '2027-09', '111', true, 8000.00, 'USD', 'inst-003', 'ch-002'),
            ('cc-008', 'Visa Infinite', 'VISA', '4000056655665556', '2028-05', '222', false, 30000.00, 'USD', 'inst-001', 'ch-003'),
            ('cc-009', 'Mastercard Standard', 'MASTERCARD', '5200828282828210', '2026-04', '333', true, 3000.00, 'USD', 'inst-002', 'ch-004'),
            ('cc-010', 'Amex Gold', 'AMEX', '371449635398431', '2027-11', '4444', true, 18000.00, 'USD', 'inst-003', 'ch-005')
        """)

        con.execute("""
            INSERT INTO credit_card_accounts VALUES
            ('acct-001', 'ACCT-10001', 'credit', 15000.00, 3250.50, 11749.50, 65.00, '2025-02-15', 18.99, 'ch-001', 'cc-001', 'active'),
            ('acct-002', 'ACCT-10002', 'credit', 10000.00, 7800.25, 2199.75, 156.00, '2025-02-20', 22.99, 'ch-002', 'cc-002', 'active'),
            ('acct-003', 'ACCT-10003', 'credit', 25000.00, 1200.00, 23800.00, 25.00, '2025-02-10', 16.99, 'ch-003', 'cc-003', 'active'),
            ('acct-004', 'ACCT-10004', 'credit', 5000.00, 4950.00, 50.00, 99.00, '2025-02-25', 26.99, 'ch-004', 'cc-004', 'delinquent'),
            ('acct-005', 'ACCT-10005', 'credit', 12000.00, 0.00, 12000.00, 0.00, '2025-02-18', 19.99, 'ch-005', 'cc-005', 'active')
        """)

        con.execute("""
            INSERT INTO credit_card_agreements VALUES
            ('agr-001', 'consumer', '2023-01-15', '2028-01-15', 18.99, 95.00, 39.00, 'ch-001', 'inst-001', false),
            ('agr-002', 'consumer', '2022-06-01', '2027-06-01', 22.99, 0.00, 29.00, 'ch-002', 'inst-002', false),
            ('agr-003', 'consumer', '2024-03-10', '2029-03-10', 16.99, 550.00, 39.00, 'ch-003', 'inst-001', false),
            ('agr-004', 'consumer', '2021-11-20', '2026-11-20', 26.99, 0.00, 39.00, 'ch-004', 'inst-003', false),
            ('agr-005', 'commercial', '2023-09-05', '2028-09-05', 19.99, 150.00, 29.00, 'ch-005', 'inst-002', true)
        """)

        logger.info("Seeded DuckDB with mock data")

    def _table_for(self, entity_name: str) -> str:
        """Map entity name to table name."""
        if entity_name in self.table_mapping:
            return self.table_mapping[entity_name]
        # Default: snake_case + pluralize
        import re
        snake = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", entity_name)
        snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", snake).lower()
        return f"{snake}s"

    async def resolve(
        self, entity_name: str, params: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Query DuckDB for matching records."""
        table = self._table_for(entity_name)
        con = duckdb.connect(self.db_path, read_only=True)
        try:
            where_parts = []
            values = []
            for col, val in params.items():
                where_parts.append(f"{col} = ?")
                values.append(val)
            where = " AND ".join(where_parts) if where_parts else "1=1"
            query = f"SELECT * FROM {table} WHERE {where} LIMIT 100"
            result = con.execute(query, values)
            columns = [desc[0] for desc in result.description]
            rows = result.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        except Exception:
            logger.exception("DuckDB query failed for %s", entity_name)
            return []
        finally:
            con.close()

    async def resolve_one(
        self, entity_name: str, record_id: str
    ) -> dict[str, Any] | None:
        rows = await self.resolve(entity_name, {"id": record_id})
        return rows[0] if rows else None

    async def health_check(self) -> bool:
        try:
            con = duckdb.connect(self.db_path, read_only=True)
            con.execute("SELECT 1").fetchone()
            con.close()
            return True
        except Exception:
            return False

    def get_tables(self) -> list[str]:
        """List all tables in the database."""
        con = duckdb.connect(self.db_path, read_only=True)
        try:
            result = con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
            ).fetchall()
            return [r[0] for r in result]
        finally:
            con.close()

    def preview_table(self, table_name: str, limit: int = 20) -> dict:
        """Preview table data and schema."""
        con = duckdb.connect(self.db_path, read_only=True)
        try:
            # Get schema
            columns = con.execute(
                f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name='{table_name}'"
            ).fetchall()
            schema = [{"name": c[0], "type": c[1]} for c in columns]

            # Get sample data
            result = con.execute(f"SELECT * FROM {table_name} LIMIT {limit}")
            col_names = [desc[0] for desc in result.description]
            raw_rows = result.fetchall()
            rows = [dict(zip(col_names, row)) for row in raw_rows]

            # Get count
            count = con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]

            return {
                "table_name": table_name,
                "schema": schema,
                "rows": rows,
                "total_rows": count,
            }
        except Exception:
            logger.exception("DuckDB preview failed for %s", table_name)
            return {"table_name": table_name, "schema": [], "rows": [], "total_rows": 0}
        finally:
            con.close()

    def create_table_from_model(self, entity_name: str, fields: list[dict]) -> str:
        """Auto-generate a DuckDB table from a Pydantic model spec."""
        table = self._table_for(entity_name)
        type_map = {
            "str": "VARCHAR",
            "int": "INTEGER",
            "float": "DOUBLE",
            "bool": "BOOLEAN",
            "str | None": "VARCHAR",
            "int | None": "INTEGER",
            "float | None": "DOUBLE",
            "bool | None": "BOOLEAN",
        }

        col_defs = ["id VARCHAR PRIMARY KEY"]
        for f in fields:
            col_type = type_map.get(f.get("python_type", "str"), "VARCHAR")
            col_defs.append(f"{f['name']} {col_type}")

        ddl = f"CREATE TABLE IF NOT EXISTS {table} (\n  " + ",\n  ".join(col_defs) + "\n)"

        con = duckdb.connect(self.db_path)
        try:
            con.execute(ddl)
        finally:
            con.close()

        self.table_mapping[entity_name] = table
        return ddl
