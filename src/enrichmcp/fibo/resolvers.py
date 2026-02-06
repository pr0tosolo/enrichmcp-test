"""Pre-built resolver and retriever configurations for FIBO models.

Provides configurable resolver backends that connect FIBO-generated
:class:`EnrichModel` entities to real data sources via MCP:

- :class:`SnowflakeResolver` -- query Snowflake tables via an MCP server
- :class:`S3DataLakeResolver` -- retrieve records from S3/data-lake via MCP
- :class:`APIRetriever` -- call REST APIs to fetch entity data
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from enrichmcp.entity import EnrichModel

logger = logging.getLogger(__name__)


# ── Base protocol ────────────────────────────────────────────────────


class ResolverBackend(ABC):
    """Abstract interface for data-source resolvers.

    Every resolver must implement :meth:`resolve` which, given an entity
    class and lookup parameters, returns a list of matching records as
    dicts.  The caller (the agent configurator) converts these dicts
    into the appropriate :class:`EnrichModel` instances.
    """

    @abstractmethod
    async def resolve(
        self,
        entity_name: str,
        params: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Fetch records for *entity_name* matching *params*.

        Returns a list of dicts whose keys correspond to model field
        names.
        """

    @abstractmethod
    async def resolve_one(
        self,
        entity_name: str,
        record_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single record by its primary identifier."""

    async def health_check(self) -> bool:
        """Return *True* if the backend is reachable."""
        return True


# ── Snowflake MCP Resolver ───────────────────────────────────────────


@dataclass
class SnowflakeConfig:
    """Connection parameters for a Snowflake MCP server."""

    mcp_server_url: str
    """URL of the Snowflake MCP server (e.g. ``http://localhost:8081``)."""

    database: str
    """Snowflake database name."""

    schema: str = "PUBLIC"
    """Snowflake schema name."""

    warehouse: str | None = None
    """Optional warehouse override."""

    role: str | None = None
    """Optional role override."""

    table_mapping: dict[str, str] = field(default_factory=dict)
    """Map from entity name to Snowflake table name.

    When empty, the entity name is used directly (upper-cased).
    """


class SnowflakeResolver(ResolverBackend):
    """Resolve FIBO entities from Snowflake tables via an MCP server.

    The resolver translates entity lookups into SQL queries routed
    through the Snowflake MCP server. Table and column mapping is
    driven by :class:`SnowflakeConfig`.

    Parameters
    ----------
    config:
        Snowflake connection and mapping configuration.

    Example
    -------
    ::

        sf = SnowflakeResolver(SnowflakeConfig(
            mcp_server_url="http://localhost:8081",
            database="FIBO_DB",
            schema="CARDS",
            table_mapping={"CreditCard": "CREDIT_CARDS"},
        ))

    """

    def __init__(self, config: SnowflakeConfig) -> None:
        self.config = config
        self._client: Any = None

    async def _get_client(self) -> Any:
        """Lazily initialise the MCP client connection."""
        if self._client is None:
            try:
                from fastmcp import Client

                self._client = Client(self.config.mcp_server_url)
            except ImportError:
                raise ImportError(
                    "fastmcp Client is required for SnowflakeResolver"
                )
        return self._client

    def _table_for(self, entity_name: str) -> str:
        """Return the Snowflake table name for an entity."""
        return self.config.table_mapping.get(entity_name, entity_name.upper())

    def _build_query(
        self,
        entity_name: str,
        params: dict[str, Any],
        limit: int = 100,
    ) -> str:
        """Build a SELECT statement for the entity."""
        table = self._table_for(entity_name)
        fqn = f"{self.config.database}.{self.config.schema}.{table}"
        where_clauses: list[str] = []
        for col, val in params.items():
            if isinstance(val, str):
                where_clauses.append(f"{col.upper()} = '{val}'")
            elif val is None:
                where_clauses.append(f"{col.upper()} IS NULL")
            else:
                where_clauses.append(f"{col.upper()} = {val}")
        where = " AND ".join(where_clauses) if where_clauses else "1=1"
        return f"SELECT * FROM {fqn} WHERE {where} LIMIT {limit}"

    async def resolve(
        self,
        entity_name: str,
        params: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Query Snowflake via MCP and return matching rows."""
        client = await self._get_client()
        query = self._build_query(entity_name, params)
        logger.debug("Snowflake query: %s", query)
        try:
            async with client:
                result = await client.call_tool(
                    "query",
                    {"sql": query},
                )
            # Parse the MCP tool response
            if result and hasattr(result, "content"):
                for block in result.content:
                    if hasattr(block, "text"):
                        return json.loads(block.text)  # type: ignore[no-any-return]
            return []
        except Exception:
            logger.exception("Snowflake MCP query failed for %s", entity_name)
            return []

    async def resolve_one(
        self,
        entity_name: str,
        record_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single record from Snowflake by ID."""
        rows = await self.resolve(entity_name, {"id": record_id})
        return rows[0] if rows else None

    async def health_check(self) -> bool:
        """Verify connectivity to the Snowflake MCP server."""
        try:
            client = await self._get_client()
            async with client:
                await client.call_tool("query", {"sql": "SELECT 1"})
            return True
        except Exception:
            logger.exception("Snowflake health check failed")
            return False


# ── S3 Data Lake MCP Resolver ────────────────────────────────────────


@dataclass
class S3DataLakeConfig:
    """Configuration for the S3 Data Lake MCP resolver."""

    mcp_server_url: str
    """URL of the S3/data-lake MCP server."""

    bucket: str
    """S3 bucket name."""

    prefix: str = ""
    """Key prefix (folder path) inside the bucket."""

    file_format: str = "parquet"
    """Expected data file format (``parquet``, ``json``, ``csv``)."""

    path_mapping: dict[str, str] = field(default_factory=dict)
    """Map from entity name to S3 key path.

    When empty the entity name is lower-cased and used as the
    sub-prefix.
    """


class S3DataLakeResolver(ResolverBackend):
    """Resolve FIBO entities from an S3-based data lake via MCP.

    The resolver maps entities to S3 object paths and uses the
    data-lake MCP server to query or list records.

    Parameters
    ----------
    config:
        S3 data-lake configuration.

    Example
    -------
    ::

        s3 = S3DataLakeResolver(S3DataLakeConfig(
            mcp_server_url="http://localhost:8082",
            bucket="fibo-datalake",
            prefix="prod/cards/",
            path_mapping={"CreditCard": "credit_cards/"},
        ))

    """

    def __init__(self, config: S3DataLakeConfig) -> None:
        self.config = config
        self._client: Any = None

    async def _get_client(self) -> Any:
        if self._client is None:
            try:
                from fastmcp import Client

                self._client = Client(self.config.mcp_server_url)
            except ImportError:
                raise ImportError(
                    "fastmcp Client is required for S3DataLakeResolver"
                )
        return self._client

    def _path_for(self, entity_name: str) -> str:
        """Return the S3 path for an entity."""
        sub = self.config.path_mapping.get(entity_name, entity_name.lower())
        prefix = self.config.prefix.rstrip("/")
        return f"{prefix}/{sub}" if prefix else sub

    async def resolve(
        self,
        entity_name: str,
        params: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Query the data lake MCP server for matching records."""
        client = await self._get_client()
        path = self._path_for(entity_name)
        tool_params: dict[str, Any] = {
            "bucket": self.config.bucket,
            "path": path,
            "format": self.config.file_format,
            "filters": params,
        }
        logger.debug("S3 data lake query: %s %s", path, params)
        try:
            async with client:
                result = await client.call_tool("query_data", tool_params)
            if result and hasattr(result, "content"):
                for block in result.content:
                    if hasattr(block, "text"):
                        return json.loads(block.text)  # type: ignore[no-any-return]
            return []
        except Exception:
            logger.exception("S3 data lake query failed for %s", entity_name)
            return []

    async def resolve_one(
        self,
        entity_name: str,
        record_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single record from the data lake."""
        rows = await self.resolve(entity_name, {"id": record_id})
        return rows[0] if rows else None

    async def health_check(self) -> bool:
        """Verify connectivity to the S3 data lake MCP server."""
        try:
            client = await self._get_client()
            async with client:
                await client.call_tool("list_buckets", {})
            return True
        except Exception:
            logger.exception("S3 data lake health check failed")
            return False


# ── API Retriever ────────────────────────────────────────────────────


@dataclass
class APIRetrieverConfig:
    """Configuration for a REST API retriever."""

    base_url: str
    """Base URL of the API (e.g. ``https://api.example.com/v1``)."""

    headers: dict[str, str] = field(default_factory=dict)
    """Default HTTP headers (e.g. ``{"Authorization": "Bearer ..."}``).
    """

    endpoint_mapping: dict[str, str] = field(default_factory=dict)
    """Map from entity name to API endpoint path.

    Example: ``{"CreditCard": "/cards", "CreditCardAccount": "/accounts"}``
    When empty the entity name is kebab-cased as the path.
    """

    timeout: float = 30.0
    """HTTP request timeout in seconds."""


class APIRetriever(ResolverBackend):
    """Resolve FIBO entities by calling a REST API.

    Parameters
    ----------
    config:
        API connection and mapping configuration.

    Example
    -------
    ::

        api = APIRetriever(APIRetrieverConfig(
            base_url="https://cardservice.internal/api/v1",
            headers={"Authorization": "Bearer <token>"},
            endpoint_mapping={"CreditCard": "/cards"},
        ))

    """

    def __init__(self, config: APIRetrieverConfig) -> None:
        self.config = config

    def _endpoint_for(self, entity_name: str) -> str:
        """Return the API endpoint path for an entity."""
        if entity_name in self.config.endpoint_mapping:
            return self.config.endpoint_mapping[entity_name]
        # Default: kebab-case the entity name
        import re as _re

        kebab = _re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", entity_name).lower()
        return f"/{kebab}s"

    def _url(self, entity_name: str) -> str:
        """Build the full URL for an entity."""
        base = self.config.base_url.rstrip("/")
        endpoint = self._endpoint_for(entity_name)
        return f"{base}{endpoint}"

    async def resolve(
        self,
        entity_name: str,
        params: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Call the REST API to fetch matching records."""
        try:
            import httpx
        except ImportError:
            raise ImportError(
                "httpx is required for APIRetriever. "
                "Install it with: pip install httpx"
            )
        url = self._url(entity_name)
        logger.debug("API request: GET %s params=%s", url, params)
        try:
            async with httpx.AsyncClient(
                headers=self.config.headers,
                timeout=self.config.timeout,
            ) as client:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, list):
                    return data
                if isinstance(data, dict) and "results" in data:
                    return data["results"]  # type: ignore[no-any-return]
                if isinstance(data, dict) and "data" in data:
                    return data["data"]  # type: ignore[no-any-return]
                return [data]
        except Exception:
            logger.exception("API request failed for %s", entity_name)
            return []

    async def resolve_one(
        self,
        entity_name: str,
        record_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a single record from the API by ID."""
        try:
            import httpx
        except ImportError:
            raise ImportError(
                "httpx is required for APIRetriever. "
                "Install it with: pip install httpx"
            )
        url = f"{self._url(entity_name)}/{record_id}"
        logger.debug("API request: GET %s", url)
        try:
            async with httpx.AsyncClient(
                headers=self.config.headers,
                timeout=self.config.timeout,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                return resp.json()  # type: ignore[no-any-return]
        except Exception:
            logger.exception("API request failed for %s/%s", entity_name, record_id)
            return None

    async def health_check(self) -> bool:
        """Check API reachability with a lightweight request."""
        try:
            import httpx

            async with httpx.AsyncClient(
                headers=self.config.headers,
                timeout=self.config.timeout,
            ) as client:
                resp = await client.get(self.config.base_url)
                return resp.status_code < 500
        except Exception:
            logger.exception("API health check failed")
            return False


# ── Resolver registry helper ─────────────────────────────────────────


class ResolverRegistry:
    """Registry mapping entity names to their resolver backends.

    Allows assigning different backends per entity and provides a
    unified lookup interface used by the domain agent.

    Example
    -------
    ::

        registry = ResolverRegistry()
        registry.register("CreditCard", snowflake_resolver)
        registry.register("CreditCardAccount", s3_resolver)
        registry.register_default(api_retriever)

    """

    def __init__(self) -> None:
        self._resolvers: dict[str, ResolverBackend] = {}
        self._default: ResolverBackend | None = None

    def register(self, entity_name: str, resolver: ResolverBackend) -> None:
        """Assign a specific resolver for *entity_name*."""
        self._resolvers[entity_name] = resolver

    def register_default(self, resolver: ResolverBackend) -> None:
        """Set the fallback resolver used when no entity-specific one is registered."""
        self._default = resolver

    def get(self, entity_name: str) -> ResolverBackend | None:
        """Return the resolver for *entity_name*, or the default."""
        return self._resolvers.get(entity_name, self._default)

    def entities(self) -> list[str]:
        """Return entity names with explicitly registered resolvers."""
        return list(self._resolvers.keys())

    async def health_check_all(self) -> dict[str, bool]:
        """Run health checks on every registered resolver."""
        results: dict[str, bool] = {}
        seen: set[int] = set()
        for name, resolver in self._resolvers.items():
            rid = id(resolver)
            if rid not in seen:
                seen.add(rid)
                results[name] = await resolver.health_check()
        if self._default and id(self._default) not in seen:
            results["__default__"] = await self._default.health_check()
        return results
