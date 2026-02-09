"""Resolver configuration service.

Manages resolver assignments per entity and provides testing
capabilities for the Agent Config UI.
"""

from __future__ import annotations

import logging
from typing import Any

from .duckdb_resolver import DuckDBResolver

logger = logging.getLogger(__name__)

# Resolver type metadata for the UI
RESOLVER_TYPES = [
    {
        "type": "duckdb",
        "label": "DuckDB (Local)",
        "description": "Local DuckDB database for development and testing.",
        "config_schema": {
            "db_path": {"type": "string", "label": "Database Path", "required": False},
            "table_name": {"type": "string", "label": "Table Name", "required": True},
        },
    },
    {
        "type": "snowflake",
        "label": "Snowflake MCP",
        "description": "Query Snowflake tables via an MCP server.",
        "config_schema": {
            "mcp_server_url": {"type": "string", "label": "MCP Server URL", "required": True},
            "database": {"type": "string", "label": "Database", "required": True},
            "schema": {"type": "string", "label": "Schema", "default": "PUBLIC"},
            "warehouse": {"type": "string", "label": "Warehouse", "required": False},
            "table_name": {"type": "string", "label": "Table Name", "required": True},
        },
    },
    {
        "type": "s3",
        "label": "S3 Data Lake",
        "description": "Retrieve records from S3/data-lake via MCP.",
        "config_schema": {
            "mcp_server_url": {"type": "string", "label": "MCP Server URL", "required": True},
            "bucket": {"type": "string", "label": "S3 Bucket", "required": True},
            "prefix": {"type": "string", "label": "Key Prefix", "required": False},
            "file_format": {"type": "string", "label": "File Format", "default": "parquet"},
        },
    },
    {
        "type": "api",
        "label": "REST API",
        "description": "Fetch entity data from a REST API endpoint.",
        "config_schema": {
            "base_url": {"type": "string", "label": "Base URL", "required": True},
            "endpoint": {"type": "string", "label": "Endpoint Path", "required": True},
            "auth_header": {"type": "string", "label": "Authorization Header", "required": False},
            "timeout": {"type": "number", "label": "Timeout (seconds)", "default": 30},
        },
    },
]


class ResolverService:
    """Manage resolver configurations and provide testing."""

    def __init__(self) -> None:
        self._configs: dict[str, dict] = {}  # entity_name -> config
        self._duckdb = DuckDBResolver()

    @property
    def duckdb(self) -> DuckDBResolver:
        return self._duckdb

    def get_types(self) -> list[dict]:
        """Return available resolver types with their config schemas."""
        return RESOLVER_TYPES

    def configure(
        self,
        entity_name: str,
        resolver_type: str,
        config: dict,
        field_mapping: dict[str, str] | None = None,
    ) -> dict:
        """Save resolver configuration for an entity."""
        self._configs[entity_name] = {
            "entity_name": entity_name,
            "resolver_type": resolver_type,
            "config": config,
            "field_mapping": field_mapping or {},
            "is_configured": True,
        }

        # If DuckDB, update table mapping
        if resolver_type == "duckdb" and "table_name" in config:
            self._duckdb.table_mapping[entity_name] = config["table_name"]

        return self._configs[entity_name]

    def get_config(self, entity_name: str) -> dict | None:
        """Get current resolver config for an entity."""
        return self._configs.get(entity_name)

    def get_all_configs(self) -> dict[str, dict]:
        """Get all resolver configurations."""
        return dict(self._configs)

    async def test_resolver(self, entity_name: str) -> dict:
        """Test resolver connectivity and return sample data."""
        cfg = self._configs.get(entity_name)
        if not cfg:
            return {
                "entity_name": entity_name,
                "success": False,
                "message": "No resolver configured for this entity.",
                "sample_data": [],
                "row_count": 0,
            }

        if cfg["resolver_type"] == "duckdb":
            try:
                rows = await self._duckdb.resolve(entity_name, {})
                return {
                    "entity_name": entity_name,
                    "success": True,
                    "message": f"Successfully queried {len(rows)} rows.",
                    "sample_data": rows[:5],
                    "row_count": len(rows),
                }
            except Exception as e:
                return {
                    "entity_name": entity_name,
                    "success": False,
                    "message": str(e),
                    "sample_data": [],
                    "row_count": 0,
                }
        else:
            # For non-DuckDB resolvers, just validate config
            return {
                "entity_name": entity_name,
                "success": True,
                "message": f"{cfg['resolver_type']} resolver configured (not tested in dev mode).",
                "sample_data": [],
                "row_count": 0,
            }
