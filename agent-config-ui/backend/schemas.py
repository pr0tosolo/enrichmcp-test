"""Pydantic request/response models for the Agent Config UI API."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Ontology browsing ────────────────────────────────────────────────


class OntologyModuleInfo(BaseModel):
    name: str
    path: str
    submodules: list[str] = []
    class_count: int = 0


class OntologyTreeNode(BaseModel):
    id: str
    label: str
    type: str = "module"  # module | submodule | file | class
    uri: str | None = None
    children: list[OntologyTreeNode] = []
    has_children: bool = False
    class_count: int = 0


class PropertyInfo(BaseModel):
    uri: str
    local_name: str
    range_uri: str | None = None
    range_local_name: str | None = None
    datatype: str | None = None
    is_required: bool = False
    min_cardinality: int | None = None
    max_cardinality: int | None = None
    exact_cardinality: int | None = None
    restriction_kind: str = "some"


class ClassDetail(BaseModel):
    uri: str
    local_name: str
    label: str = ""
    definition: str = ""
    module: str = ""
    parent_uris: list[str] = []
    parent_names: list[str] = []
    properties: list[PropertyInfo] = []
    disjoint_with: list[str] = []
    named_individuals: list[str] = []
    is_abstract: bool = False


class ClassSummary(BaseModel):
    uri: str
    local_name: str
    label: str = ""
    module: str = ""


class SearchResult(BaseModel):
    query: str
    total: int
    results: list[ClassSummary]


class GraphNode(BaseModel):
    id: str
    label: str
    type: str = "class"  # class | property | individual
    uri: str = ""
    module: str = ""
    is_selected: bool = False
    group: int = 0  # for coloring


class GraphEdge(BaseModel):
    source: str
    target: str
    label: str = ""
    type: str = "subclass"  # subclass | property | disjoint


class GraphData(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ExpandSelectionRequest(BaseModel):
    uris: list[str]
    include_properties: str = "all"  # "all" | "required" | "optional"


# ── Model generation ─────────────────────────────────────────────────


class GenerateModelsRequest(BaseModel):
    class_uris: list[str]
    include_ancestors: bool = True
    generate_relationships: bool = True


class GeneratedField(BaseModel):
    name: str
    python_type: str
    is_required: bool = False
    is_relationship: bool = False
    description: str = ""
    target_class: str | None = None


class GeneratedModel(BaseModel):
    class_name: str
    uri: str
    base_classes: list[str] = []
    fields: list[GeneratedField] = []
    docstring: str = ""


class GenerateModelsResponse(BaseModel):
    models: list[GeneratedModel]
    relationships: list[GraphEdge]
    python_code: str = ""


# ── Resolver configuration ───────────────────────────────────────────


class ResolverTypeInfo(BaseModel):
    type: str
    label: str
    description: str
    config_schema: dict = {}


class ResolverConfigRequest(BaseModel):
    entity_name: str
    resolver_type: str  # duckdb | snowflake | s3 | api
    config: dict = {}
    field_mapping: dict[str, str] = {}  # ontology_field -> physical_column


class ResolverConfigResponse(BaseModel):
    entity_name: str
    resolver_type: str
    config: dict = {}
    field_mapping: dict[str, str] = {}
    is_configured: bool = False


class ResolverTestResult(BaseModel):
    entity_name: str
    success: bool
    message: str = ""
    sample_data: list[dict] = []
    row_count: int = 0


# ── Agent config export ──────────────────────────────────────────────


class AgentMetadata(BaseModel):
    name: str = "FIBO Domain Agent"
    instructions: str = ""
    cache_type: str = "memory"  # memory | redis
    cache_url: str | None = None


class AgentConfigExport(BaseModel):
    metadata: AgentMetadata
    selected_classes: list[str]  # URIs
    resolver_configs: list[ResolverConfigRequest]
    ontology_source: str = "fibo"  # fibo | custom


class AgentConfigPreview(BaseModel):
    python_code: str
    json_config: dict
    validation_errors: list[str] = []


class SavedConfig(BaseModel):
    id: str
    name: str
    created_at: str
    class_count: int
    resolver_count: int
