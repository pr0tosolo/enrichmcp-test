"""Ontology browsing API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from ..schemas import (
    ClassDetail,
    ClassSummary,
    ExpandSelectionRequest,
    GraphData,
    OntologyModuleInfo,
    OntologyTreeNode,
    PropertyInfo,
    SearchResult,
)

router = APIRouter(prefix="/api/ontology", tags=["ontology"])

# Service injected at startup
_service = None


def set_service(service):
    global _service
    _service = service


def _svc():
    if _service is None:
        raise HTTPException(500, "Ontology service not initialized")
    return _service


@router.get("/modules", response_model=list[OntologyModuleInfo])
async def list_modules():
    """List all top-level ontology modules."""
    return _svc().get_modules()


@router.get("/tree/{module}", response_model=OntologyTreeNode)
async def get_tree(module: str, depth: int = Query(3, ge=1, le=10)):
    """Get hierarchical tree for a module."""
    return _svc().get_tree(module, depth=depth)


@router.get("/class", response_model=ClassDetail)
async def get_class(uri: str = Query(..., description="Full class URI or local name")):
    """Get full detail for an ontology class."""
    cls = _svc().get_class(uri)
    if cls is None:
        raise HTTPException(404, f"Class not found: {uri}")
    return ClassDetail(
        uri=cls.uri,
        local_name=cls.local_name,
        label=cls.label,
        definition=cls.definition,
        module=cls.module,
        parent_uris=cls.parent_uris,
        parent_names=cls.parent_names,
        properties=[
            PropertyInfo(
                uri=p.uri,
                local_name=p.local_name,
                range_uri=p.range_uri,
                range_local_name=p.range_local_name,
                datatype=p.datatype,
                is_required=p.is_required,
                min_cardinality=p.min_cardinality,
                max_cardinality=p.max_cardinality,
                exact_cardinality=p.exact_cardinality,
                restriction_kind=p.restriction_kind,
            )
            for p in cls.properties
        ],
        disjoint_with=cls.disjoint_with,
        named_individuals=cls.named_individuals,
        is_abstract=cls.is_abstract,
    )


@router.get("/hierarchy")
async def get_hierarchy(uri: str = Query(...)):
    """Get ancestor chain for a class."""
    chain = _svc().get_hierarchy(uri)
    return [
        ClassSummary(uri=c.uri, local_name=c.local_name, label=c.label, module=c.module)
        for c in chain
    ]


@router.get("/subclasses")
async def get_subclasses(uri: str = Query(...)):
    """Get direct children of a class."""
    children = _svc().get_subclasses(uri)
    return [
        ClassSummary(uri=c.uri, local_name=c.local_name, label=c.label, module=c.module)
        for c in children
    ]


@router.post("/expand-selection")
async def expand_selection(request: ExpandSelectionRequest):
    """Intelligently expand a class selection to include related classes.

    Parameters:
        request: Expansion request with URIs and property inclusion mode

    Includes:
    - Classes referenced by object properties (filtered by include_properties)
    - Child classes if the selected class is abstract
    """
    return _svc().expand_selection(request.uris, include_properties=request.include_properties)


@router.get("/search", response_model=SearchResult)
async def search_classes(
    q: str = Query(..., min_length=1),
    limit: int = Query(50, ge=1, le=200),
):
    """Search ontology classes by name, label, or definition."""
    results = _svc().search(q, limit=limit)
    return SearchResult(
        query=q,
        total=len(results),
        results=[
            ClassSummary(uri=c.uri, local_name=c.local_name, label=c.label, module=c.module)
            for c in results
        ],
    )


@router.get("/graph", response_model=GraphData)
async def get_graph(
    uri: str = Query(...),
    depth: int = Query(2, ge=1, le=5),
):
    """Get graph data (nodes + edges) for D3 visualization."""
    data = _svc().get_graph_data(uri, depth=depth)
    return GraphData(
        nodes=[
            {
                "id": n["id"],
                "label": n["label"],
                "type": n["type"],
                "uri": n["uri"],
                "module": n["module"],
                "group": n["group"],
            }
            for n in data["nodes"]
        ],
        edges=data["edges"],
    )


@router.get("/classes-for-module")
async def classes_for_module(module: str = Query(...)):
    """Get all classes belonging to a module path."""
    classes = _svc().get_classes_for_module(module)
    return [
        ClassSummary(uri=c.uri, local_name=c.local_name, label=c.label, module=c.module)
        for c in classes
    ]
