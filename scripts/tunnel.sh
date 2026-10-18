#!/usr/bin/env bash
# Enlace efímero para que otra persona pruebe Polyglot sin desplegar nada.
#
# ⚠️ La URL que imprime es PÚBLICA y sin autenticación mientras dure el túnel:
#    cualquiera que la tenga puede usar tu equipo para traducir. Compártela por
#    un canal privado y ciérrala con Ctrl-C al terminar. El audio nunca se guarda.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${POLYGLOT_PORT:-8000}"

if ! command -v cloudflared >/dev/null; then
  echo "Falta cloudflared.  brew install cloudflared" >&2
  exit 1
fi

if ! curl -sf "http://127.0.0.1:${PORT}/api/health" >/dev/null; then
  echo "Polyglot no responde en el puerto ${PORT}." >&2
  echo "Arráncalo en otra terminal:  ./scripts/run.sh" >&2
  exit 1
fi

echo "▸ Túnel efímero hacia http://127.0.0.1:${PORT}"
exec cloudflared tunnel --url "http://127.0.0.1:${PORT}"
