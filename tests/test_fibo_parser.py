"""Tests for the FIBO ontology parser."""

from __future__ import annotations

import io
import textwrap

import pytest

from enrichmcp.fibo.parser import (
    FIBOClass,
    FIBOOntology,
    FIBOParser,
    FIBOProperty,
    _fibo_module_from_uri,
    _local_name,
    _to_snake_case,
    _xsd_to_python_type,
)


# ── Minimal test ontology ────────────────────────────────────────────

MINI_TTL = textwrap.dedent("""\
    @prefix owl:  <http://www.w3.org/2002/07/owl#> .
    @prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
    @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
    @prefix ex: <https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/> .

    ex:PaymentCard
        a owl:Class ;
        rdfs:label "payment card" ;
        skos:definition "A card for making payments." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:hasPAN ;
            owl:onClass ex:PAN ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:isActive ;
            owl:onDataRange xsd:boolean ;
            owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger
        ] .

    ex:CreditCard
        a owl:Class ;
        rdfs:subClassOf ex:PaymentCard ;
        rdfs:label "credit card" ;
        skos:definition "Card that enables borrowing funds." ;
        rdfs:subClassOf [
            a owl:Restriction ;
            owl:onProperty ex:hasCreditLimit ;
            owl:someValuesFrom ex:MonetaryAmount
        ] ;
        owl:disjointWith ex:DebitCard .

    ex:DebitCard
        a owl:Class ;
        rdfs:subClassOf ex:PaymentCard ;
        rdfs:label "debit card" ;
        skos:definition "Card that accesses deposit funds." .

    ex:PAN a owl:Class ;
        rdfs:label "primary account number" ;
        skos:definition "The PAN on the card." .

    ex:MonetaryAmount a owl:Class ;
        rdfs:label "monetary amount" ;
        skos:definition "An amount of money." .

    ex:VisaNetwork
        a owl:NamedIndividual, ex:CreditCard ;
        rdfs:label "Visa" ;
        skos:definition "Visa payment network." .

    ex:hasPAN a owl:ObjectProperty ;
        rdfs:label "has PAN" .

    ex:hasCreditLimit a owl:ObjectProperty ;
        rdfs:label "has credit limit" ;
        rdfs:range ex:MonetaryAmount .

    ex:isActive a owl:DatatypeProperty ;
        rdfs:label "is active" .
""")


# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture
def parsed_ontology() -> FIBOOntology:
    """Return a parsed ontology from the mini TTL."""
    parser = FIBOParser()
    parser.load_stream(io.BytesIO(MINI_TTL.encode()), fmt="turtle")
    return parser.parse()


# ── Helper function tests ────────────────────────────────────────────


class TestHelpers:
    def test_local_name_fragment(self) -> None:
        assert _local_name("http://example.org/foo#Bar") == "Bar"

    def test_local_name_path(self) -> None:
        assert _local_name("http://example.org/foo/Bar") == "Bar"

    def test_to_snake_case(self) -> None:
        assert _to_snake_case("CreditCard") == "credit_card"
        assert _to_snake_case("hasPAN") == "has_pan"
        assert _to_snake_case("XMLParser") == "xml_parser"

    def test_xsd_to_python_type(self) -> None:
        assert _xsd_to_python_type("http://www.w3.org/2001/XMLSchema#boolean") == "bool"
        assert _xsd_to_python_type("http://www.w3.org/2001/XMLSchema#string") == "str"
        assert _xsd_to_python_type("http://www.w3.org/2001/XMLSchema#integer") == "int"
        assert _xsd_to_python_type("http://www.w3.org/2001/XMLSchema#float") == "float"
        assert _xsd_to_python_type("http://example.org/unknown") == "str"

    def test_fibo_module_from_uri(self) -> None:
        uri = "https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/CreditCard"
        assert _fibo_module_from_uri(uri) == "LOAN/LoansSpecific/CardAccounts"

    def test_fibo_module_from_non_fibo_uri(self) -> None:
        assert _fibo_module_from_uri("http://example.org/Foo") == ""


# ── Parser tests ─────────────────────────────────────────────────────


class TestFIBOParser:
    def test_parse_extracts_classes(self, parsed_ontology: FIBOOntology) -> None:
        names = set(parsed_ontology.class_by_name.keys())
        assert "PaymentCard" in names
        assert "CreditCard" in names
        assert "DebitCard" in names
        assert "PAN" in names

    def test_class_labels(self, parsed_ontology: FIBOOntology) -> None:
        cc = parsed_ontology.get_class("CreditCard")
        assert cc is not None
        assert cc.label == "credit card"

    def test_class_definitions(self, parsed_ontology: FIBOOntology) -> None:
        cc = parsed_ontology.get_class("CreditCard")
        assert cc is not None
        assert "borrowing" in cc.definition.lower()

    def test_class_hierarchy(self, parsed_ontology: FIBOOntology) -> None:
        cc = parsed_ontology.get_class("CreditCard")
        assert cc is not None
        assert any("PaymentCard" in p for p in cc.parent_names)

    def test_restrictions(self, parsed_ontology: FIBOOntology) -> None:
        pc = parsed_ontology.get_class("PaymentCard")
        assert pc is not None
        prop_names = [p.local_name for p in pc.properties]
        assert "has_pan" in prop_names

    def test_cardinality(self, parsed_ontology: FIBOOntology) -> None:
        pc = parsed_ontology.get_class("PaymentCard")
        assert pc is not None
        pan_prop = next(p for p in pc.properties if p.local_name == "has_pan")
        assert pan_prop.exact_cardinality == 1
        assert pan_prop.is_required

    def test_datatype_restriction(self, parsed_ontology: FIBOOntology) -> None:
        pc = parsed_ontology.get_class("PaymentCard")
        assert pc is not None
        active_prop = next(p for p in pc.properties if p.local_name == "is_active")
        assert active_prop.datatype == "bool"

    def test_somevaluesfrom(self, parsed_ontology: FIBOOntology) -> None:
        cc = parsed_ontology.get_class("CreditCard")
        assert cc is not None
        limit_prop = next(
            (p for p in cc.properties if "credit_limit" in p.local_name),
            None,
        )
        assert limit_prop is not None
        assert limit_prop.restriction_kind == "some"
        assert limit_prop.range_local_name == "MonetaryAmount"

    def test_disjoint_with(self, parsed_ontology: FIBOOntology) -> None:
        cc = parsed_ontology.get_class("CreditCard")
        assert cc is not None
        assert len(cc.disjoint_with) == 1
        assert "DebitCard" in cc.disjoint_with[0]

    def test_named_individuals(self, parsed_ontology: FIBOOntology) -> None:
        assert len(parsed_ontology.individuals) >= 1
        visa = None
        for ind in parsed_ontology.individuals.values():
            if ind["local_name"] == "VisaNetwork":
                visa = ind
                break
        assert visa is not None
        assert visa["label"] == "Visa"

    def test_global_properties(self, parsed_ontology: FIBOOntology) -> None:
        assert len(parsed_ontology.properties) >= 1
        has_limit = None
        for p in parsed_ontology.properties.values():
            if p["local_name"] == "hasCreditLimit":
                has_limit = p
                break
        assert has_limit is not None
        assert has_limit["is_object_property"] is True

    def test_module_filter(self) -> None:
        parser = FIBOParser(filter_modules=["FBC"])
        parser.load_stream(io.BytesIO(MINI_TTL.encode()), fmt="turtle")
        ontology = parser.parse()
        # LOAN classes should be filtered out; only non-FIBO or FBC would remain
        # In our mini ontology everything is LOAN, so filtering for FBC should
        # yield no LOAN classes
        loan_classes = [
            c for c in ontology.classes.values() if "LOAN" in c.module
        ]
        assert len(loan_classes) == 0


# ── Ontology query tests ────────────────────────────────────────────


class TestFIBOOntology:
    def test_get_class_by_name(self, parsed_ontology: FIBOOntology) -> None:
        result = parsed_ontology.get_class("CreditCard")
        assert result is not None
        assert result.local_name == "CreditCard"

    def test_get_class_by_uri(self, parsed_ontology: FIBOOntology) -> None:
        uri = "https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/CreditCard"
        result = parsed_ontology.get_class(uri)
        assert result is not None

    def test_get_class_missing(self, parsed_ontology: FIBOOntology) -> None:
        assert parsed_ontology.get_class("NonExistent") is None

    def test_get_subclasses(self, parsed_ontology: FIBOOntology) -> None:
        pc = parsed_ontology.get_class("PaymentCard")
        assert pc is not None
        subs = parsed_ontology.get_subclasses(pc.uri)
        sub_names = {s.local_name for s in subs}
        assert "CreditCard" in sub_names
        assert "DebitCard" in sub_names

    def test_get_all_descendants(self, parsed_ontology: FIBOOntology) -> None:
        pc = parsed_ontology.get_class("PaymentCard")
        assert pc is not None
        descendants = parsed_ontology.get_all_descendants(pc.uri)
        names = {d.local_name for d in descendants}
        assert "CreditCard" in names
        assert "DebitCard" in names

    def test_search(self, parsed_ontology: FIBOOntology) -> None:
        results = parsed_ontology.search("credit")
        names = {r.local_name for r in results}
        assert "CreditCard" in names

    def test_get_hierarchy(self, parsed_ontology: FIBOOntology) -> None:
        cc = parsed_ontology.get_class("CreditCard")
        assert cc is not None
        chain = parsed_ontology.get_hierarchy(cc.uri)
        assert len(chain) >= 2
        assert chain[0].local_name == "CreditCard"
        assert chain[1].local_name == "PaymentCard"
