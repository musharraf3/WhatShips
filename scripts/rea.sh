#!/usr/bin/env bash
# Run a project-local REA under a project-local Node 22 (installed into .tools/, not committed).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$ROOT/.tools/node-v22.23.3-win-x64:$PATH"
exec "$ROOT/.tools/rea/node_modules/.bin/rea" "$@"
