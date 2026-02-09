"""Agent Config UI - FastAPI backend.

Serves the ontology browsing, model generation, resolver configuration,
and agent config export APIs. Also serves the React frontend static files.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .routers import config as config_router
from .routers import models as models_router
from .routers import ontology as ontology_router
from .routers import resolvers as resolvers_router
from .services.model_service import ModelService
from .services.ontology_service import OntologyService
from .services.resolver_service import ResolverService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Services (initialized on startup)
ontology_service = OntologyService()
model_service: ModelService | None = None
resolver_service = ResolverService()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load ontologies on startup."""
    global model_service

    # Load FIBO ontologies (can be overridden via env var)
    fibo_modules = os.environ.get("FIBO_MODULES", "LOAN,FND,FBC,BE").split(",")
    fibo_modules = [m.strip() for m in fibo_modules if m.strip()]

    logger.info("Loading FIBO modules: %s", fibo_modules)
    try:
        ontology_service.load_fibo(modules=fibo_modules)
    except Exception:
        logger.exception("Failed to load FIBO ontologies")
        # Continue anyway - user can load custom ontologies later

    # Initialize model service
    try:
        model_service = ModelService(ontology_service.ontology)
    except Exception:
        logger.warning("Model service init deferred (no ontology loaded)")

    # Wire up router services
    ontology_router.set_service(ontology_service)
    if model_service:
        models_router.set_service(model_service)
    resolvers_router.set_service(resolver_service)
    config_router.set_services(ontology_service, model_service, resolver_service)

    logger.info("Agent Config UI backend ready")
    yield
    logger.info("Shutting down")


app = FastAPI(
    title="Agent Memory Config UI",
    description="Configure AI agent memories using FIBO ontologies",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(ontology_router.router)
app.include_router(models_router.router)
app.include_router(resolvers_router.router)
app.include_router(config_router.router)


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    has_ontology = ontology_service._ontology is not None
    class_count = len(ontology_service.ontology.classes) if has_ontology else 0
    return {
        "status": "ok",
        "ontology_loaded": has_ontology,
        "class_count": class_count,
        "loaded_modules": list(ontology_service._loaded_modules),
    }


# Serve React frontend static files (after API routes)
FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
