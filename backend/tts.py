"""Voz de alta calidad mediante el servicio HTTP de yovoice. Opcional.

Si no hay servicio levantado, la UI usa `SpeechSynthesis` del navegador: coste cero
y latencia casi nula, aunque la voz es la del sistema. El motor se elige en la UI.

yovoice no hace streaming: genera audio completo por petición. Por eso la síntesis
se hace **por segmento confirmado** y en segundo plano, para no bloquear la captura.

Se usa `urllib` en lugar de un cliente HTTP para no añadir dependencias.
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger("polyglot.tts")

# yovoice documenta la voz integrada como "speaker id", pero no fija el nombre del
# campo y sólo dice que el HTTP usa "top-level voice settings". Probado contra
# yovoice 0.2.1 con Kokoro: el campo aceptado es **`speaker`** (`speakerId` da 400).
# Se prueban en orden y se recuerda el que funcione, por si cambia de versión.
_SPEAKER_KEYS = ("speakerId", "speaker", "voiceId", "voice")


class YovoiceTTS:
    def __init__(self, url: str, token: str, model: str, timeout: float = 30.0) -> None:
        self.url = url.rstrip("/")
        self.token = token
        self.model = model
        self.timeout = timeout
        self._key: str | None = None

    # ── Diagnóstico ──────────────────────────────────────────────────────

    def available(self) -> bool:
        try:
            self._request("GET", "/v1/status")
            return True
        except Exception:
            return False

    # ── Síntesis ─────────────────────────────────────────────────────────

    def speak(self, text: str, speaker: str | None) -> bytes | None:
        """Devuelve un WAV (bytes) o None si el servicio no está disponible."""
        text = text.strip()
        if not text:
            return None

        keys = [self._key] if self._key else list(_SPEAKER_KEYS)
        for key in keys:
            payload = {"text": text, "modelId": self.model}
            if speaker:
                payload[key] = speaker
            try:
                return self._request("POST", "/v1/generate", payload)
            except urllib.error.HTTPError as exc:
                # 400 = campo desconocido: probar el siguiente nombre.
                if exc.code == 400 and self._key is None:
                    continue
                log.warning("yovoice %s: %s", exc.code, exc.read()[:200])
                return None
            except Exception as exc:  # servicio caído, timeout, IPv6…
                log.warning("yovoice no disponible: %s", exc)
                return None
        return None

    # ── Interno ──────────────────────────────────────────────────────────

    def _request(self, method: str, path: str, payload: dict | None = None) -> bytes:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method)
        if payload is not None:
            req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=self.timeout) as response:
            body = response.read()
        if payload is not None and self._key is None:
            # Primer éxito: fijar el nombre del campo que ha aceptado el servicio.
            for key in _SPEAKER_KEYS:
                if key in payload:
                    self._key = key
                    break
        return body
