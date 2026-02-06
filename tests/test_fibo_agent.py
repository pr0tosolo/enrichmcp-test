"""Tests for the FIBO domain agent configurator."""

from __future__ import annotations

import io
import textwrap

import pytest
from pydantic import Field

from enrichmcp.app import EnrichMCP
from enrichmcp.cache import MemoryCache, RedisCache
from enrichmcp.entity import EnrichModel
from enrichmcp.fibo.agent import FIBODomainAgent
from enrichmcp.fibo.generator import FIBOModelGenerator, fibo_subclass
from enrichmcp.fibo.parser import FIBOParser
from enrichmcp.fibo.resolvers import (
    ResolverBackend,
    ResolverRegistry,
)


# ── Minimal ontology ─────────────────────────────────────────────────

MINI_TTL = textwrap.dedent("""\
    @prefix owl:  <http://www.w3.org/2002/07/owl#> .
    @prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
    @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
    @prefix ex: <https://spec.edmcouncil.org/fibo/ontology/TEST/Agent/> .

    ex:CreditCard
        a owl:Class ;
        rdfs:label "credit card" ;
        skos:definition "Card for borrowing funds." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:isActive ;
            owl:onDataRange xsd:boolean ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] .

    ex:isActive a owl:DatatypeProperty ;
        rdfs:label "is active" .
""")


class MockResolver(ResolverBackend):
    """Test resolver that returns canned data."""

    def __init__(self) -> None:
        self._data: dict[str, list[dict]] = {
            "CreditCard": [
                {"is_active": True, "fibo_uri": "test:1"},
                {"is_active": False, "fibo_uri": "test:2"},
            ],
        }

    async def resolve(self, entity_name: str, params: dict) -> list[dict]:
        return self._data.get(entity_name, [])

    async def resolve_one(self, entity_name: str, record_id: str) -> dict | None:
        rows = self._data.get(entity_name, [])
        for r in rows:
            if r.get("fibo_uri") == record_id:
                return r
        return None


@pytest.fixture
def fibo_models() -> dict[str, type[EnrichModel]]:
    parser = FIBOParser()
    parser.load_stream(io.BytesIO(MINI_TTL.encode()), fmt="turtle")
    ontology = parser.parse()
    gen = FIBOModelGenerator(ontology, include_classes=["CreditCard"])
    return gen.generate()


# ── Agent tests ──────────────────────────────────────────────────────


class TestFIBODomainAgent:
    def test_build_creates_app(self, fibo_models: dict) -> None:
        registry = ResolverRegistry()
        registry.register("CreditCard", MockResolver())

        agent = FIBODomainAgent(
            name="Test Agent",
            instructions="Test agent for credit cards.",
            models=[fibo_models["CreditCard"]],
            resolvers=registry,
        )
        app = agent.build()
        assert isinstance(app, EnrichMCP)
        assert "CreditCard" in app.entities

    def test_build_registers_tools(self, fibo_models: dict) -> None:
        registry = ResolverRegistry()
        registry.register("CreditCard", MockResolver())

        agent = FIBODomainAgent(
            name="Test Agent",
            instructions="Test.",
            models=[fibo_models["CreditCard"]],
            resolvers=registry,
        )
        app = agent.build()
        # Should have list and get tools
        tool_names = list(app.resources.keys())
        assert any("list_credit_card" in t for t in tool_names)
        assert any("get_credit_card" in t for t in tool_names)

    def test_cache_none_gives_memory(self) -> None:
        cache = FIBODomainAgent._build_cache(None)
        assert isinstance(cache, MemoryCache)

    def test_cache_true_gives_memory(self) -> None:
        cache = FIBODomainAgent._build_cache(True)
        assert isinstance(cache, MemoryCache)

    def test_cache_false_gives_memory(self) -> None:
        cache = FIBODomainAgent._build_cache(False)
        assert isinstance(cache, MemoryCache)

    def test_cache_custom_backend(self) -> None:
        custom = MemoryCache()
        cache = FIBODomainAgent._build_cache(custom)
        assert cache is custom

    def test_app_property_before_build(self) -> None:
        agent = FIBODomainAgent(
            name="Test",
            instructions="Test.",
            models=[],
        )
        with pytest.raises(RuntimeError, match="build"):
            _ = agent.app

    def test_app_property_after_build(self, fibo_models: dict) -> None:
        agent = FIBODomainAgent(
            name="Test",
            instructions="Test.",
            models=[fibo_models["CreditCard"]],
        )
        agent.build()
        assert isinstance(agent.app, EnrichMCP)

    def test_no_resolver_skips_tools(self, fibo_models: dict) -> None:
        """Models without resolvers should still be entities but have no resolver tools."""
        agent = FIBODomainAgent(
            name="Test",
            instructions="Test.",
            models=[fibo_models["CreditCard"]],
            # No resolvers registered
        )
        app = agent.build()
        assert "CreditCard" in app.entities
        # Only the built-in explore tool should exist (no list/get tools)
        non_explore_tools = [
            k for k in app.resources.keys() if "explore" not in k
        ]
        assert len(non_explore_tools) == 0

    def test_with_custom_subclass(self, fibo_models: dict) -> None:
        Child = fibo_subclass(
            "PremiumCard",
            base=fibo_models["CreditCard"],
            extra_fields={
                "tier": (str, Field(description="Card tier")),
            },
            description="A premium credit card.",
        )
        registry = ResolverRegistry()
        registry.register("CreditCard", MockResolver())
        registry.register("PremiumCard", MockResolver())

        agent = FIBODomainAgent(
            name="Test",
            instructions="Test.",
            models=[fibo_models["CreditCard"], Child],
            resolvers=registry,
        )
        app = agent.build()
        assert "CreditCard" in app.entities
        assert "PremiumCard" in app.entities


# ── Integration test: full workflow ──────────────────────────────────


class TestFullWorkflow:
    def test_parse_generate_subclass_agent(self) -> None:
        """End-to-end: parse → generate → subclass → agent build."""
        # Parse
        parser = FIBOParser()
        parser.load_stream(io.BytesIO(MINI_TTL.encode()), fmt="turtle")
        ontology = parser.parse()

        # Generate
        gen = FIBOModelGenerator(ontology, include_classes=["CreditCard"])
        models = gen.generate()
        assert "CreditCard" in models

        # Subclass
        Chase = fibo_subclass(
            "ChaseCard",
            base=models["CreditCard"],
            extra_fields={
                "rewards": (str, Field(description="Rewards program")),
            },
            description="Chase branded card.",
        )

        # Build agent
        registry = ResolverRegistry()
        registry.register("CreditCard", MockResolver())
        registry.register("ChaseCard", MockResolver())

        agent = FIBODomainAgent(
            name="Integration Test Agent",
            instructions="Full workflow test.",
            models=[models["CreditCard"], Chase],
            resolvers=registry,
            cache=True,
        )
        app = agent.build()
        assert isinstance(app, EnrichMCP)
        assert len(app.entities) == 2
