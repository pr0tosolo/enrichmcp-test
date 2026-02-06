"""FIBO Credit Cards Example.

Demonstrates the full FIBO-to-EnrichMCP workflow:

1. Parse a FIBO ontology file to extract financial class definitions
2. Auto-generate EnrichModel classes from the ontology
3. Create custom subclasses with domain-specific fields
4. Configure resolvers (Snowflake, S3 data lake, API)
5. Assemble and run a domain-specific agent with Redis caching

Usage
-----
    # With a local FIBO ontology file:
    python app.py --ontology /path/to/prod.ttl

    # With a minimal in-memory ontology (for demo purposes):
    python app.py --demo
"""

from __future__ import annotations

import argparse
import sys
import textwrap

from pydantic import Field

from enrichmcp.fibo import (
    APIRetriever,
    APIRetrieverConfig,
    FIBODomainAgent,
    FIBOModelGenerator,
    FIBOParser,
    ResolverRegistry,
    S3DataLakeConfig,
    S3DataLakeResolver,
    SnowflakeConfig,
    SnowflakeResolver,
    fibo_subclass,
)


# ── Demo ontology (minimal Turtle for self-contained example) ────────

DEMO_ONTOLOGY_TTL = textwrap.dedent("""\
    @prefix owl:  <http://www.w3.org/2002/07/owl#> .
    @prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
    @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
    @prefix fibo-loan-spc-crd: <https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/> .
    @prefix fibo-fbc-pas-caa: <https://spec.edmcouncil.org/fibo/ontology/FBC/ProductsAndServices/ClientsAndAccounts/> .
    @prefix fibo-fbc-fi-fi: <https://spec.edmcouncil.org/fibo/ontology/FBC/FinancialInstruments/FinancialInstruments/> .
    @prefix cmns-doc: <https://www.omg.org/spec/Commons/Documents/> .
    @prefix cmns-dt:  <https://www.omg.org/spec/Commons/DatesAndTimes/> .
    @prefix cmns-cls: <https://www.omg.org/spec/Commons/Classifiers/> .

    # ── Base class: PaymentCard ──────────────────────────────────
    fibo-loan-spc-crd:PaymentCard
        a owl:Class ;
        rdfs:label "payment card" ;
        skos:definition "A card issued by a financial services provider that enables the cardholder to access funds or credit." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty fibo-loan-spc-crd:hasPrimaryAccountNumber ;
            owl:onClass fibo-loan-spc-crd:PrimaryCardAccountNumber ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty cmns-dt:hasExpirationDate ;
            owl:onClass fibo-loan-spc-crd:CardExpirationDate ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty fibo-loan-spc-crd:hasCardVerificationCode ;
            owl:onClass fibo-loan-spc-crd:CardVerificationCodeValue ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] .

    # ── CreditCard (subclass of PaymentCard) ─────────────────────
    fibo-loan-spc-crd:CreditCard
        a owl:Class ;
        rdfs:subClassOf fibo-loan-spc-crd:PaymentCard ;
        rdfs:label "credit card" ;
        skos:definition "Card issued by a financial service provider that enables the cardholder to borrow funds." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty cmns-cls:isClassifiedBy ;
            owl:someValuesFrom fibo-loan-spc-crd:CreditCardProduct
        ] .

    # ── DebitCard (subclass of PaymentCard) ──────────────────────
    fibo-loan-spc-crd:DebitCard
        a owl:Class ;
        rdfs:subClassOf fibo-loan-spc-crd:PaymentCard ;
        rdfs:label "debit card" ;
        skos:definition "Card that enables the cardholder to access funds directly from a deposit account." ;
        owl:disjointWith fibo-loan-spc-crd:CreditCard .

    # ── CreditCardAccount ────────────────────────────────────────
    fibo-loan-spc-crd:CreditCardAccount
        a owl:Class ;
        rdfs:label "credit card account" ;
        skos:definition "Account whose terms are defined in a credit card agreement." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty fibo-fbc-pas-caa:hasPaymentDueDate ;
            owl:someValuesFrom fibo-fbc-pas-caa:PaymentDueDate
        ] ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty fibo-fbc-pas-caa:hasBalance ;
            owl:onDataRange xsd:decimal ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] .

    # ── CreditCardNetwork (named individuals) ────────────────────
    fibo-loan-spc-crd:CreditCardNetwork
        a owl:Class ;
        rdfs:label "credit card network" ;
        skos:definition "Payment processing network that handles credit card transactions." .

    fibo-loan-spc-crd:VisaNetwork
        a owl:NamedIndividual, fibo-loan-spc-crd:CreditCardNetwork ;
        rdfs:label "Visa network" ;
        skos:definition "The Visa payment network." .

    fibo-loan-spc-crd:MastercardNetwork
        a owl:NamedIndividual, fibo-loan-spc-crd:CreditCardNetwork ;
        rdfs:label "Mastercard network" ;
        skos:definition "The Mastercard payment network." .

    # ── Supporting classes (stubs for restriction ranges) ─────────
    fibo-loan-spc-crd:PrimaryCardAccountNumber a owl:Class ;
        rdfs:label "primary card account number" ;
        skos:definition "The PAN associated with a payment card." .

    fibo-loan-spc-crd:CardExpirationDate a owl:Class ;
        rdfs:label "card expiration date" ;
        skos:definition "The expiration date printed on a payment card." .

    fibo-loan-spc-crd:CardVerificationCodeValue a owl:Class ;
        rdfs:label "card verification code value" ;
        skos:definition "The CVV/CVC code on a payment card." .

    fibo-loan-spc-crd:CreditCardProduct a owl:Class ;
        rdfs:label "credit card product" ;
        skos:definition "A type of credit card offering." .

    fibo-fbc-pas-caa:PaymentDueDate a owl:Class ;
        rdfs:label "payment due date" ;
        skos:definition "The date by which a payment is due." .

    # ── Properties (global definitions) ──────────────────────────
    fibo-loan-spc-crd:hasPrimaryAccountNumber a owl:ObjectProperty ;
        rdfs:label "has primary account number" .

    fibo-loan-spc-crd:hasCardVerificationCode a owl:ObjectProperty ;
        rdfs:label "has card verification code" .

    fibo-loan-spc-crd:hasCreditCardNetwork a owl:ObjectProperty ;
        rdfs:range fibo-loan-spc-crd:CreditCardNetwork ;
        rdfs:label "has credit card network" .

    fibo-fbc-pas-caa:hasPaymentDueDate a owl:ObjectProperty ;
        rdfs:label "has payment due date" .

    fibo-fbc-pas-caa:hasBalance a owl:DatatypeProperty ;
        rdfs:label "has balance" .

    cmns-dt:hasExpirationDate a owl:ObjectProperty ;
        rdfs:label "has expiration date" .

    cmns-cls:isClassifiedBy a owl:ObjectProperty ;
        rdfs:label "is classified by" .
""")


def build_demo_agent() -> FIBODomainAgent:
    """Build a demo agent using the minimal in-memory ontology."""
    import io

    # Step 1: Parse the demo ontology
    parser = FIBOParser(filter_modules=["LOAN", "FBC"])
    parser.load_stream(io.BytesIO(DEMO_ONTOLOGY_TTL.encode()), fmt="turtle")
    ontology = parser.parse()

    print(f"Parsed {len(ontology.classes)} classes from demo ontology")
    for name, cls in sorted(ontology.class_by_name.items()):
        print(f"  - {name}: {cls.label} ({len(cls.properties)} properties)")

    # Step 2: Generate EnrichModel classes
    generator = FIBOModelGenerator(
        ontology,
        include_classes=[
            "CreditCard",
            "DebitCard",
            "CreditCardAccount",
            "CreditCardNetwork",
            "PaymentCard",
        ],
    )
    models = generator.generate()

    print(f"\nGenerated {len(models)} EnrichModel classes:")
    for name, model_cls in sorted(models.items()):
        print(f"  - {name}: {model_cls.__doc__[:60]}...")

    # Step 3: Create a custom subclass (Chase branded card)
    ChaseBrandedCard = fibo_subclass(
        "ChaseBrandedCard",
        base=models["CreditCard"],
        extra_fields={
            "reward_program": (
                str,
                Field(description="Chase reward program name (e.g. Ultimate Rewards)"),
            ),
            "annual_fee": (
                float | None,
                Field(default=None, description="Annual fee in USD"),
            ),
            "signup_bonus_points": (
                int | None,
                Field(default=None, description="Signup bonus points offered"),
            ),
        },
        description="A Chase-branded credit card with Chase-specific reward properties.",
    )

    print(f"\nCreated custom subclass: {ChaseBrandedCard.__name__}")
    print(f"  Base: {ChaseBrandedCard.__bases__[0].__name__}")

    # Step 4: Configure resolvers
    registry = ResolverRegistry()

    # Snowflake for CreditCard lookups
    registry.register(
        "CreditCard",
        SnowflakeResolver(
            SnowflakeConfig(
                mcp_server_url="http://localhost:8081",
                database="FIBO_DB",
                schema="CARDS",
                table_mapping={"CreditCard": "CREDIT_CARDS"},
            )
        ),
    )

    # S3 data lake for CreditCardAccount
    registry.register(
        "CreditCardAccount",
        S3DataLakeResolver(
            S3DataLakeConfig(
                mcp_server_url="http://localhost:8082",
                bucket="fibo-datalake",
                prefix="prod/cards/",
                path_mapping={"CreditCardAccount": "accounts/"},
            )
        ),
    )

    # API for Chase branded cards
    registry.register(
        "ChaseBrandedCard",
        APIRetriever(
            APIRetrieverConfig(
                base_url="https://api.chase.internal/v1",
                headers={"Authorization": "Bearer <token>"},
                endpoint_mapping={"ChaseBrandedCard": "/branded-cards"},
            )
        ),
    )

    print("\nConfigured resolvers:")
    for entity in registry.entities():
        print(f"  - {entity}")

    # Step 5: Build the domain agent
    agent = FIBODomainAgent(
        name="Credit Card Agent",
        instructions=(
            "An AI agent for querying credit card data from the FIBO ontology. "
            "Supports CreditCard, DebitCard, CreditCardAccount, and Chase-branded cards. "
            "Data is resolved from Snowflake (cards), S3 data lake (accounts), "
            "and REST API (Chase branded products)."
        ),
        models=[
            models["CreditCard"],
            models["DebitCard"],
            models["CreditCardAccount"],
            ChaseBrandedCard,
        ],
        resolvers=registry,
        # Use in-memory cache for demo; pass a Redis URL for production:
        # cache="redis://localhost:6379/0",
        cache=True,
    )

    print("\nDomain agent configured successfully!")
    return agent


def build_file_agent(ontology_path: str) -> FIBODomainAgent:
    """Build an agent from a real FIBO ontology file."""
    # Step 1: Parse the ontology
    parser = FIBOParser(filter_modules=["LOAN", "FBC"])
    parser.load_file(ontology_path)
    ontology = parser.parse()

    print(f"Parsed {len(ontology.classes)} classes from {ontology_path}")

    # Step 2: Generate models for card-related classes
    card_classes = ontology.search("card")
    print(f"Found {len(card_classes)} card-related classes")

    generator = FIBOModelGenerator(
        ontology,
        include_classes=[cls.uri for cls in card_classes],
    )
    models = generator.generate()
    print(f"Generated {len(models)} models")

    # Step 3: Build agent with API retriever as default
    registry = ResolverRegistry()
    registry.register_default(
        APIRetriever(
            APIRetrieverConfig(
                base_url="http://localhost:8080/api/v1",
            )
        )
    )

    agent = FIBODomainAgent(
        name="FIBO Card Agent",
        instructions="Agent for querying FIBO card-related financial data.",
        models=list(models.values()),
        resolvers=registry,
        cache=True,
    )
    return agent


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(description="FIBO Credit Cards Example")
    parser.add_argument(
        "--ontology",
        type=str,
        help="Path to a FIBO ontology file (.ttl, .rdf)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run with a minimal in-memory ontology for demonstration",
    )
    args = parser.parse_args()

    if args.demo:
        agent = build_demo_agent()
    elif args.ontology:
        agent = build_file_agent(args.ontology)
    else:
        print("Specify --demo or --ontology <path>. Use --help for details.")
        sys.exit(1)

    print("\nStarting MCP server...")
    agent.run()


if __name__ == "__main__":
    main()
