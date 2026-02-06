"""FIBO ontology integration for EnrichMCP.

This module provides tools to parse the FIBO (Financial Industry
Business Ontology), auto-generate :class:`EnrichModel` classes from
OWL class definitions, configure data-source resolvers, and assemble
domain-specific agents.

Quickstart
----------
::

    from enrichmcp.fibo import (
        FIBOParser,
        FIBOModelGenerator,
        FIBODomainAgent,
        fibo_subclass,
        SnowflakeResolver,
        SnowflakeConfig,
        S3DataLakeResolver,
        S3DataLakeConfig,
        APIRetriever,
        APIRetrieverConfig,
        ResolverRegistry,
    )

    # 1) Parse the ontology
    parser = FIBOParser(filter_modules=["LOAN", "FBC"])
    parser.load_file("prod.ttl")
    ontology = parser.parse()

    # 2) Generate models
    gen = FIBOModelGenerator(ontology, include_classes=["CreditCard", "CreditCardAccount"])
    models = gen.generate()

    # 3) Extend with custom subclass
    ChaseBrandedCard = fibo_subclass(
        "ChaseBrandedCard",
        base=models["CreditCard"],
        extra_fields={
            "reward_program": (str, Field(description="Chase reward program")),
        },
    )

    # 4) Configure resolvers
    registry = ResolverRegistry()
    registry.register("CreditCard", SnowflakeResolver(SnowflakeConfig(
        mcp_server_url="http://localhost:8081",
        database="FIBO_DB",
    )))

    # 5) Build the agent
    agent = FIBODomainAgent(
        name="Credit Card Agent",
        instructions="Query credit card data.",
        models=[models["CreditCard"], ChaseBrandedCard],
        resolvers=registry,
        cache="redis://localhost:6379/0",
    )
    agent.run()
"""

from .agent import FIBODomainAgent
from .generator import FIBOModelGenerator, fibo_subclass
from .parser import (
    FIBOClass,
    FIBOOntology,
    FIBOParser,
    FIBOProperty,
)
from .resolvers import (
    APIRetriever,
    APIRetrieverConfig,
    ResolverBackend,
    ResolverRegistry,
    S3DataLakeConfig,
    S3DataLakeResolver,
    SnowflakeConfig,
    SnowflakeResolver,
)

__all__ = [
    "APIRetriever",
    "APIRetrieverConfig",
    "FIBOClass",
    "FIBODomainAgent",
    "FIBOModelGenerator",
    "FIBOOntology",
    "FIBOParser",
    "FIBOProperty",
    "ResolverBackend",
    "ResolverRegistry",
    "S3DataLakeConfig",
    "S3DataLakeResolver",
    "SnowflakeConfig",
    "SnowflakeResolver",
    "fibo_subclass",
]
