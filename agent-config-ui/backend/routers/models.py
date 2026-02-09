"""Model generation API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import GenerateModelsRequest, GenerateModelsResponse

router = APIRouter(prefix="/api/models", tags=["models"])

_service = None


def set_service(service):
    global _service
    _service = service


def _svc():
    if _service is None:
        raise HTTPException(500, "Model service not initialized")
    return _service


@router.post("/generate", response_model=GenerateModelsResponse)
async def generate_models(req: GenerateModelsRequest):
    """Generate Pydantic models from selected ontology classes."""
    result = _svc().generate_models(
        req.class_uris,
        include_ancestors=req.include_ancestors,
        generate_relationships=req.generate_relationships,
    )
    return result


@router.post("/preview")
async def preview_models(req: GenerateModelsRequest):
    """Preview what models would be generated without full generation."""
    return _svc().preview_models(
        req.class_uris,
        include_ancestors=req.include_ancestors,
    )


@router.post("/relationships")
async def get_relationships(class_uris: list[str]):
    """Get relationships between selected classes."""
    return _svc().get_relationships(class_uris)
