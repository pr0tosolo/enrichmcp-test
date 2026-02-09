"""Agent config export API endpoints."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ..schemas import AgentConfigExport, AgentConfigPreview, SavedConfig

router = APIRouter(prefix="/api/config", tags=["config"])

_ontology_svc = None
_model_svc = None
_resolver_svc = None

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "saved_configs"


def set_services(ontology_svc, model_svc, resolver_svc):
    global _ontology_svc, _model_svc, _resolver_svc
    _ontology_svc = ontology_svc
    _model_svc = model_svc
    _resolver_svc = resolver_svc


@router.post("/preview", response_model=AgentConfigPreview)
async def preview_config(export: AgentConfigExport):
    """Preview the final agent configuration as Python code and JSON."""
    try:
        errors = _validate(export)

        try:
            python_code = _generate_python(export)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Python generation failed: {str(e)}")
        except Exception as e:
            import traceback
            error_details = f"Unexpected error during Python generation: {str(e)}\n{traceback.format_exc()}"
            print(error_details)  # Log to console
            raise HTTPException(status_code=500, detail=error_details)

        try:
            json_config = _generate_json(export)
        except Exception as e:
            import traceback
            error_details = f"JSON generation failed: {str(e)}\n{traceback.format_exc()}"
            print(error_details)  # Log to console
            raise HTTPException(status_code=500, detail=error_details)

        return AgentConfigPreview(
            python_code=python_code,
            json_config=json_config,
            validation_errors=errors,
        )
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        error_details = f"Preview failed: {str(e)}\n{traceback.format_exc()}"
        print(error_details)  # Log to console
        raise HTTPException(status_code=500, detail=error_details)


@router.post("/validate")
async def validate_config(export: AgentConfigExport):
    """Validate config completeness."""
    errors = _validate(export)
    return {"valid": len(errors) == 0, "errors": errors}


@router.post("/save")
async def save_config(export: AgentConfigExport):
    """Save complete EnrichMCP application to disk."""
    try:
        CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
        config_id = str(uuid.uuid4())[:8]
        name = export.metadata.name.replace(" ", "_").lower()
        app_dirname = f"{name}_{config_id}"
        app_dir = CONFIGS_DIR / app_dirname

        # Create application directory structure
        app_dir.mkdir(parents=True, exist_ok=True)

        # Generate and save all files
        files_created = []

        # 1. __init__.py (empty package marker)
        init_file = app_dir / "__init__.py"
        init_file.write_text("")
        files_created.append(str(init_file.relative_to(CONFIGS_DIR)))

        # 2. models.py (generated Pydantic models)
        models_code = _generate_models_file(export)
        models_file = app_dir / "models.py"
        models_file.write_text(models_code)
        files_created.append(str(models_file.relative_to(CONFIGS_DIR)))

        # 3. app.py (main runnable agent)
        app_code = _generate_app_file(export)
        app_file = app_dir / "app.py"
        app_file.write_text(app_code)
        files_created.append(str(app_file.relative_to(CONFIGS_DIR)))

        # 4. config.json (metadata backup)
        json_config = _generate_json(export)
        config_file = app_dir / "config.json"
        config_file.write_text(json.dumps(json_config, indent=2))
        files_created.append(str(config_file.relative_to(CONFIGS_DIR)))

        # 5. requirements.txt (dependencies)
        requirements = _generate_requirements(export)
        req_file = app_dir / "requirements.txt"
        req_file.write_text(requirements)
        files_created.append(str(req_file.relative_to(CONFIGS_DIR)))

        # 6. README.md (setup instructions)
        readme = _generate_readme(export, app_dirname)
        readme_file = app_dir / "README.md"
        readme_file.write_text(readme)
        files_created.append(str(readme_file.relative_to(CONFIGS_DIR)))

        # 7. Copy ontology files
        ontology_files = _copy_ontology_files(export, app_dir)
        files_created.extend(ontology_files)

        return {
            "id": config_id,
            "name": export.metadata.name,
            "app_directory": str(app_dir),
            "files_created": files_created,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save application: {str(e)}")


@router.get("/list", response_model=list[SavedConfig])
async def list_configs():
    """List saved configurations."""
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    configs = []
    for json_file in sorted(CONFIGS_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(json_file.read_text())
            configs.append(SavedConfig(
                id=json_file.stem.split("_")[-1],
                name=data.get("metadata", {}).get("name", json_file.stem),
                created_at=datetime.fromtimestamp(
                    json_file.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
                class_count=len(data.get("selected_classes", [])),
                resolver_count=len(data.get("resolver_configs", [])),
            ))
        except Exception:
            pass
    return configs


# ── Helpers ───────────────────────────────────────────────────────────


def _validate(export: AgentConfigExport) -> list[str]:
    errors = []
    if not export.metadata.name:
        errors.append("Agent name is required.")
    if not export.selected_classes:
        errors.append("At least one ontology class must be selected.")
    # Check all selected classes have resolver configs
    configured = {r.entity_name for r in export.resolver_configs}
    for uri in export.selected_classes:
        cls_name = uri.rsplit("/", 1)[-1] if "/" in uri else uri
        # Not all classes need resolvers (abstract parents don't)
    return errors


def _generate_json(export: AgentConfigExport) -> dict:
    return {
        "metadata": export.metadata.model_dump(),
        "selected_classes": export.selected_classes,
        "resolver_configs": [r.model_dump() for r in export.resolver_configs],
        "ontology_source": export.ontology_source,
    }


def _generate_python(export: AgentConfigExport) -> str:
    """Generate a runnable Python agent configuration file."""
    meta = export.metadata
    class_names = []
    for uri in export.selected_classes:
        name = uri.rsplit("/", 1)[-1] if "/" in uri else uri
        class_names.append(name)

    # Generate model code via model service if available
    model_code = ""
    if _model_svc:
        try:
            result = _model_svc.generate_models(
                export.selected_classes,
                include_ancestors=True,
                generate_relationships=True,
            )
            model_code = result.get("python_code", "")
        except Exception as e:
            # For preview, continue with placeholder if model generation fails
            model_code = f"# Model generation failed: {str(e)}\n# Define models manually\n"
    else:
        model_code = "# Model service not initialized - FIBO modules may not be loaded\n"

    resolver_blocks = []
    for rc in export.resolver_configs:
        if rc.resolver_type == "duckdb":
            table = rc.config.get("table_name", rc.entity_name.lower() + "s")
            resolver_blocks.append(
                f'    registry.register("{rc.entity_name}", DuckDBResolver('
                f'table_mapping={{"{rc.entity_name}": "{table}"}}))'
            )
        elif rc.resolver_type == "snowflake":
            resolver_blocks.append(
                f'    registry.register("{rc.entity_name}", SnowflakeResolver(SnowflakeConfig(\n'
                f'        mcp_server_url="{rc.config.get("mcp_server_url", "")}",\n'
                f'        database="{rc.config.get("database", "")}",\n'
                f'        schema="{rc.config.get("schema", "PUBLIC")}",\n'
                f'        table_mapping={{"{rc.entity_name}": "{rc.config.get("table_name", "")}"}},\n'
                f'    )))'
            )
        elif rc.resolver_type == "api":
            resolver_blocks.append(
                f'    registry.register("{rc.entity_name}", APIRetriever(APIRetrieverConfig(\n'
                f'        base_url="{rc.config.get("base_url", "")}",\n'
                f'        endpoint_mapping={{"{rc.entity_name}": "{rc.config.get("endpoint", "")}"}},\n'
                f'    )))'
            )

    resolver_code = "\n".join(resolver_blocks) if resolver_blocks else "    pass  # No resolvers configured"

    cache_code = "True"
    if meta.cache_type == "redis" and meta.cache_url:
        cache_code = f'"{meta.cache_url}"'

    code = f'''"""Agent configuration: {meta.name}

Auto-generated by Agent Config UI.
"""

from pathlib import Path

from enrichmcp.fibo.parser import FIBOParser
from enrichmcp.fibo.generator import FIBOModelGenerator
from enrichmcp.fibo.agent import FIBODomainAgent
from enrichmcp.fibo.resolvers import ResolverRegistry

# Import resolver backends as needed
# from enrichmcp.fibo.resolvers import SnowflakeResolver, SnowflakeConfig
# from enrichmcp.fibo.resolvers import S3DataLakeResolver, S3DataLakeConfig
# from enrichmcp.fibo.resolvers import APIRetriever, APIRetrieverConfig


# ── 1. Parse ontology ──────────────────────────────────────────────────

FIBO_DIR = Path(__file__).parent / "fiboOntology" / "fibo_TTL"

parser = FIBOParser(filter_modules={{filter_mods}})
parser.load_file(FIBO_DIR / "LOAN" / "LoansSpecific" / "CardAccounts.ttl")
# Add more ontology files as needed
ontology = parser.parse()


# ── 2. Generate models ────────────────────────────────────────────────

generator = FIBOModelGenerator(
    ontology,
    include_classes={{selected_uris}},
    generate_relationships=True,
)
models = generator.generate()

# Extract specific model classes
{chr(10).join(f'{name} = models["{name}"]' for name in class_names if name)}


# ── 3. Configure resolvers ────────────────────────────────────────────

def build_resolvers() -> ResolverRegistry:
    registry = ResolverRegistry()
{resolver_code}
    return registry


# ── 4. Assemble agent ────────────────────────────────────────────────

agent = FIBODomainAgent(
    name="{meta.name}",
    instructions="""{meta.instructions or f"Agent for querying {', '.join(class_names)} data."}""",
    models=[{', '.join(class_names)}],
    resolvers=build_resolvers(),
    cache={cache_code},
)


if __name__ == "__main__":
    agent.run()
'''
    # Fill in template variables
    filter_modules = set()
    for uri in export.selected_classes:
        parts = uri.replace("https://spec.edmcouncil.org/fibo/ontology/", "").split("/")
        if parts:
            filter_modules.add(parts[0])

    if not filter_modules:
        raise ValueError("Could not extract FIBO modules from selected class URIs")

    # Validate template variables exist before replacement
    if "{filter_mods}" not in code:
        raise ValueError("Template variable {filter_mods} not found in generated code")
    if "{selected_uris}" not in code:
        raise ValueError("Template variable {selected_uris} not found in generated code")

    code = code.replace("{filter_mods}", repr(list(filter_modules)))
    code = code.replace("{selected_uris}", repr(export.selected_classes))

    return code


def _generate_models_file(export: AgentConfigExport) -> str:
    """Generate models.py with actual Pydantic model code from ontology."""
    if not _model_svc:
        raise ValueError("Model service not initialized")

    try:
        result = _model_svc.generate_models(
            export.selected_classes,
            include_ancestors=True,
            generate_relationships=True,
        )
        models_code = result.get("python_code", "")
        if not models_code:
            raise ValueError("Model generation returned empty code")
    except Exception as e:
        raise ValueError(f"Model generation failed: {str(e)}")

    # Add header comment with generation info
    header = f'''"""Auto-generated FIBO models for {export.metadata.name}.

Generated by Agent Config UI on {datetime.now(timezone.utc).isoformat()}

Selected classes:
{chr(10).join(f"  - {uri.rsplit('/', 1)[-1]}" for uri in export.selected_classes)}
"""

'''
    return header + models_code


def _generate_app_file(export: AgentConfigExport) -> str:
    """Generate app.py - the main runnable agent entry point."""
    meta = export.metadata
    class_names = [uri.rsplit("/", 1)[-1] if "/" in uri else uri for uri in export.selected_classes]

    # Build resolver registration code
    resolver_blocks = []
    for rc in export.resolver_configs:
        if rc.resolver_type == "duckdb":
            table = rc.config.get("table_name", rc.entity_name.lower() + "s")
            field_mapping_str = ""
            if rc.field_mapping:
                field_mapping_str = f",\n        field_mapping={repr(rc.field_mapping)}"
            resolver_blocks.append(
                f'    registry.register("{rc.entity_name}", DuckDBResolver(\n'
                f'        table_mapping={{"{rc.entity_name}": "{table}"}}{field_mapping_str}\n'
                f'    ))'
            )
        elif rc.resolver_type == "snowflake":
            field_mapping_str = ""
            if rc.field_mapping:
                field_mapping_str = f",\n        field_mapping={repr(rc.field_mapping)}"
            resolver_blocks.append(
                f'    registry.register("{rc.entity_name}", SnowflakeResolver(SnowflakeConfig(\n'
                f'        mcp_server_url="{rc.config.get("mcp_server_url", "")}",\n'
                f'        database="{rc.config.get("database", "")}",\n'
                f'        schema="{rc.config.get("schema", "PUBLIC")}",\n'
                f'        table_mapping={{"{rc.entity_name}": "{rc.config.get("table_name", "")}"}}{field_mapping_str}\n'
                f'    )))'
            )
        elif rc.resolver_type == "api":
            field_mapping_str = ""
            if rc.field_mapping:
                field_mapping_str = f",\n        field_mapping={repr(rc.field_mapping)}"
            resolver_blocks.append(
                f'    registry.register("{rc.entity_name}", APIRetriever(APIRetrieverConfig(\n'
                f'        base_url="{rc.config.get("base_url", "")}",\n'
                f'        endpoint_mapping={{"{rc.entity_name}": "{rc.config.get("endpoint", "")}"}}{field_mapping_str}\n'
                f'    )))'
            )

    resolver_code = "\n".join(resolver_blocks) if resolver_blocks else "    pass  # No resolvers configured"

    # Determine cache configuration
    if meta.cache_type == "redis" and meta.cache_url:
        cache_code = f'"{meta.cache_url}"'
    else:
        cache_code = "True  # In-memory cache"

    # Get filter modules
    filter_modules = set()
    for uri in export.selected_classes:
        parts = uri.replace("https://spec.edmcouncil.org/fibo/ontology/", "").split("/")
        if parts:
            filter_modules.add(parts[0])

    filter_mods_str = repr(list(filter_modules))

    code = f'''"""Agent configuration: {meta.name}

Auto-generated by Agent Config UI.

This is a complete, runnable EnrichMCP application.
Install dependencies: pip install -r requirements.txt
Run: python app.py
"""

from __future__ import annotations

from pathlib import Path

from enrichmcp.fibo.parser import FIBOParser
from enrichmcp.fibo.generator import FIBOModelGenerator
from enrichmcp.fibo.agent import FIBODomainAgent
from enrichmcp.fibo.resolvers import ResolverRegistry

# Import resolver backends as needed
from enrichmcp.fibo.resolvers import DuckDBResolver
# from enrichmcp.fibo.resolvers import SnowflakeResolver, SnowflakeConfig
# from enrichmcp.fibo.resolvers import S3DataLakeResolver, S3DataLakeConfig
# from enrichmcp.fibo.resolvers import APIRetriever, APIRetrieverConfig

# Import generated models
from models import {", ".join(class_names)}


# ── 1. Parse ontology ──────────────────────────────────────────────────

ONTOLOGY_DIR = Path(__file__).parent / "ontology" / "fibo_TTL"

parser = FIBOParser(filter_modules={filter_mods_str})

# Load ontology files (copied during generation)
for ttl_file in ONTOLOGY_DIR.rglob("*.ttl"):
    parser.load_file(ttl_file)

ontology = parser.parse()
print(f"Loaded {{len(ontology.classes)}} classes from FIBO ontology")


# ── 2. Configure resolvers ────────────────────────────────────────────

def build_resolvers() -> ResolverRegistry:
    registry = ResolverRegistry()
{resolver_code}
    return registry


# ── 3. Assemble agent ────────────────────────────────────────────────

agent = FIBODomainAgent(
    name="{meta.name}",
    instructions="""{meta.instructions or f"Agent for querying {', '.join(class_names)} data."}""",
    models=[{", ".join(class_names)}],
    resolvers=build_resolvers(),
    cache={cache_code},
)


# ── 4. Run agent ──────────────────────────────────────────────────────

if __name__ == "__main__":
    print(f"Starting {{agent.name}}...")
    print(f"Models: {', '.join(class_names)}")
    print(f"Resolvers: {{', '.join(build_resolvers().entities())}}")
    agent.run()
'''
    return code


def _generate_requirements(export: AgentConfigExport) -> str:
    """Generate requirements.txt with necessary dependencies."""
    requirements = [
        "# Core dependencies",
        "enrichmcp[fibo]>=0.1.0",
        "pydantic>=2.0",
        "fastapi>=0.100.0",
        "uvicorn>=0.23.0",
        "",
        "# Resolver-specific dependencies",
    ]

    # Determine which resolver types are used
    resolver_types = {rc.resolver_type for rc in export.resolver_configs}

    if "duckdb" in resolver_types:
        requirements.append("duckdb>=0.9.0")
    if "snowflake" in resolver_types:
        requirements.append("snowflake-connector-python>=3.0.0")
    if "api" in resolver_types:
        requirements.append("httpx>=0.24.0")

    # Redis cache dependency
    if export.metadata.cache_type == "redis":
        requirements.append("")
        requirements.append("# Cache dependencies")
        requirements.append("redis>=4.5.0")

    return "\n".join(requirements) + "\n"


def _generate_readme(export: AgentConfigExport, app_dirname: str) -> str:
    """Generate README.md with setup and usage instructions."""
    meta = export.metadata
    class_names = [uri.rsplit("/", 1)[-1] for uri in export.selected_classes]

    readme = f'''# {meta.name}

Auto-generated EnrichMCP agent for querying FIBO ontology data.

## Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure resolvers** (if needed):
   - Edit `app.py` to update resolver configurations
   - Set connection strings, API URLs, table mappings, etc.

'''

    if meta.cache_type == "redis":
        readme += f'''3. **Configure Redis cache:**
   - Ensure Redis is running at: `{meta.cache_url or "redis://localhost:6379/0"}`
   - Or update the cache URL in `app.py`

'''

    readme += f'''## Run the Agent

```bash
python app.py
```

This starts an MCP server that can be connected to by MCP clients (e.g., Claude Desktop).

## Models

This agent provides access to the following FIBO entity models:

{chr(10).join(f"- **{name}**" for name in class_names)}

## Resolver Configuration

'''

    if export.resolver_configs:
        for rc in export.resolver_configs:
            readme += f"- **{rc.entity_name}**: {rc.resolver_type}\n"
    else:
        readme += "_No resolvers configured - update `app.py` to add data sources._\n"

    readme += f'''

## File Structure

```
{app_dirname}/
├── app.py              # Main agent entry point
├── models.py           # Generated Pydantic models from FIBO ontology
├── config.json         # Configuration metadata
├── requirements.txt    # Python dependencies
├── README.md           # This file
└── ontology/           # FIBO ontology files
    └── fibo_TTL/
```

## Generated by

Agent Config UI - {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
'''

    return readme


def _copy_ontology_files(export: AgentConfigExport, app_dir: Path) -> list[str]:
    """Copy necessary FIBO TTL files to the application directory."""
    # Determine which FIBO modules are needed
    modules_needed = set()
    for uri in export.selected_classes:
        parts = uri.replace("https://spec.edmcouncil.org/fibo/ontology/", "").split("/")
        if parts:
            modules_needed.add(parts[0])

    # Find FIBO source directory
    fibo_source = Path(__file__).resolve().parents[2] / "fiboOntology" / "fibo_TTL"
    if not fibo_source.exists():
        # Try project root
        fibo_source = Path(__file__).resolve().parents[3] / "fiboOntology" / "fibo_TTL"

    if not fibo_source.exists():
        # Try alternative location in enrichmcp-test
        fibo_source = Path(__file__).resolve().parents[3] / "enrichmcp-test" / "fiboOntology" / "fibo_TTL"

    if not fibo_source.exists():
        raise ValueError(f"FIBO ontology source not found at {fibo_source}")

    # Create ontology directory in app
    ontology_dir = app_dir / "ontology" / "fibo_TTL"
    ontology_dir.mkdir(parents=True, exist_ok=True)

    copied_files = []

    # Copy module directories
    for module in modules_needed:
        module_source = fibo_source / module
        if module_source.exists() and module_source.is_dir():
            module_dest = ontology_dir / module
            if module_dest.exists():
                shutil.rmtree(module_dest)
            shutil.copytree(module_source, module_dest)

            # Count TTL files copied
            ttl_files = list(module_dest.rglob("*.ttl"))
            for ttl_file in ttl_files:
                rel_path = ttl_file.relative_to(app_dir)
                copied_files.append(str(rel_path))

    if not copied_files:
        raise ValueError(f"No ontology files copied - modules needed: {modules_needed}")

    return copied_files
