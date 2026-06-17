#!/usr/bin/env bash
# start.sh — Start Agent Office API server and optionally open the panel.
#
# Usage:
#   bash start.sh              # Start API server only
#   bash start.sh --open       # Start and open browser

set -euo pipefail

API_SCRIPT="$(cd "$(dirname "$0")/../mcp-server" && pwd)/api_server.py"
VENV_PYTHON="/c/Users/Dull/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe"

echo "🧚 Starting Agent Office API on http://localhost:3456"
echo "   Panel: http://localhost:3456/"
echo ""

if [ "${1:-}" = "--open" ]; then
    # Open browser (Windows)
    start http://localhost:3456/ 2>/dev/null || true
fi

exec "$VENV_PYTHON" "$API_SCRIPT"
