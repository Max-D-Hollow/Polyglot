#!/usr/bin/env bash
# Arranca Polyglot.
#
#   ./scripts/run.sh                 → solo tu máquina (127.0.0.1:8000)
#   POLYGLOT_HOST=0.0.0.0 ./scripts/run.sh   → accesible en la red local
#   POLYGLOT_PROFILE=balanced ./scripts/run.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -x .venv/bin/python ]; then
  echo "Falta el entorno. Ejecuta primero ./scripts/setup.sh" >&2
  exit 1
fi

exec .venv/bin/python -m uvicorn backend.main:app \
  --host "${POLYGLOT_HOST:-127.0.0.1}" \
  --port "${POLYGLOT_PORT:-8000}"
