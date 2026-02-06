"""EnrichModel generator from parsed FIBO ontology classes.

Converts :class:`FIBOClass` instances into Pydantic-based
:class:`EnrichModel` subclasses that can be registered with an
:class:`EnrichMCP` application.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import Field

from enrichmcp.entity import EnrichModel
from enrichmcp.relationship import Relationship

from .parser import FIBOClass, FIBOOntology, FIBOProperty

logger = logging.getLogger(__name__)


# ── Python type mapping ──────────────────────────────────────────────

_RANGE_TYPE_MAP: dict[str, type] = {
    "boolean": bool,
    "bool": bool,
    "string": str,
    "str": str,
    "integer": int,
    "int": int,
    "long": int,
    "float": float,
    "double": float,
    "decimal": float,
    "date": str,
    "dateTime": str,
    "nonNegativeInteger": int,
    "positiveInteger": int,
    "anyURI": str,
}


def _python_type_for_property(prop: FIBOProperty) -> type:
    """Determine the Python type for a FIBO property."""
    if prop.datatype:
        return _RANGE_TYPE_MAP.get(prop.datatype, str)
    if prop.range_local_name:
        return str
    return str


def _to_snake_case(name: str) -> str:
    """Convert PascalCase/camelCase to snake_case."""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _field_description(prop: FIBOProperty, parent_class: FIBOClass) -> str:
    """Build a human-readable field description for a property."""
    parts: list[str] = []
    label = prop.local_name.replace("_", " ")
    parts.append(label.capitalize())
    if prop.range_local_name:
        parts.append(f"(type: {prop.range_local_name})")
    if prop.is_required:
        parts.append("[required]")
    elif prop.min_cardinality == 0:
        parts.append("[optional]")
    return " ".join(parts)


# ── Public API ───────────────────────────────────────────────────────


class FIBOModelGenerator:
    """Generate :class:`EnrichModel` subclasses from a parsed FIBO ontology.

    Parameters
    ----------
    ontology:
        A fully parsed :class:`FIBOOntology` instance.
    include_classes:
        Optional explicit list of class URIs or local names to include.
        When *None*, all classes in the ontology are generated.
    generate_relationships:
        If *True*, object-property restrictions whose range is another
        generated class will produce :class:`Relationship` fields instead
        of plain ``str`` fields.

    """

    def __init__(
        self,
        ontology: FIBOOntology,
        *,
        include_classes: list[str] | None = None,
        generate_relationships: bool = True,
    ) -> None:
        self._ontology = ontology
        self._include = include_classes
        self._gen_relationships = generate_relationships
        self._generated: dict[str, type[EnrichModel]] = {}

    def generate(self) -> dict[str, type[EnrichModel]]:
        """Generate and return all EnrichModel classes.

        Returns a mapping from class local name to the generated model type.
        """
        classes_to_generate = self._select_classes()

        # Topologically sort: generate parents before children
        ordered = self._topological_sort(classes_to_generate)

        # Create each class with all fields in one step so that the
        # Pydantic metaclass processes them correctly.
        for fibo_cls in ordered:
            self._create_model(fibo_cls)

        logger.info("Generated %d EnrichModel classes", len(self._generated))
        return dict(self._generated)

    def generate_single(self, class_name_or_uri: str) -> type[EnrichModel]:
        """Generate a single model class (and its ancestors if needed).

        Raises :class:`KeyError` if the class is not in the ontology.
        """
        fibo_cls = self._ontology.get_class(class_name_or_uri)
        if fibo_cls is None:
            raise KeyError(f"Class '{class_name_or_uri}' not found in ontology")

        if fibo_cls.local_name in self._generated:
            return self._generated[fibo_cls.local_name]

        # Recursively generate parents first
        for parent_uri in fibo_cls.parent_uris:
            parent_cls = self._ontology.get_class(parent_uri)
            if parent_cls and parent_cls.local_name not in self._generated:
                self.generate_single(parent_uri)

        self._create_model(fibo_cls)
        return self._generated[fibo_cls.local_name]

    @property
    def models(self) -> dict[str, type[EnrichModel]]:
        """Return the dictionary of generated models."""
        return dict(self._generated)

    # ── Internal ─────────────────────────────────────────────────

    def _select_classes(self) -> list[FIBOClass]:
        """Return the list of FIBOClass instances to generate."""
        if self._include:
            result: list[FIBOClass] = []
            for name_or_uri in self._include:
                cls = self._ontology.get_class(name_or_uri)
                if cls is not None:
                    result.append(cls)
                else:
                    logger.warning("Class '%s' not found in ontology, skipping", name_or_uri)
            return result
        return list(self._ontology.classes.values())

    def _topological_sort(self, classes: list[FIBOClass]) -> list[FIBOClass]:
        """Sort classes so parents appear before their children."""
        names_in_set = {c.local_name for c in classes}
        uri_to_cls = {c.uri: c for c in classes}
        name_to_cls = {c.local_name: c for c in classes}
        ordered: list[FIBOClass] = []
        visited: set[str] = set()

        def _visit(cls: FIBOClass) -> None:
            if cls.local_name in visited:
                return
            visited.add(cls.local_name)
            for parent_uri in cls.parent_uris:
                parent = uri_to_cls.get(parent_uri)
                if parent and parent.local_name in names_in_set:
                    _visit(parent)
            ordered.append(cls)

        for c in classes:
            _visit(c)
        return ordered

    def _create_model(self, fibo_cls: FIBOClass) -> None:
        """Create an EnrichModel subclass with all fields in one step."""
        if fibo_cls.local_name in self._generated:
            return

        # Determine base classes
        bases: list[type] = []
        for parent_uri in fibo_cls.parent_uris:
            parent_fibo = self._ontology.classes.get(parent_uri)
            if parent_fibo and parent_fibo.local_name in self._generated:
                bases.append(self._generated[parent_fibo.local_name])
        if not bases:
            bases = [EnrichModel]

        # Docstring
        doc = fibo_cls.definition or fibo_cls.label or fibo_cls.local_name

        # Build all fields and annotations up front
        annotations: dict[str, Any] = {}
        field_defaults: dict[str, Any] = {}
        seen_names: set[str] = set()

        # Collect parent field names to avoid shadowing
        parent_fields: set[str] = set()
        for base in bases:
            parent_fields.update(getattr(base, "model_fields", {}).keys())

        for prop in fibo_cls.properties:
            field_name = prop.local_name
            if field_name in seen_names or field_name in parent_fields:
                continue
            seen_names.add(field_name)

            if (
                self._gen_relationships
                and prop.range_local_name
                and prop.range_local_name in self._generated
            ):
                target = self._generated[prop.range_local_name]
                rel = Relationship(description=_field_description(prop, fibo_cls))
                annotations[field_name] = target | None
                field_defaults[field_name] = rel
            else:
                py_type = _python_type_for_property(prop)
                desc = _field_description(prop, fibo_cls)
                if prop.is_required:
                    annotations[field_name] = py_type
                    field_defaults[field_name] = Field(description=desc)
                else:
                    annotations[field_name] = py_type | None
                    field_defaults[field_name] = Field(default=None, description=desc)

        # Add fibo_uri field
        if "fibo_uri" not in seen_names and "fibo_uri" not in parent_fields:
            annotations["fibo_uri"] = str | None
            field_defaults["fibo_uri"] = Field(
                default=fibo_cls.uri,
                description=f"FIBO ontology URI for {fibo_cls.local_name}",
            )

        # Build namespace with everything Pydantic needs at class creation
        namespace: dict[str, Any] = {
            "__doc__": doc,
            "__annotations__": annotations,
            "__module__": "enrichmcp.fibo.generated",
        }
        namespace.update(field_defaults)

        model_cls = type(fibo_cls.local_name, tuple(bases), namespace)
        self._generated[fibo_cls.local_name] = model_cls  # type: ignore[assignment]


def fibo_subclass(
    name: str,
    base: type[EnrichModel] | str,
    *,
    extra_fields: dict[str, tuple[type, Any]] | None = None,
    description: str | None = None,
    generated_models: dict[str, type[EnrichModel]] | None = None,
) -> type[EnrichModel]:
    """Create a custom subclass of a FIBO-generated model.

    This is the main way users extend base FIBO models with
    domain-specific properties.

    Parameters
    ----------
    name:
        Class name for the new model (e.g. ``"ChaseBrandedCard"``).
    base:
        Either a generated model class or the string name of one.
    extra_fields:
        Mapping of ``field_name -> (type, Field(...))`` for additional
        properties specific to this subclass.
    description:
        Docstring for the new class. Falls back to a sensible default.
    generated_models:
        Lookup dict when *base* is a string name.

    Returns
    -------
    The newly created :class:`EnrichModel` subclass.

    Example
    -------
    ::

        ChaseBrandedCard = fibo_subclass(
            "ChaseBrandedCard",
            base=CreditCard,
            extra_fields={
                "reward_program": (str, Field(description="Chase reward program name")),
                "annual_fee": (float | None, Field(default=None, description="Annual fee in USD")),
            },
            description="A Chase-branded credit card with Chase-specific properties.",
        )

    """
    # Resolve base class from string
    if isinstance(base, str):
        if generated_models and base in generated_models:
            base = generated_models[base]
        else:
            raise ValueError(
                f"Cannot resolve base class '{base}'. Pass the class directly "
                "or provide it via the generated_models parameter."
            )

    doc = description or f"{name} extending {base.__name__}"
    namespace: dict[str, Any] = {
        "__doc__": doc,
        "__annotations__": {},
        "__module__": "enrichmcp.fibo.generated",
    }

    if extra_fields:
        for field_name, (field_type, field_default) in extra_fields.items():
            namespace["__annotations__"][field_name] = field_type
            namespace[field_name] = field_default

    model_cls = type(name, (base,), namespace)
    return model_cls  # type: ignore[return-value]
