"""Traducción 1→N con NLLB-200 (CTranslate2).

Esta es la pieza que Polyglot aporta sobre la familia WhisperLiveKit: allí la
traducción es de **un solo destino por sesión**; aquí un único ASR alimenta varios
canales de destino a la vez, reutilizando el mismo modelo.

⚠️ Los pesos de NLLB-200 son **CC-BY-NC-4.0** (no comercial). Para uso comercial hay
que cambiar el motor de MT en `config.PROFILES`. Por eso este módulo es el único
sitio que conoce NLLB: sustituirlo no toca el resto del pipeline.
"""
from __future__ import annotations

import threading
import time

import ctranslate2
from transformers import AutoTokenizer

from . import languages


class Translator:
    """Traduce un texto a varios idiomas destino en una sola pasada."""

    def __init__(self, model_dir: str, compute_type: str = "int8", threads: int = 4) -> None:
        self._lock = threading.Lock()
        self._engine = ctranslate2.Translator(
            str(model_dir),
            device="cpu",
            compute_type=compute_type,
            inter_threads=1,
            intra_threads=threads,
        )
        # El tokenizador NLLB inyecta el token de idioma origen al codificar.
        self._tok = AutoTokenizer.from_pretrained(str(model_dir), src_lang="eng_Latn")

    def translate_many(self, text: str, src: str, targets: list[str]) -> dict[str, str]:
        """Traduce `text` (idioma `src`) a todos los `targets`. Devuelve {código: texto}.

        Un destino igual al origen se devuelve tal cual, sin pasar por el modelo.
        """
        text = text.strip()
        out: dict[str, str] = {}
        pending: list[str] = []
        for target in targets:
            if target == src:
                out[target] = text
            else:
                pending.append(target)
        if not text or not pending:
            return out

        with self._lock:
            self._tok.src_lang = languages.nllb(src)
            tokens = self._tok.convert_ids_to_tokens(self._tok.encode(text))
            # CTranslate2 espera un prefijo de destino por elemento del lote; el
            # origen se repite porque el lote es multi-destino, no multi-frase.
            prefixes = [[languages.nllb(t)] for t in pending]
            results = self._engine.translate_batch(
                [tokens] * len(pending),
                target_prefix=prefixes,
                beam_size=1,
                max_decoding_length=256,
                max_batch_size=len(pending),
            )
            for target, result in zip(pending, results):
                ids = self._tok.convert_tokens_to_ids(result.hypotheses[0])
                out[target] = self._tok.decode(ids, skip_special_tokens=True).strip()
        return out

    def warmup(self) -> float:
        """Primera inferencia: carga las tablas y mide. Devuelve ms."""
        t0 = time.perf_counter()
        self.translate_many("Hello, welcome to the conference.", "en", ["es"])
        return (time.perf_counter() - t0) * 1000
