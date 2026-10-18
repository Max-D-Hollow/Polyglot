"""Configuración de Polyglot: rutas, perfiles de modelos y red.

Los *perfiles* son el "model manager" de Polyglot: cambiar de motor es cambiar de
perfil, sin tocar la arquitectura. Ver Plan.md §7.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = Path(os.environ.get("POLYGLOT_MODELS", ROOT / "models"))
FRONTEND_DIR = ROOT / "frontend"

# ── Servidor ─────────────────────────────────────────────────────────────
HOST = os.environ.get("POLYGLOT_HOST", "127.0.0.1")
PORT = int(os.environ.get("POLYGLOT_PORT", "8000"))

# ── Límites de sesión ────────────────────────────────────────────────────
MAX_CHANNELS = int(os.environ.get("POLYGLOT_MAX_CHANNELS", "3"))
SAMPLE_RATE = 16_000  # el navegador remuestrea a 16 kHz mono antes de enviar

# ── TTS de alta calidad (yovoice, opcional) ──────────────────────────────
# Si no hay servicio yovoice, la UI usa la voz del navegador (SpeechSynthesis).
YOVOICE_URL = os.environ.get("POLYGLOT_YOVOICE_URL", "http://127.0.0.1:8080")
YOVOICE_TOKEN = os.environ.get("YOVOICE_API_TOKEN", "")
YOVOICE_MODEL = os.environ.get("POLYGLOT_YOVOICE_MODEL", "kokoro-82m-q8")
YOVOICE_TIMEOUT = float(os.environ.get("POLYGLOT_YOVOICE_TIMEOUT", "30"))

# ── Perfiles de modelos ──────────────────────────────────────────────────
# `asr` y `mt` son rutas dentro de models/. `compute` lo entiende CTranslate2.
PROFILES: dict[str, dict] = {
    "lite": {  # Mac mini M1 · 8 GB · CPU. Perfil por defecto.
        # Medido en un M1: float32 va más rápido que int8 (los kernels int8 de
        # ARM son peores) y 8 hilos dan ~4× tiempo real con marcas de palabra.
        "asr": "faster-whisper-small",
        "asr_compute": "float32",
        "mt": "nllb-200-distilled-600M-ct2",
        "mt_compute": "int8",
        "threads": 8,
    },
    "balanced": {  # portátil con GPU modesta
        "asr": "faster-whisper-small",
        "asr_compute": "float16",
        "mt": "nllb-200-distilled-600M-ct2",
        "mt_compute": "int8_float16",
        "threads": 8,
    },
    "quality": {  # servidor con GPU: apuntar a large-v3 / NLLB-1.3B
        "asr": "faster-whisper-small",
        "asr_compute": "float16",
        "mt": "nllb-200-distilled-600M-ct2",
        "mt_compute": "float16",
        "threads": 8,
    },
}

PROFILE = os.environ.get("POLYGLOT_PROFILE", "lite")


def profile() -> dict:
    return PROFILES.get(PROFILE, PROFILES["lite"])


def model_path(key: str) -> Path:
    """Ruta absoluta del modelo del perfil activo."""
    return MODELS_DIR / profile()[key]
