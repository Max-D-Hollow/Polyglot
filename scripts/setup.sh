#!/usr/bin/env bash
# Instala Polyglot: entorno Python 3.12 + dependencias + modelos.
# Idempotente: se puede repetir sin miedo.
set -euo pipefail
cd "$(dirname "$0")/.."

# /Volumes/VM está en otro sistema de ficheros que la caché de uv: sin hardlinks.
export UV_LINK_MODE=copy

echo "▸ Entorno virtual"
if [ ! -x .venv/bin/python ]; then
  find .venv -delete 2>/dev/null || true   # por si quedó a medias
  uv venv --python 3.12 .venv
fi

echo "▸ Dependencias"
uv pip install --python .venv/bin/python -r requirements.txt

echo "▸ Modelos"
uvx --from huggingface_hub hf download \
  Systran/faster-whisper-small \
  --local-dir models/faster-whisper-small
uvx --from huggingface_hub hf download \
  entai2965/nllb-200-distilled-600M-ctranslate2 \
  --local-dir models/nllb-200-distilled-600M-ct2

echo "▸ Comprobación"
.venv/bin/python - <<'PY'
import numpy, ctranslate2, faster_whisper, transformers, fastapi
print(f"  numpy {numpy.__version__} · ct2 {ctranslate2.__version__} · "
      f"transformers {transformers.__version__} · fastapi {fastapi.__version__}")
PY

echo "✓ Listo. Arranca con ./scripts/run.sh"
