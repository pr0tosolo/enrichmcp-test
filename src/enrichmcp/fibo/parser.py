"""FIBO ontology parser.

Parses OWL/RDF ontology files (Turtle or RDF/XML) and extracts class
definitions, hierarchies, properties, and annotations that can be
converted into EnrichModel classes.
"""

from __future__ import annotations

import logging
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

try:
    from rdflib import Graph, Namespace, URIRef
    from rdflib.namespace import OWL, RDF, RDFS, XSD
    from rdflib.term import Literal as RDFLiteral
except ImportError:
    raise ImportError(
        "rdflib is required for FIBO ontology support. "
        "Install it with: pip install enrichmcp[fibo]"
    )

logger = logging.getLogger(__name__)

# FIBO/external namespaces
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
CMNS_DT = Namespace("https://www.omg.org/spec/Commons/DatesAndTimes/")
CMNS_ID = Namespace("https://www.omg.org/spec/Commons/Identifiers/")
CMNS_CLS = Namespace("https://www.omg.org/spec/Commons/Classifiers/")
CMNS_DOC = Namespace("https://www.omg.org/spec/Commons/Documents/")
CMNS_AV = Namespace("https://www.omg.org/spec/Commons/AnnotationVocabulary/")
FIBO_BASE = "https://spec.edmcouncil.org/fibo/ontology/"


# ── Parsed data structures ──────────────────────────────────────────


@dataclass
class FIBOProperty:
    """A property (restriction) extracted from an OWL class definition."""

    uri: str
    """Full URI of the property."""

    local_name: str
    """Short name derived from the URI fragment."""

    range_uri: str | None = None
    """URI of the range class, or ``None`` for datatype properties."""

    range_local_name: str | None = None
    """Short name of the range type."""

    datatype: str | None = None
    """XSD datatype for datatype properties (e.g. 'boolean', 'string')."""

    min_cardinality: int | None = None
    max_cardinality: int | None = None
    exact_cardinality: int | None = None

    is_required: bool = False
    """Whether the property is required (cardinality >= 1)."""

    restriction_kind: str = "some"
    """One of 'some', 'exact', 'min', 'max', 'hasValue'."""


@dataclass
class FIBOClass:
    """A parsed OWL class from the FIBO ontology."""

    uri: str
    """Full URI of the class."""

    local_name: str
    """PascalCase name derived from the URI fragment."""

    label: str = ""
    """Human-readable label (from rdfs:label)."""

    definition: str = ""
    """Natural-language definition (from skos:definition)."""

    parent_uris: list[str] = field(default_factory=list)
    """URIs of direct superclasses."""

    parent_names: list[str] = field(default_factory=list)
    """Local names of direct superclasses."""

    properties: list[FIBOProperty] = field(default_factory=list)
    """Properties extracted from OWL restrictions on this class."""

    module: str = ""
    """FIBO module path (e.g. 'LOAN/LoansSpecific/CardAccounts')."""

    is_abstract: bool = False
    """Heuristic: classes with no restrictions and many subclasses."""

    disjoint_with: list[str] = field(default_factory=list)
    """URIs of classes declared disjoint with this one."""

    named_individuals: list[str] = field(default_factory=list)
    """URIs of named individuals that are instances of this class."""


@dataclass
class FIBOOntology:
    """Container for a fully parsed FIBO ontology."""

    classes: dict[str, FIBOClass] = field(default_factory=dict)
    """Map from class URI to FIBOClass."""

    class_by_name: dict[str, FIBOClass] = field(default_factory=dict)
    """Map from local_name to FIBOClass (for convenient lookup)."""

    properties: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Map from property URI to global property metadata."""

    individuals: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Map from individual URI to metadata."""

    namespaces: dict[str, str] = field(default_factory=dict)
    """Prefix → namespace URI bindings found in the ontology."""

    def get_class(self, name_or_uri: str) -> FIBOClass | None:
        """Look up a class by local name or full URI."""
        if name_or_uri in self.classes:
            return self.classes[name_or_uri]
        return self.class_by_name.get(name_or_uri)

    def get_hierarchy(self, class_uri: str) -> list[FIBOClass]:
        """Return the ancestor chain from the given class to root(s)."""
        chain: list[FIBOClass] = []
        visited: set[str] = set()
        current = self.classes.get(class_uri)
        while current and current.uri not in visited:
            chain.append(current)
            visited.add(current.uri)
            if current.parent_uris:
                current = self.classes.get(current.parent_uris[0])
            else:
                break
        return chain

    def get_subclasses(self, class_uri: str) -> list[FIBOClass]:
        """Return all direct subclasses of the given class."""
        return [
            cls
            for cls in self.classes.values()
            if class_uri in cls.parent_uris
        ]

    def get_all_descendants(self, class_uri: str) -> list[FIBOClass]:
        """Return all transitive subclasses of the given class."""
        result: list[FIBOClass] = []
        stack = [class_uri]
        visited: set[str] = set()
        while stack:
            uri = stack.pop()
            if uri in visited:
                continue
            visited.add(uri)
            for child in self.get_subclasses(uri):
                result.append(child)
                stack.append(child.uri)
        return result

    def search(self, query: str) -> list[FIBOClass]:
        """Search classes by name, label, or definition substring."""
        query_lower = query.lower()
        return [
            cls
            for cls in self.classes.values()
            if (
                query_lower in cls.local_name.lower()
                or query_lower in cls.label.lower()
                or query_lower in cls.definition.lower()
            )
        ]


# ── URI helpers ──────────────────────────────────────────────────────


def _local_name(uri: str) -> str:
    """Extract the fragment or last path segment from a URI."""
    if "#" in uri:
        return uri.rsplit("#", 1)[-1]
    return uri.rsplit("/", 1)[-1]


def _to_snake_case(name: str) -> str:
    """Convert PascalCase or camelCase to snake_case."""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _xsd_to_python_type(xsd_uri: str) -> str:
    """Map an XSD datatype URI to a Python type name."""
    mapping = {
        str(XSD.boolean): "bool",
        str(XSD.string): "str",
        str(XSD.integer): "int",
        str(XSD.int): "int",
        str(XSD.long): "int",
        str(XSD.float): "float",
        str(XSD.double): "float",
        str(XSD.decimal): "float",
        str(XSD.date): "str",
        str(XSD.dateTime): "str",
        str(XSD.nonNegativeInteger): "int",
        str(XSD.positiveInteger): "int",
        str(XSD.anyURI): "str",
    }
    return mapping.get(str(xsd_uri), "str")


def _fibo_module_from_uri(uri: str) -> str:
    """Extract the FIBO module path from a class URI.

    Example: ``https://spec.edmcouncil.org/fibo/ontology/LOAN/LoansSpecific/CardAccounts/CreditCard``
    returns ``LOAN/LoansSpecific/CardAccounts``.
    """
    if FIBO_BASE not in uri:
        return ""
    path = uri.replace(FIBO_BASE, "")
    # Remove version segments like 'master/2025Q4/' if present
    path = re.sub(r"(master|latest)/\d{4}Q\d/", "", path)
    parts = path.strip("/").split("/")
    # Drop the class name (last segment) to get the module path
    if len(parts) > 1:
        return "/".join(parts[:-1])
    return path


# ── Core parser ──────────────────────────────────────────────────────


class FIBOParser:
    """Parse FIBO ontology files into structured Python objects.

    Supports Turtle (``.ttl``), RDF/XML (``.rdf``/``.owl``), and
    N-Triples (``.nt``) formats via rdflib. Can also read directly
    from a zip archive containing ``.ttl`` or ``.rdf`` files.

    Parameters
    ----------
    filter_modules:
        Optional list of FIBO module prefixes to include.  For example
        ``["LOAN", "FBC"]`` will only parse classes from those modules.

    """

    def __init__(self, filter_modules: list[str] | None = None) -> None:
        self._graph = Graph()
        self._filter_modules = [m.upper() for m in (filter_modules or [])]

    # ── Loading methods ──────────────────────────────────────────

    def load_file(self, path: str | Path, fmt: str | None = None) -> None:
        """Load a single ontology file into the graph.

        Parameters
        ----------
        path:
            File system path to the ontology file.
        fmt:
            RDF serialisation format (``turtle``, ``xml``, ``nt``).
            Auto-detected from the file extension when *None*.

        """
        path = Path(path)
        if fmt is None:
            fmt = self._guess_format(path)
        logger.info("Loading %s (format=%s)", path, fmt)
        self._graph.parse(str(path), format=fmt)

    def load_zip(self, zip_path: str | Path, entry_pattern: str = "*.ttl") -> None:
        """Load ontology files from a zip archive.

        Parameters
        ----------
        zip_path:
            Path to the ``.zip`` file (e.g. ``prod.ttl.zip``).
        entry_pattern:
            Glob pattern for files inside the zip to parse.

        """
        zip_path = Path(zip_path)
        logger.info("Loading from zip %s (pattern=%s)", zip_path, entry_pattern)
        with zipfile.ZipFile(zip_path) as zf:
            for name in zf.namelist():
                if self._matches_pattern(name, entry_pattern):
                    fmt = self._guess_format(Path(name))
                    with zf.open(name) as fp:
                        self._load_stream(fp, fmt, source_name=name)

    def load_stream(self, stream: IO[bytes], fmt: str = "turtle") -> None:
        """Load an ontology from a byte stream."""
        self._load_stream(stream, fmt)

    def _load_stream(
        self, stream: IO[bytes], fmt: str, source_name: str = "<stream>"
    ) -> None:
        try:
            self._graph.parse(stream, format=fmt)
            logger.debug("Parsed %s", source_name)
        except Exception:
            logger.warning("Failed to parse %s, skipping", source_name, exc_info=True)

    # ── Parsing ──────────────────────────────────────────────────

    def parse(self) -> FIBOOntology:
        """Parse the loaded graph and return a :class:`FIBOOntology`.

        Call one or more ``load_*`` methods before calling ``parse()``.
        """
        ontology = FIBOOntology()

        # Collect namespace bindings
        for prefix, ns in self._graph.namespaces():
            ontology.namespaces[str(prefix)] = str(ns)

        # First pass: collect all OWL classes
        self._extract_classes(ontology)

        # Second pass: extract restrictions/properties for each class
        self._extract_restrictions(ontology)

        # Third pass: collect named individuals
        self._extract_individuals(ontology)

        # Fourth pass: collect global property definitions
        self._extract_global_properties(ontology)

        # Build the name index
        for cls in ontology.classes.values():
            ontology.class_by_name[cls.local_name] = cls

        # Mark required properties based on cardinality
        for cls in ontology.classes.values():
            for prop in cls.properties:
                if prop.exact_cardinality is not None and prop.exact_cardinality >= 1:
                    prop.is_required = True
                elif prop.min_cardinality is not None and prop.min_cardinality >= 1:
                    prop.is_required = True

        logger.info(
            "Parsed %d classes, %d properties, %d individuals",
            len(ontology.classes),
            len(ontology.properties),
            len(ontology.individuals),
        )
        return ontology

    # ── Internal extraction methods ──────────────────────────────

    def _extract_classes(self, ontology: FIBOOntology) -> None:
        """Extract all OWL classes and their annotations."""
        for subj in self._graph.subjects(RDF.type, OWL.Class):
            if not isinstance(subj, URIRef):
                continue
            uri = str(subj)

            # Apply module filter
            if self._filter_modules and not self._passes_filter(uri):
                continue

            local_name = _local_name(uri)
            if not local_name or local_name.startswith("_"):
                continue

            cls = FIBOClass(
                uri=uri,
                local_name=local_name,
                module=_fibo_module_from_uri(uri),
            )

            # Annotations
            for label in self._graph.objects(subj, RDFS.label):
                if isinstance(label, RDFLiteral):
                    cls.label = str(label)
                    break

            for defn in self._graph.objects(subj, SKOS.definition):
                if isinstance(defn, RDFLiteral):
                    cls.definition = str(defn)
                    break

            # Superclasses (non-blank-node parents only)
            for parent in self._graph.objects(subj, RDFS.subClassOf):
                if isinstance(parent, URIRef):
                    cls.parent_uris.append(str(parent))
                    cls.parent_names.append(_local_name(str(parent)))

            # Disjoint declarations
            for disj in self._graph.objects(subj, OWL.disjointWith):
                if isinstance(disj, URIRef):
                    cls.disjoint_with.append(str(disj))

            ontology.classes[uri] = cls

    def _extract_restrictions(self, ontology: FIBOOntology) -> None:
        """Extract OWL restrictions (property constraints) for each class."""
        for cls in ontology.classes.values():
            subj = URIRef(cls.uri)
            for parent in self._graph.objects(subj, RDFS.subClassOf):
                # Only process blank nodes (restrictions)
                if isinstance(parent, URIRef):
                    continue
                # Check if this is an owl:Restriction
                if (parent, RDF.type, OWL.Restriction) not in self._graph:
                    continue
                prop = self._parse_restriction(parent)
                if prop is not None:
                    cls.properties.append(prop)

    def _parse_restriction(self, bnode: Any) -> FIBOProperty | None:
        """Parse a single OWL restriction blank node."""
        # Get the property
        on_prop = None
        for p in self._graph.objects(bnode, OWL.onProperty):
            on_prop = p
            break
        if on_prop is None:
            return None

        prop_uri = str(on_prop)
        prop = FIBOProperty(
            uri=prop_uri,
            local_name=_to_snake_case(_local_name(prop_uri)),
        )

        # owl:someValuesFrom
        for svf in self._graph.objects(bnode, OWL.someValuesFrom):
            if isinstance(svf, URIRef):
                prop.range_uri = str(svf)
                prop.range_local_name = _local_name(str(svf))
                prop.restriction_kind = "some"
            break

        # owl:onClass (used with qualified cardinality)
        for oc in self._graph.objects(bnode, OWL.onClass):
            if isinstance(oc, URIRef):
                prop.range_uri = str(oc)
                prop.range_local_name = _local_name(str(oc))
            break

        # owl:onDataRange (used with datatype cardinality)
        for odr in self._graph.objects(bnode, OWL.onDataRange):
            prop.datatype = _xsd_to_python_type(str(odr))
            break

        # owl:qualifiedCardinality
        for qc in self._graph.objects(bnode, OWL.qualifiedCardinality):
            prop.exact_cardinality = int(qc)
            prop.restriction_kind = "exact"
            break

        # owl:minQualifiedCardinality
        for mqc in self._graph.objects(bnode, OWL.minQualifiedCardinality):
            prop.min_cardinality = int(mqc)
            prop.restriction_kind = "min"
            break

        # owl:maxQualifiedCardinality
        for xqc in self._graph.objects(bnode, OWL.maxQualifiedCardinality):
            prop.max_cardinality = int(xqc)
            prop.restriction_kind = "max"
            break

        # owl:hasValue
        for hv in self._graph.objects(bnode, OWL.hasValue):
            prop.restriction_kind = "hasValue"
            if isinstance(hv, RDFLiteral):
                prop.datatype = _xsd_to_python_type(str(hv.datatype)) if hv.datatype else "str"
            break

        return prop

    def _extract_individuals(self, ontology: FIBOOntology) -> None:
        """Extract named individuals and link them to their classes."""
        for subj in self._graph.subjects(RDF.type, OWL.NamedIndividual):
            if not isinstance(subj, URIRef):
                continue
            uri = str(subj)
            local_name = _local_name(uri)

            label = ""
            for lbl in self._graph.objects(subj, RDFS.label):
                if isinstance(lbl, RDFLiteral):
                    label = str(lbl)
                    break

            definition = ""
            for defn in self._graph.objects(subj, SKOS.definition):
                if isinstance(defn, RDFLiteral):
                    definition = str(defn)
                    break

            ontology.individuals[uri] = {
                "uri": uri,
                "local_name": local_name,
                "label": label,
                "definition": definition,
            }

            # Link to parent classes
            for rdf_type in self._graph.objects(subj, RDF.type):
                if isinstance(rdf_type, URIRef) and str(rdf_type) != str(OWL.NamedIndividual):
                    type_uri = str(rdf_type)
                    if type_uri in ontology.classes:
                        ontology.classes[type_uri].named_individuals.append(uri)

    def _extract_global_properties(self, ontology: FIBOOntology) -> None:
        """Extract global ObjectProperty and DatatypeProperty definitions."""
        for prop_type in (OWL.ObjectProperty, OWL.DatatypeProperty):
            for subj in self._graph.subjects(RDF.type, prop_type):
                if not isinstance(subj, URIRef):
                    continue
                uri = str(subj)
                local_name = _local_name(uri)

                domain = None
                for d in self._graph.objects(subj, RDFS.domain):
                    if isinstance(d, URIRef):
                        domain = str(d)
                    break

                range_uri = None
                for r in self._graph.objects(subj, RDFS.range):
                    if isinstance(r, URIRef):
                        range_uri = str(r)
                    break

                label = ""
                for lbl in self._graph.objects(subj, RDFS.label):
                    if isinstance(lbl, RDFLiteral):
                        label = str(lbl)
                    break

                ontology.properties[uri] = {
                    "uri": uri,
                    "local_name": local_name,
                    "label": label,
                    "domain": domain,
                    "range": range_uri,
                    "is_object_property": prop_type == OWL.ObjectProperty,
                }

    # ── Utilities ────────────────────────────────────────────────

    def _passes_filter(self, uri: str) -> bool:
        """Check whether a URI passes the module filter."""
        if not self._filter_modules:
            return True
        upper_uri = uri.upper()
        return any(f"/{mod}/" in upper_uri for mod in self._filter_modules)

    @staticmethod
    def _guess_format(path: Path) -> str:
        """Guess RDF format from file extension."""
        suffix = path.suffix.lower()
        return {
            ".ttl": "turtle",
            ".rdf": "xml",
            ".owl": "xml",
            ".nt": "nt",
            ".n3": "n3",
            ".jsonld": "json-ld",
        }.get(suffix, "turtle")

    @staticmethod
    def _matches_pattern(name: str, pattern: str) -> bool:
        """Simple glob-style match (only supports ``*`` prefix)."""
        if pattern.startswith("*"):
            return name.endswith(pattern[1:])
        return name == pattern
