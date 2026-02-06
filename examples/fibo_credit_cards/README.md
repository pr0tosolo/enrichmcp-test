# FIBO Credit Cards Example

This example demonstrates the full FIBO-to-EnrichMCP workflow for credit card data:

1. **Parse** the FIBO ontology (Turtle/RDF format) to extract financial class definitions
2. **Generate** EnrichModel classes from OWL class definitions automatically
3. **Extend** base models with custom subclasses (e.g., Chase-branded cards)
4. **Configure** data-source resolvers (Snowflake MCP, S3 Data Lake MCP, REST API)
5. **Assemble** a domain-specific agent with optional Redis caching

## Quick Start (Demo Mode)

Run with a self-contained mini-ontology (no external files needed):

```bash
python app.py --demo
```

## With a Real FIBO Ontology

Download the FIBO production bundle from:
https://spec.edmcouncil.org/fibo/ontology/master/2025Q4/prod.ttl.zip

```bash
# Extract and run
unzip prod.ttl.zip
python app.py --ontology prod.ttl
```

## Architecture

```
FIBO Ontology (.ttl/.rdf)
        │
        ▼
┌─────────────────┐
│   FIBOParser     │  Parse OWL classes, restrictions, hierarchies
└────────┬────────┘
         ▼
┌─────────────────┐
│ FIBOModelGenerator│  Convert to EnrichModel subclasses
└────────┬────────┘
         ▼
┌─────────────────┐
│  fibo_subclass() │  Extend with custom domain fields
└────────┬────────┘
         ▼
┌─────────────────┐
│ ResolverRegistry │  Map models to data sources
│  ├─ Snowflake   │
│  ├─ S3 DataLake │
│  └─ REST API    │
└────────┬────────┘
         ▼
┌─────────────────┐
│ FIBODomainAgent  │  Assemble into MCP server
│  └─ Redis Cache  │
└─────────────────┘
```
