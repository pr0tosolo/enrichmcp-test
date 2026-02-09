"""Ontology browsing service wrapping FIBOParser with caching.

Loads FIBO and/or custom ontologies at startup, parses them once,
and provides fast in-memory lookups for the UI API.
"""

from __future__ import annotations

import logging
import os
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

import sys

# Add enrichmcp to path so we can import the parser
_project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_project_root / "enrichmcp-test" / "src"))

from enrichmcp.fibo.parser import FIBOClass, FIBOOntology, FIBOParser

logger = logging.getLogger(__name__)

# Default FIBO ontology location
FIBO_TTL_DIR = _project_root / "fiboOntology" / "fibo_TTL"
FIBO_CATALOG = FIBO_TTL_DIR / "catalog-v001.xml"


class OntologyService:
    """Manages loaded ontologies and provides browsing / search API."""

    def __init__(self) -> None:
        self._ontology: FIBOOntology | None = None
        self._module_tree: dict[str, Any] = {}
        self._catalog_entries: dict[str, str] = {}  # URI -> file path
        self._loaded_modules: set[str] = set()

    # ── Loading ───────────────────────────────────────────────────

    def load_fibo(
        self,
        ttl_dir: str | Path | None = None,
        modules: list[str] | None = None,
    ) -> None:
        """Load FIBO ontologies from TTL files.

        Parameters
        ----------
        ttl_dir : path to fibo_TTL directory (defaults to project fiboOntology)
        modules : list of module prefixes to load (e.g. ["LOAN", "FND", "FBC"]).
                  If None, loads ALL modules.
        """
        ttl_dir = Path(ttl_dir) if ttl_dir else FIBO_TTL_DIR
        if not ttl_dir.exists():
            raise FileNotFoundError(f"FIBO TTL directory not found: {ttl_dir}")

        # Parse catalog for URI → file mappings
        catalog_path = ttl_dir / "catalog-v001.xml"
        if catalog_path.exists():
            self._parse_catalog(catalog_path, ttl_dir)

        # Discover module structure
        self._discover_modules(ttl_dir)

        # Determine which modules to load
        target_modules = modules or list(self._module_tree.keys())
        logger.info("Loading FIBO modules: %s", target_modules)

        parser = FIBOParser(filter_modules=modules)

        # Load TTL files for target modules
        loaded_count = 0
        for mod in target_modules:
            mod_dir = ttl_dir / mod
            if not mod_dir.exists():
                logger.warning("Module directory not found: %s", mod_dir)
                continue
            for ttl_file in mod_dir.rglob("*.ttl"):
                # Skip metadata files for faster loading
                if ttl_file.name.startswith("Metadata"):
                    continue
                try:
                    parser.load_file(ttl_file)
                    loaded_count += 1
                except Exception:
                    logger.warning("Failed to load %s", ttl_file, exc_info=True)

        logger.info("Loaded %d TTL files", loaded_count)
        self._ontology = parser.parse()
        self._loaded_modules = set(target_modules)
        logger.info(
            "Parsed %d classes, %d properties",
            len(self._ontology.classes),
            len(self._ontology.properties),
        )

    def load_custom(self, file_path: str | Path, fmt: str | None = None) -> None:
        """Load a custom ontology file (TTL, RDF/XML, OWL)."""
        parser = FIBOParser()
        if self._ontology:
            # Merge into existing graph
            parser._graph = self._ontology._graph if hasattr(self._ontology, '_graph') else parser._graph
        parser.load_file(file_path, fmt)
        new_ontology = parser.parse()
        if self._ontology:
            self._merge_ontology(new_ontology)
        else:
            self._ontology = new_ontology

    def _merge_ontology(self, other: FIBOOntology) -> None:
        """Merge another ontology's classes/properties into the current one."""
        assert self._ontology is not None
        self._ontology.classes.update(other.classes)
        self._ontology.class_by_name.update(other.class_by_name)
        self._ontology.properties.update(other.properties)
        self._ontology.individuals.update(other.individuals)
        self._ontology.namespaces.update(other.namespaces)

    # ── Module discovery ──────────────────────────────────────────

    def _discover_modules(self, ttl_dir: Path) -> None:
        """Build the module tree by scanning the directory structure."""
        self._module_tree = {}
        for entry in sorted(ttl_dir.iterdir()):
            if entry.is_dir() and entry.name[0].isupper():
                mod_info = self._scan_module(entry)
                self._module_tree[entry.name] = mod_info

    def _scan_module(self, mod_dir: Path) -> dict:
        """Scan a module directory for submodules and TTL files."""
        result: dict[str, Any] = {"submodules": {}, "files": []}
        for entry in sorted(mod_dir.iterdir()):
            if entry.is_dir():
                result["submodules"][entry.name] = self._scan_module(entry)
            elif entry.suffix == ".ttl" and not entry.name.startswith("Metadata"):
                result["files"].append(entry.name)
        return result

    def _parse_catalog(self, catalog_path: Path, ttl_dir: Path) -> None:
        """Parse catalog-v001.xml for URI → local file mappings."""
        try:
            tree = ET.parse(catalog_path)
            root = tree.getroot()
            ns = {"cat": "urn:oasis:names:tc:entity:xmlns:xml:catalog"}
            for uri_elem in root.findall(".//cat:uri", ns):
                name = uri_elem.get("name", "")
                path = uri_elem.get("uri", "")
                if name and path:
                    full_path = str(ttl_dir / path.lstrip("./"))
                    self._catalog_entries[name] = full_path
        except Exception:
            logger.warning("Failed to parse catalog", exc_info=True)

    # ── Browsing API ──────────────────────────────────────────────

    @property
    def ontology(self) -> FIBOOntology:
        if self._ontology is None:
            raise RuntimeError("No ontology loaded. Call load_fibo() first.")
        return self._ontology

    def get_modules(self) -> list[dict]:
        """Return top-level ontology modules with metadata."""
        modules = []
        for name, info in self._module_tree.items():
            class_count = sum(
                1 for cls in self.ontology.classes.values()
                if cls.module.startswith(name)
            ) if self._ontology else 0

            submodule_names = list(info.get("submodules", {}).keys())
            modules.append({
                "name": name,
                "path": name,
                "submodules": submodule_names,
                "class_count": class_count,
            })
        return modules

    def get_tree(self, module: str, depth: int = 3) -> dict:
        """Get hierarchical tree for a module (lazy-loadable)."""
        if module not in self._module_tree:
            return {"id": module, "label": module, "type": "module", "children": []}

        return self._build_tree_node(
            module, self._module_tree[module], depth, prefix=module
        )

    def _build_tree_node(
        self, name: str, info: dict, depth: int, prefix: str
    ) -> dict:
        node: dict[str, Any] = {
            "id": prefix,
            "label": name,
            "type": "module",
            "children": [],
            "has_children": bool(info.get("submodules")) or bool(info.get("files")),
        }

        if depth <= 0:
            return node

        # Add submodule children
        for sub_name, sub_info in info.get("submodules", {}).items():
            child = self._build_tree_node(
                sub_name, sub_info, depth - 1, prefix=f"{prefix}/{sub_name}"
            )
            child["type"] = "submodule"
            node["children"].append(child)

        # Add file children, and under each file, its classes
        for file_name in info.get("files", []):
            file_label = file_name.replace(".ttl", "")
            file_id = f"{prefix}/{file_label}"
            file_node: dict[str, Any] = {
                "id": file_id,
                "label": file_label,
                "type": "file",
                "children": [],
                "has_children": True,
            }
            # Find classes belonging to this file/module path
            if self._ontology:
                for cls in self._ontology.classes.values():
                    if cls.module == prefix.replace("/", "/") or cls.module.endswith(file_label):
                        file_node["children"].append({
                            "id": cls.uri,
                            "label": cls.local_name,
                            "type": "class",
                            "uri": cls.uri,
                            "children": [],
                            "has_children": False,
                        })
                file_node["class_count"] = len(file_node["children"])

            node["children"].append(file_node)

        # Count total classes
        node["class_count"] = sum(
            c.get("class_count", 0) if c["type"] != "class" else 1
            for c in node["children"]
        )
        return node

    def get_class(self, uri: str) -> FIBOClass | None:
        """Get full class detail by URI or local name."""
        return self.ontology.get_class(uri)

    def get_hierarchy(self, uri: str) -> list[FIBOClass]:
        """Get ancestor chain for a class."""
        return self.ontology.get_hierarchy(uri)

    def get_subclasses(self, uri: str) -> list[FIBOClass]:
        """Get direct children of a class."""
        return self.ontology.get_subclasses(uri)

    def expand_selection(self, uris: list[str], include_properties: str = "all") -> dict:
        """Intelligently expand a selection to include semantically related classes.

        Parameters:
            uris: List of class URIs to expand
            include_properties: Which properties to include - "all", "required", or "optional"

        Expansion rules:
        - Include classes referenced by object properties (filtered by include_properties mode)
        - Include child classes if selected class is abstract

        Returns:
            dict with:
                - original: list of original URIs
                - expanded: list of all URIs (original + added)
                - added: list of newly added URIs with reasons
        """
        expanded = set(uris)
        added_details = []

        for uri in uris:
            cls = self.ontology.get_class(uri)
            if not cls:
                continue

            # Rule 1: Add classes referenced by object properties (filtered by mode)
            for prop in cls.properties:
                if not prop.range_uri or prop.range_uri not in self.ontology.classes:
                    continue

                # Determine if this property should be included based on mode
                should_include = False
                if include_properties == "all":
                    # Include both required and optional (existential) properties
                    should_include = prop.is_required or prop.restriction_kind == "some"
                elif include_properties == "required":
                    # Only include properties with explicit cardinality constraints
                    should_include = prop.is_required
                elif include_properties == "optional":
                    # Only include existential restrictions without cardinality
                    should_include = prop.restriction_kind == "some" and not prop.is_required

                if should_include and prop.range_uri not in expanded:
                    added_details.append({
                        "uri": prop.range_uri,
                        "local_name": prop.range_local_name,
                        "reason": f"{'Required' if prop.is_required else 'Related'} property '{prop.local_name}' of {cls.local_name}",
                        "relationship_type": "required_property" if prop.is_required else "optional_property",
                        "source_class": cls.local_name,
                    })
                    expanded.add(prop.range_uri)

            # Rule 2: Add child classes if this class is abstract
            if cls.is_abstract:
                children = self.ontology.get_subclasses(uri)
                for child in children:
                    if child.uri not in expanded:
                        added_details.append({
                            "uri": child.uri,
                            "local_name": child.local_name,
                            "reason": f"Concrete subclass of abstract {cls.local_name}",
                            "relationship_type": "child_of_abstract",
                            "source_class": cls.local_name,
                        })
                        expanded.add(child.uri)

        return {
            "original": uris,
            "expanded": list(expanded),
            "added": added_details,
        }

    def search(self, query: str, limit: int = 50) -> list[FIBOClass]:
        """Search classes by name, label, or definition."""
        results = self.ontology.search(query)
        return results[:limit]

    def get_graph_data(self, uri: str, depth: int = 2) -> dict:
        """Build graph data (nodes + edges) for D3 visualization.

        Starting from the given class, expands parents, children,
        and related classes (via properties) up to `depth` levels.

        All edges are validated: only edges whose source AND target
        both exist in the final node set are included. This prevents
        D3 "node not found" errors when referenced classes are outside
        the loaded modules or the expansion depth was exhausted.
        """
        nodes: dict[str, dict] = {}
        edges: list[dict] = []
        visited: set[str] = set()

        def _expand(class_uri: str, current_depth: int, group: int = 0) -> None:
            if class_uri in visited or current_depth <= 0:
                return
            visited.add(class_uri)

            cls = self.ontology.get_class(class_uri)
            if cls is None:
                return

            nodes[class_uri] = {
                "id": cls.local_name,
                "label": cls.label or cls.local_name,
                "type": "class",
                "uri": cls.uri,
                "module": cls.module,
                "group": group,
            }

            # Parent edges (subClassOf)
            for parent_uri in cls.parent_uris:
                parent = self.ontology.get_class(parent_uri)
                if parent:
                    edges.append({
                        "source": cls.local_name,
                        "target": parent.local_name,
                        "label": "subClassOf",
                        "type": "subclass",
                    })
                    _expand(parent_uri, current_depth - 1, group=1)

            # Child edges
            for child in self.ontology.get_subclasses(class_uri):
                edges.append({
                    "source": child.local_name,
                    "target": cls.local_name,
                    "label": "subClassOf",
                    "type": "subclass",
                })
                _expand(child.uri, current_depth - 1, group=2)

            # Property edges (object properties pointing to other classes)
            for prop in cls.properties:
                if prop.range_uri and prop.range_uri in self.ontology.classes:
                    range_cls = self.ontology.get_class(prop.range_uri)
                    target_name = range_cls.local_name if range_cls else None
                    if target_name:
                        edges.append({
                            "source": cls.local_name,
                            "target": target_name,
                            "label": prop.local_name,
                            "type": "property",
                        })
                        _expand(prop.range_uri, current_depth - 1, group=3)

        _expand(uri, depth)

        # Validate edges: only keep edges where BOTH source and target
        # exist as node ids. This prevents D3 crashes from orphan refs.
        node_ids = {n["id"] for n in nodes.values()}
        valid_edges = [
            e for e in edges
            if e["source"] in node_ids and e["target"] in node_ids
        ]

        # Deduplicate edges (same source+target+label can appear multiple times)
        seen_edges: set[tuple[str, str, str]] = set()
        deduped_edges: list[dict] = []
        for e in valid_edges:
            key = (e["source"], e["target"], e["label"])
            if key not in seen_edges:
                seen_edges.add(key)
                deduped_edges.append(e)

        return {
            "nodes": list(nodes.values()),
            "edges": deduped_edges,
        }

    def get_classes_for_module(self, module_path: str) -> list[FIBOClass]:
        """Return all classes whose module matches the given path."""
        if not self._ontology:
            return []
        return [
            cls for cls in self._ontology.classes.values()
            if cls.module.startswith(module_path) or module_path in cls.module
        ]
