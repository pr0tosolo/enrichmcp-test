"""Resolver configuration API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import ResolverConfigRequest, ResolverConfigResponse, ResolverTestResult, ResolverTypeInfo

router = APIRouter(prefix="/api/resolvers", tags=["resolvers"])

_service = None


def set_service(service):
    global _service
    _service = service


def _svc():
    if _service is None:
        raise HTTPException(500, "Resolver service not initialized")
    return _service


@router.get("/types", response_model=list[ResolverTypeInfo])
async def list_resolver_types():
    """Get available resolver types with config schemas."""
    return _svc().get_types()


@router.post("/configure", response_model=ResolverConfigResponse)
async def configure_resolver(req: ResolverConfigRequest):
    """Configure a resolver for an entity."""
    result = _svc().configure(
        req.entity_name,
        req.resolver_type,
        req.config,
        req.field_mapping,
    )
    return result


@router.get("/config/{entity_name}", response_model=ResolverConfigResponse)
async def get_resolver_config(entity_name: str):
    """Get current resolver config for an entity."""
    cfg = _svc().get_config(entity_name)
    if cfg is None:
        return ResolverConfigResponse(
            entity_name=entity_name,
            resolver_type="",
            is_configured=False,
        )
    return cfg


@router.get("/configs")
async def get_all_configs():
    """Get all resolver configurations."""
    return _svc().get_all_configs()


@router.post("/test/{entity_name}", response_model=ResolverTestResult)
async def test_resolver(entity_name: str):
    """Test resolver connectivity and return sample data."""
    return await _svc().test_resolver(entity_name)


@router.get("/duckdb/tables")
async def list_duckdb_tables():
    """List available DuckDB tables."""
    return _svc().duckdb.get_tables()


@router.get("/duckdb/preview/{table_name}")
async def preview_duckdb_table(table_name: str, limit: int = 20):
    """Preview DuckDB table data and schema."""
    return _svc().duckdb.preview_table(table_name, limit=limit)
