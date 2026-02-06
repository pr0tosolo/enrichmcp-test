"""Tests for FIBO resolver backends."""

from __future__ import annotations

import pytest

from enrichmcp.fibo.resolvers import (
    APIRetriever,
    APIRetrieverConfig,
    ResolverBackend,
    ResolverRegistry,
    S3DataLakeConfig,
    S3DataLakeResolver,
    SnowflakeConfig,
    SnowflakeResolver,
)


# ── Mock resolver for testing ────────────────────────────────────────


class MockResolver(ResolverBackend):
    """In-memory resolver for testing."""

    def __init__(self, data: dict[str, list[dict]] | None = None) -> None:
        self._data = data or {}

    async def resolve(self, entity_name: str, params: dict) -> list[dict]:
        rows = self._data.get(entity_name, [])
        if params:
            return [
                r
                for r in rows
                if all(r.get(k) == v for k, v in params.items())
            ]
        return rows

    async def resolve_one(self, entity_name: str, record_id: str) -> dict | None:
        rows = self._data.get(entity_name, [])
        for r in rows:
            if str(r.get("id")) == str(record_id):
                return r
        return None

    async def health_check(self) -> bool:
        return True


# ── ResolverRegistry tests ───────────────────────────────────────────


class TestResolverRegistry:
    def test_register_and_get(self) -> None:
        registry = ResolverRegistry()
        mock = MockResolver()
        registry.register("CreditCard", mock)
        assert registry.get("CreditCard") is mock

    def test_get_returns_default(self) -> None:
        registry = ResolverRegistry()
        default = MockResolver()
        registry.register_default(default)
        assert registry.get("Unknown") is default

    def test_get_returns_none_without_default(self) -> None:
        registry = ResolverRegistry()
        assert registry.get("Unknown") is None

    def test_entities_list(self) -> None:
        registry = ResolverRegistry()
        registry.register("A", MockResolver())
        registry.register("B", MockResolver())
        assert sorted(registry.entities()) == ["A", "B"]

    @pytest.mark.asyncio
    async def test_health_check_all(self) -> None:
        registry = ResolverRegistry()
        registry.register("A", MockResolver())
        registry.register_default(MockResolver())
        results = await registry.health_check_all()
        assert results["A"] is True
        assert results["__default__"] is True


# ── MockResolver behavior tests ──────────────────────────────────────


class TestMockResolver:
    @pytest.mark.asyncio
    async def test_resolve_returns_all(self) -> None:
        data = {"Card": [{"id": "1", "name": "Visa"}, {"id": "2", "name": "MC"}]}
        resolver = MockResolver(data)
        rows = await resolver.resolve("Card", {})
        assert len(rows) == 2

    @pytest.mark.asyncio
    async def test_resolve_with_filter(self) -> None:
        data = {"Card": [{"id": "1", "name": "Visa"}, {"id": "2", "name": "MC"}]}
        resolver = MockResolver(data)
        rows = await resolver.resolve("Card", {"name": "Visa"})
        assert len(rows) == 1
        assert rows[0]["name"] == "Visa"

    @pytest.mark.asyncio
    async def test_resolve_one(self) -> None:
        data = {"Card": [{"id": "1", "name": "Visa"}]}
        resolver = MockResolver(data)
        row = await resolver.resolve_one("Card", "1")
        assert row is not None
        assert row["name"] == "Visa"

    @pytest.mark.asyncio
    async def test_resolve_one_missing(self) -> None:
        resolver = MockResolver()
        row = await resolver.resolve_one("Card", "999")
        assert row is None


# ── Snowflake resolver config tests ──────────────────────────────────


class TestSnowflakeResolver:
    def test_config_defaults(self) -> None:
        cfg = SnowflakeConfig(
            mcp_server_url="http://localhost:8081",
            database="DB",
        )
        assert cfg.schema == "PUBLIC"
        assert cfg.warehouse is None

    def test_table_mapping(self) -> None:
        cfg = SnowflakeConfig(
            mcp_server_url="http://localhost:8081",
            database="DB",
            table_mapping={"CreditCard": "CREDIT_CARDS"},
        )
        resolver = SnowflakeResolver(cfg)
        assert resolver._table_for("CreditCard") == "CREDIT_CARDS"
        assert resolver._table_for("DebitCard") == "DEBITCARD"

    def test_build_query(self) -> None:
        cfg = SnowflakeConfig(
            mcp_server_url="http://localhost:8081",
            database="FIBO",
            schema="CARDS",
        )
        resolver = SnowflakeResolver(cfg)
        query = resolver._build_query("CreditCard", {"status": "active"})
        assert "FIBO.CARDS.CREDITCARD" in query
        assert "STATUS = 'active'" in query


# ── S3 Data Lake resolver config tests ───────────────────────────────


class TestS3DataLakeResolver:
    def test_config_defaults(self) -> None:
        cfg = S3DataLakeConfig(
            mcp_server_url="http://localhost:8082",
            bucket="my-bucket",
        )
        assert cfg.file_format == "parquet"
        assert cfg.prefix == ""

    def test_path_mapping(self) -> None:
        cfg = S3DataLakeConfig(
            mcp_server_url="http://localhost:8082",
            bucket="b",
            prefix="data/",
            path_mapping={"Card": "cards/"},
        )
        resolver = S3DataLakeResolver(cfg)
        assert resolver._path_for("Card") == "data/cards/"
        assert resolver._path_for("Other") == "data/other"


# ── API Retriever config tests ───────────────────────────────────────


class TestAPIRetriever:
    def test_config_defaults(self) -> None:
        cfg = APIRetrieverConfig(base_url="https://api.example.com")
        assert cfg.timeout == 30.0
        assert cfg.headers == {}

    def test_endpoint_mapping(self) -> None:
        cfg = APIRetrieverConfig(
            base_url="https://api.example.com",
            endpoint_mapping={"CreditCard": "/cards"},
        )
        retriever = APIRetriever(cfg)
        assert retriever._endpoint_for("CreditCard") == "/cards"

    def test_endpoint_auto_kebab(self) -> None:
        cfg = APIRetrieverConfig(base_url="https://api.example.com")
        retriever = APIRetriever(cfg)
        assert retriever._endpoint_for("CreditCard") == "/credit-cards"
        assert retriever._endpoint_for("PaymentCard") == "/payment-cards"

    def test_url_construction(self) -> None:
        cfg = APIRetrieverConfig(
            base_url="https://api.example.com/v1",
            endpoint_mapping={"Card": "/cards"},
        )
        retriever = APIRetriever(cfg)
        assert retriever._url("Card") == "https://api.example.com/v1/cards"
