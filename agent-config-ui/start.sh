#!/bin/bash
# Start the Agent Memory Config UI
# Usage: ./start.sh [FIBO_MODULES]
#
# Examples:
#   ./start.sh                    # Load LOAN module only (fast)
#   ./start.sh "LOAN,FND,FBC"    # Load multiple modules
#   ./start.sh "LOAN,FND,FBC,BE,SEC"  # Load most modules

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Python virtualenv
VENV="${SCRIPT_DIR}/../enrichmcp-test/.venv/bin"
if [ ! -f "${VENV}/python" ]; then
    echo "ERROR: Python venv not found at ${VENV}"
    echo "Run: python -m venv ../enrichmcp-test/.venv && ${VENV}/pip install fastapi uvicorn rdflib duckdb"
    exit 1
fi

# Default: load LOAN module (fast startup, ~86 classes)
export FIBO_MODULES="${1:-LOAN}"

echo ""
echo "  ╔══════════════════════════════════════════╗"
echo "  ║    Agent Memory Configuration Tool       ║"
echo "  ╚══════════════════════════════════════════╝"
echo ""
echo "  Loading FIBO modules: ${FIBO_MODULES}"
echo ""
echo "  Backend:  http://127.0.0.1:8000"
echo "  API Docs: http://127.0.0.1:8000/docs"
echo "  Frontend: http://localhost:5173 (run npm dev separately)"
echo ""

# Start backend
exec "${VENV}/uvicorn" backend.main:app --host 127.0.0.1 --port 8000 --reload
