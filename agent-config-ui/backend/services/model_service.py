"""Model generation service wrapping FIBOModelGenerator.

Generates Pydantic EnrichModel code from selected ontology classes
and provides previews/introspection of the generated models.
"""

from __future__ import annotations

import inspect
import logging
import re
import textwrap
from typing import Any

import sys
from pathlib import Path

_project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_project_root / "enrichmcp-test" / "src"))

from enrichmcp.fibo.generator import FIBOModelGenerator
from enrichmcp.fibo.parser import FIBOClass, FIBOOntology

logger = logging.getLogger(__name__)


def _to_snake_case(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


class ModelService:
    """Generate and introspect Pydantic models from ontology classes."""

    def __init__(self, ontology: FIBOOntology) -> None:
        self._ontology = ontology

    def preview_models(
        self,
        class_uris: list[str],
        *,
        include_ancestors: bool = True,
    ) -> list[dict]:
        """Preview what models would be generated (without actually generating).

        Returns metadata about each model: fields, types, relationships.
        """
        results = []
        for uri in class_uris:
            cls = self._ontology.get_class(uri)
            if cls is None:
                continue

            fields = []
            for prop in cls.properties:
                is_relationship = (
                    prop.range_uri is not None
                    and prop.range_uri in self._ontology.classes
                )
                fields.append({
                    "name": prop.local_name,
                    "python_type": self._python_type_str(prop),
                    "is_required": prop.is_required,
                    "is_relationship": is_relationship,
                    "description": f"{prop.local_name.replace('_', ' ').capitalize()}"
                                   + (f" (type: {prop.range_local_name})" if prop.range_local_name else ""),
                    "target_class": prop.range_local_name if is_relationship else None,
                })

            # Add fibo_uri field
            fields.append({
                "name": "fibo_uri",
                "python_type": "str | None",
                "is_required": False,
                "is_relationship": False,
                "description": f"FIBO ontology URI for {cls.local_name}",
                "target_class": None,
            })

            results.append({
                "class_name": cls.local_name,
                "uri": cls.uri,
                "base_classes": cls.parent_names or ["EnrichModel"],
                "fields": fields,
                "docstring": cls.definition or cls.label or cls.local_name,
            })

        return results

    def generate_models(
        self,
        class_uris: list[str],
        *,
        include_ancestors: bool = True,
        generate_relationships: bool = True,
    ) -> dict:
        """Generate Pydantic models and return metadata + Python code.

        Returns dict with:
        - models: list of model metadata
        - relationships: list of edges between models
        - python_code: str of generated Python source
        """
        # Expand to include ancestors if requested
        all_uris = set(class_uris)
        if include_ancestors:
            for uri in class_uris:
                for ancestor in self._ontology.get_hierarchy(uri):
                    all_uris.add(ancestor.uri)

        generator = FIBOModelGenerator(
            self._ontology,
            include_classes=list(all_uris),
            generate_relationships=generate_relationships,
        )
        generated = generator.generate()

        # Build model metadata
        models = self.preview_models(list(all_uris), include_ancestors=False)

        # Build relationship edges
        relationships = []
        for uri in all_uris:
            cls = self._ontology.get_class(uri)
            if cls is None:
                continue
            for prop in cls.properties:
                if prop.range_uri and prop.range_uri in all_uris:
                    range_cls = self._ontology.get_class(prop.range_uri)
                    if range_cls:
                        relationships.append({
                            "source": cls.local_name,
                            "target": range_cls.local_name,
                            "label": prop.local_name,
                            "type": "property",
                        })
            # SubClassOf relationships
            for parent_uri in cls.parent_uris:
                if parent_uri in all_uris:
                    parent = self._ontology.get_class(parent_uri)
                    if parent:
                        relationships.append({
                            "source": cls.local_name,
                            "target": parent.local_name,
                            "label": "subClassOf",
                            "type": "subclass",
                        })

        # Generate Python code
        python_code = self._generate_python_code(class_uris, models, relationships)

        return {
            "models": models,
            "relationships": relationships,
            "python_code": python_code,
        }

    def get_relationships(self, class_uris: list[str]) -> list[dict]:
        """Get relationships between a set of selected classes."""
        uri_set = set(class_uris)
        edges = []
        for uri in class_uris:
            cls = self._ontology.get_class(uri)
            if cls is None:
                continue
            # Parent relationships
            for parent_uri in cls.parent_uris:
                if parent_uri in uri_set:
                    parent = self._ontology.get_class(parent_uri)
                    if parent:
                        edges.append({
                            "source": cls.local_name,
                            "target": parent.local_name,
                            "label": "subClassOf",
                            "type": "subclass",
                        })
            # Property relationships
            for prop in cls.properties:
                if prop.range_uri and prop.range_uri in uri_set:
                    range_cls = self._ontology.get_class(prop.range_uri)
                    if range_cls:
                        edges.append({
                            "source": cls.local_name,
                            "target": range_cls.local_name,
                            "label": prop.local_name,
                            "type": "property",
                        })
        return edges

    def _python_type_str(self, prop: Any) -> str:
        """Convert a FIBOProperty to a Python type string."""
        if prop.datatype:
            type_map = {
                "bool": "bool", "boolean": "bool",
                "str": "str", "string": "str",
                "int": "int", "integer": "int", "long": "int",
                "float": "float", "double": "float", "decimal": "float",
            }
            base = type_map.get(prop.datatype, "str")
        elif prop.range_local_name:
            base = prop.range_local_name
        else:
            base = "str"

        if prop.is_required:
            return base
        return f"{base} | None"

    def _generate_python_code(
        self,
        selected_uris: list[str],
        models: list[dict],
        relationships: list[dict],
    ) -> str:
        """Generate Python source code for the selected models."""
        lines = [
            '"""Auto-generated FIBO models from Agent Config UI."""',
            "",
            "from __future__ import annotations",
            "",
            "from pydantic import Field",
            "",
            "from enrichmcp.entity import EnrichModel",
            "from enrichmcp.relationship import Relationship",
            "",
            "",
        ]

        for model in models:
            bases = model.get("base_classes", ["EnrichModel"])
            # Filter to only bases that are in our generated set or EnrichModel
            model_names = {m["class_name"] for m in models}
            valid_bases = [b for b in bases if b in model_names or b == "EnrichModel"]
            if not valid_bases:
                valid_bases = ["EnrichModel"]

            base_str = ", ".join(valid_bases)
            lines.append(f"class {model['class_name']}({base_str}):")
            lines.append(f'    """{model.get("docstring", model["class_name"])}"""')
            lines.append("")

            for field in model.get("fields", []):
                fname = field["name"]
                ftype = field["python_type"]
                desc = field.get("description", "")

                if field.get("is_relationship"):
                    lines.append(
                        f"    {fname}: {ftype} = Relationship("
                        f'description="{desc}")'
                    )
                elif field.get("is_required"):
                    lines.append(
                        f"    {fname}: {ftype} = Field("
                        f'description="{desc}")'
                    )
                else:
                    lines.append(
                        f"    {fname}: {ftype} = Field("
                        f'default=None, description="{desc}")'
                    )

            lines.append("")
            lines.append("")

        return "\n".join(lines)
