"""Domain agent configurator for FIBO-based EnrichMCP applications.

Assembles an :class:`EnrichMCP` application from FIBO-generated models,
resolver backends, and optional Redis caching into a ready-to-run
domain agent.
"""

from __future__ import annotations

import logging
from typing import Any

from fastmcp import Context

from enrichmcp.app import EnrichMCP
from enrichmcp.cache import CacheBackend, MemoryCache, RedisCache
from enrichmcp.context import get_enrich_context
from enrichmcp.entity import EnrichModel
from enrichmcp.pagination import PageResult

from .resolvers import ResolverBackend, ResolverRegistry

logger = logging.getLogger(__name__)


class FIBODomainAgent:
    """Configure and assemble a domain-specific FIBO agent.

    This is the top-level entry point for users who want to stand up
    an MCP-based agent backed by FIBO ontology models.

    Parameters
    ----------
    name:
        Agent/application name (shown in MCP metadata).
    instructions:
        Instructions string for the agent describing its domain.
    models:
        List of :class:`EnrichModel` subclasses (typically generated
        from the FIBO ontology) to register as entities.
    resolvers:
        A :class:`ResolverRegistry` that maps entity names to data
        source backends.
    cache:
        Optional cache backend.  Pass ``True`` for in-memory caching,
        a Redis URL string for Redis-backed caching, or a
        :class:`CacheBackend` instance for custom backends.
    lifespan:
        Optional async context manager for application lifecycle.

    Example
    -------
    ::

        agent = FIBODomainAgent(
            name="Credit Card Agent",
            instructions="Agent for querying credit card data from the FIBO ontology.",
            models=[CreditCard, CreditCardAccount, ChaseBrandedCard],
            resolvers=resolver_registry,
            cache="redis://localhost:6379/0",
        )
        agent.run()

    """

    def __init__(
        self,
        name: str,
        instructions: str,
        models: list[type[EnrichModel]],
        resolvers: ResolverRegistry | None = None,
        cache: CacheBackend | str | bool | None = None,
        *,
        lifespan: Any = None,
    ) -> None:
        self.name = name
        self.instructions = instructions
        self._models = models
        self._resolvers = resolvers or ResolverRegistry()
        self._cache = self._build_cache(cache)
        self._lifespan = lifespan
        self._app: EnrichMCP | None = None

    # ── Public API ───────────────────────────────────────────────

    def build(self) -> EnrichMCP:
        """Assemble the :class:`EnrichMCP` application.

        This registers all models, wires up resolvers, and returns the
        fully configured application instance.
        """
        app = EnrichMCP(
            title=self.name,
            instructions=self.instructions,
            cache_backend=self._cache,
            lifespan=self._lifespan,
        )

        # Register each model as an entity
        for model_cls in self._models:
            app.entity(model_cls)

        # Wire resolvers: for each model, register a retrieve tool and
        # a get-by-id tool backed by the appropriate resolver.
        for model_cls in self._models:
            self._register_resolver_tools(app, model_cls)

        self._app = app
        logger.info(
            "Built FIBO domain agent '%s' with %d models",
            self.name,
            len(self._models),
        )
        return app

    def run(self, **options: Any) -> Any:
        """Build (if needed) and run the agent."""
        app = self._app or self.build()
        return app.run(**options)

    @property
    def app(self) -> EnrichMCP:
        """Return the built application (raises if not yet built)."""
        if self._app is None:
            raise RuntimeError("Call .build() or .run() first")
        return self._app

    # ── Internals ────────────────────────────────────────────────

    @staticmethod
    def _build_cache(
        cache: CacheBackend | str | bool | None,
    ) -> CacheBackend:
        """Normalise the cache argument to a CacheBackend."""
        if cache is None or cache is False:
            return MemoryCache()
        if cache is True:
            return MemoryCache()
        if isinstance(cache, str):
            return RedisCache(url=cache)
        return cache

    def _register_resolver_tools(
        self,
        app: EnrichMCP,
        model_cls: type[EnrichModel],
    ) -> None:
        """Register list and get-by-id tools backed by the resolver."""
        entity_name = model_cls.__name__
        resolver = self._resolvers.get(entity_name)
        if resolver is None:
            logger.debug(
                "No resolver registered for %s, skipping tool generation",
                entity_name,
            )
            return

        snake_name = _to_snake(entity_name)

        # --- List / search tool ---
        list_name = f"list_{snake_name}s"
        list_desc = (
            f"Search and list {entity_name} records. "
            f"Supports filtering by any field."
        )

        self._register_list_tool(app, list_name, list_desc, entity_name, model_cls, resolver)

        # --- Get by ID tool ---
        get_name = f"get_{snake_name}"
        get_desc = f"Get a single {entity_name} record by its identifier."

        self._register_get_tool(app, get_name, get_desc, entity_name, model_cls, resolver)

    @staticmethod
    def _register_list_tool(
        app: EnrichMCP,
        tool_name: str,
        tool_desc: str,
        entity_name: str,
        model_cls: type[EnrichModel],
        resolver: ResolverBackend,
    ) -> None:
        """Create and register a paginated list/search tool."""

        async def list_resource(
            page: int = 1,
            page_size: int = 20,
            filter_field: str | None = None,
            filter_value: str | None = None,
            ctx: Context | None = None,
        ) -> PageResult[EnrichModel]:
            if ctx is None:
                ctx = get_enrich_context()
            params: dict[str, Any] = {}
            if filter_field and filter_value:
                params[filter_field] = filter_value
            rows = await resolver.resolve(entity_name, params)
            start = (page - 1) * page_size
            end = start + page_size
            page_rows = rows[start:end]
            items = [model_cls(**row) for row in page_rows]
            return PageResult.create(
                items=items,
                page=page,
                page_size=page_size,
                total_items=len(rows),
                has_next=end < len(rows),
            )

        list_resource.__name__ = tool_name
        list_resource.__qualname__ = tool_name
        list_resource.__doc__ = tool_desc
        app.retrieve(name=tool_name, description=tool_desc)(list_resource)

    @staticmethod
    def _register_get_tool(
        app: EnrichMCP,
        tool_name: str,
        tool_desc: str,
        entity_name: str,
        model_cls: type[EnrichModel],
        resolver: ResolverBackend,
    ) -> None:
        """Create and register a get-by-id tool."""

        async def get_resource(
            record_id: str,
            ctx: Context | None = None,
        ) -> EnrichModel | None:
            if ctx is None:
                ctx = get_enrich_context()
            row = await resolver.resolve_one(entity_name, record_id)
            if row is None:
                return None
            return model_cls(**row)

        get_resource.__name__ = tool_name
        get_resource.__qualname__ = tool_name
        get_resource.__doc__ = tool_desc
        app.retrieve(name=tool_name, description=tool_desc)(get_resource)


# ── Helpers ──────────────────────────────────────────────────────────


def _to_snake(name: str) -> str:
    """Convert PascalCase to snake_case."""
    import re

    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()
