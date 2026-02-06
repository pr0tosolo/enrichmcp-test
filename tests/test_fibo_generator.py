"""Tests for the FIBO EnrichModel generator."""

from __future__ import annotations

import io
import textwrap

import pytest
from pydantic import Field

from enrichmcp.entity import EnrichModel
from enrichmcp.fibo.generator import FIBOModelGenerator, fibo_subclass
from enrichmcp.fibo.parser import FIBOOntology, FIBOParser

# ── Minimal test ontology ────────────────────────────────────────────

MINI_TTL = textwrap.dedent("""\
    @prefix owl:  <http://www.w3.org/2002/07/owl#> .
    @prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
    @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
    @prefix ex: <https://spec.edmcouncil.org/fibo/ontology/TEST/Example/> .

    ex:FinancialInstrument
        a owl:Class ;
        rdfs:label "financial instrument" ;
        skos:definition "A written contract giving rise to a financial asset." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:isDenominatedIn ;
            owl:someValuesFrom ex:Currency
        ] ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:isNegotiable ;
            owl:onDataRange xsd:boolean ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] .

    ex:PaymentCard
        a owl:Class ;
        rdfs:subClassOf ex:FinancialInstrument ;
        rdfs:label "payment card" ;
        skos:definition "A card for making payments." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:hasPAN ;
            owl:onClass ex:PAN ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] .

    ex:CreditCard
        a owl:Class ;
        rdfs:subClassOf ex:PaymentCard ;
        rdfs:label "credit card" ;
        skos:definition "Card for borrowing funds from a financial provider." .

    ex:Currency a owl:Class ;
        rdfs:label "currency" ;
        skos:definition "A medium of exchange." .

    ex:PAN a owl:Class ;
        rdfs:label "primary account number" ;
        skos:definition "Card PAN." .

    ex:isDenominatedIn a owl:ObjectProperty ;
        rdfs:label "is denominated in" .

    ex:isNegotiable a owl:DatatypeProperty ;
        rdfs:label "is negotiable" .

    ex:hasPAN a owl:ObjectProperty ;
        rdfs:label "has PAN" .
""")


@pytest.fixture
def ontology() -> FIBOOntology:
    parser = FIBOParser()
    parser.load_stream(io.BytesIO(MINI_TTL.encode()), fmt="turtle")
    return parser.parse()


# ── Generator tests ──────────────────────────────────────────────────


class TestFIBOModelGenerator:
    def test_generate_all(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        assert "CreditCard" in models
        assert "PaymentCard" in models
        assert "FinancialInstrument" in models

    def test_generated_models_are_enrich_models(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        for model_cls in models.values():
            assert issubclass(model_cls, EnrichModel)

    def test_class_has_docstring(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        assert models["CreditCard"].__doc__ is not None
        assert "borrowing" in models["CreditCard"].__doc__.lower()

    def test_include_classes_filter(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology, include_classes=["CreditCard"])
        models = gen.generate()
        assert "CreditCard" in models
        assert "FinancialInstrument" not in models

    def test_generate_single(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        model = gen.generate_single("CreditCard")
        assert model.__name__ == "CreditCard"
        assert issubclass(model, EnrichModel)

    def test_generate_single_missing(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        with pytest.raises(KeyError):
            gen.generate_single("NonExistent")

    def test_fibo_uri_field(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        cc = models["CreditCard"]
        assert "fibo_uri" in cc.model_fields

    def test_datatype_field(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        fi = models["FinancialInstrument"]
        fields = fi.model_fields
        # The isNegotiable restriction should produce a bool field
        assert "is_negotiable" in fields

    def test_inheritance_chain(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        cc = models["CreditCard"]
        pc = models["PaymentCard"]
        # CreditCard should be a subclass of PaymentCard
        assert issubclass(cc, pc)

    def test_models_property(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        gen.generate()
        assert len(gen.models) > 0


# ── Subclass tests ───────────────────────────────────────────────────


class TestFIBOSubclass:
    def test_basic_subclass(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        ChaseBranded = fibo_subclass(
            "ChaseBranded",
            base=models["CreditCard"],
            description="Chase branded card.",
        )
        assert ChaseBranded.__name__ == "ChaseBranded"
        assert issubclass(ChaseBranded, models["CreditCard"])

    def test_subclass_with_extra_fields(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        ChaseBranded = fibo_subclass(
            "ChaseBranded",
            base=models["CreditCard"],
            extra_fields={
                "reward_program": (
                    str,
                    Field(description="Chase reward program"),
                ),
                "annual_fee": (
                    float | None,
                    Field(default=None, description="Annual fee"),
                ),
            },
            description="Chase branded card with rewards.",
        )
        assert "reward_program" in ChaseBranded.model_fields
        assert "annual_fee" in ChaseBranded.model_fields

    def test_subclass_by_string_name(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        child = fibo_subclass(
            "ChildCard",
            base="CreditCard",
            generated_models=models,
            description="A child card.",
        )
        assert issubclass(child, models["CreditCard"])

    def test_subclass_string_name_missing(self) -> None:
        with pytest.raises(ValueError, match="Cannot resolve"):
            fibo_subclass("Bad", base="NonExistent", description="nope")

    def test_subclass_inherits_parent_fields(self, ontology: FIBOOntology) -> None:
        gen = FIBOModelGenerator(ontology)
        models = gen.generate()
        child = fibo_subclass(
            "ChildCard",
            base=models["CreditCard"],
            extra_fields={
                "custom_field": (str, Field(description="Custom")),
            },
            description="Child.",
        )
        # Should have both parent's fibo_uri and the custom field
        assert "fibo_uri" in child.model_fields
        assert "custom_field" in child.model_fields
