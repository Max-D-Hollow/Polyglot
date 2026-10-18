"""Servidor de Polyglot: FastAPI + WebSocket.

Un único motor (ASR + MT) compartido entre conexiones; el estado de sala y canales es
por sesión. El audio se procesa en memoria y **nunca se escribe en disco**.

Protocolo WebSocket
-------------------
Cliente → servidor
  · texto  {"type":"start","floor":"es","channels":[{"id":"A","lang":"en","relay":null}],
            "active":"A","tts":"browser"|"kokoro"}
  · texto  {"type":"active","channel":"B"}     cambia el canal que suena
  · texto  {"type":"stop"}
  · bytes  PCM 16 kHz mono, entero con signo de 16 bits, little-endian

Servidor → cliente
  · {"type":"ready"}                                       motor cargado
  · {"type":"partial"|"final","seg":n,"floor":…,
     "translations":{"A":…},"latency":{…}}
  · {"type":"audio","seg":n,"channel":"A","wav":"<base64>"}
  · {"type":"error","message":…}
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, languages
from .asr import SAMPLE_RATE, StreamingASR, pcm_from_int16
from .mt import Translator
from .tts import YovoiceTTS

log = logging.getLogger("polyglot")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)

MT_THROTTLE_S = 0.6  # no traducir los parciales más a menudo que esto
CHANNEL_IDS = ("A", "B", "C", "D")


# ── Motor compartido ─────────────────────────────────────────────────────


class Engine:
    """ASR + MT + TTS. Se carga una sola vez y se comparte."""

    def __init__(self) -> None:
        from faster_whisper import WhisperModel

        profile = config.profile()
        log.info("cargando perfil «%s»…", config.PROFILE)
        self.asr = WhisperModel(
            str(config.model_path("asr")),
            device="cpu",
            compute_type=profile["asr_compute"],
            cpu_threads=profile["threads"],
        )
        self.translator = Translator(
            str(config.model_path("mt")), profile["mt_compute"], profile["threads"]
        )
        self.tts = YovoiceTTS(
            config.YOVOICE_URL, config.YOVOICE_TOKEN, config.YOVOICE_MODEL,
            config.YOVOICE_TIMEOUT,
        )
        log.info("motor listo (MT %.0f ms)", self.translator.warmup())


_engine: Engine | None = None
_engine_lock = asyncio.Lock()


async def get_engine() -> Engine:
    global _engine
    if _engine is None:
        async with _engine_lock:
            if _engine is None:
                _engine = await asyncio.to_thread(Engine)
    return _engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Precarga en segundo plano: la primera conexión no espera a los modelos.
    asyncio.create_task(get_engine())
    yield


app = FastAPI(title="Polyglot", lifespan=lifespan)


# ── Validación en la frontera de confianza ───────────────────────────────


def validate_config(cfg: dict) -> tuple[str, list[dict], str, str]:
    """Valida el mensaje de arranque. Lanza ValueError con un motivo legible."""
    if not isinstance(cfg, dict):
        raise ValueError("configuración inválida")

    floor = cfg.get("floor")
    if floor not in languages.FLOOR_CODES:
        raise ValueError(f"idioma de sala no reconocible: {floor!r}")

    raw = cfg.get("channels") or []
    if not isinstance(raw, list) or not raw:
        raise ValueError("hace falta al menos un canal")
    if len(raw) > config.MAX_CHANNELS:
        raise ValueError(f"máximo {config.MAX_CHANNELS} canales")

    channels: list[dict] = []
    for i, item in enumerate(raw):
        cid = CHANNEL_IDS[i]
        lang = (item or {}).get("lang")
        if lang not in languages.ALL_CODES:
            raise ValueError(f"idioma de destino desconocido: {lang!r}")
        channels.append({"id": cid, "lang": lang, "relay": None})

    # Los relés se resuelven después de conocer todos los canales, para poder
    # comprobar que la referencia existe y que no hay ciclos.
    for i, item in enumerate(raw):
        relay = (item or {}).get("relay")
        if not relay:
            continue
        index = CHANNEL_IDS.index(relay) if relay in CHANNEL_IDS[: len(raw)] else -1
        if index < 0:
            raise ValueError(f"canal de relé inexistente: {relay!r}")
        if index == i:
            raise ValueError("un canal no puede ser relé de sí mismo")
        channels[i]["relay"] = relay

    active = cfg.get("active")
    if active not in [c["id"] for c in channels]:
        active = channels[0]["id"]

    tts = cfg.get("tts")
    if tts not in ("browser", "kokoro"):
        tts = "browser"

    return floor, channels, active, tts


# ── Sesión ───────────────────────────────────────────────────────────────


class Session:
    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.consumer: asyncio.Task | None = None
        self.asr: StreamingASR | None = None
        self.engine: Engine | None = None
        self.floor = "es"
        self.channels: list[dict] = []
        self.active: str | None = None
        self.tts = "browser"
        self.seg = 0
        self.audio_clock = 0.0       # segundos de audio recibidos
        self.seg_start_clock = 0.0   # instante en que empezó el segmento actual
        self.translations: dict[str, str] = {}
        self.draining = False        # al parar: vaciar la cola sin traducir parciales
        self._last_mt = 0.0
        self._last_mt_text = ""

    # ── Ciclo de vida ────────────────────────────────────────────────────

    async def start(self, cfg: dict) -> None:
        floor, channels, active, tts = validate_config(cfg)
        await self.stop()

        self.engine = await get_engine()
        self.floor, self.channels, self.active, self.tts = floor, channels, active, tts
        self.asr = StreamingASR(
            self.engine.asr, language=languages.get(floor)["whisper"]
        )
        self.seg = 0
        self.seg_start_clock = 0.0
        self.audio_clock = 0.0
        self.translations = {}
        self._last_mt = 0.0
        self._last_mt_text = ""
        self.queue = asyncio.Queue()
        self.draining = False
        self.consumer = asyncio.create_task(self._consume())
        await self.send({"type": "ready", "channels": self.channels, "floor": floor})

    async def stop(self) -> None:
        if self.consumer:
            # Al parar, la cola puede tener varios segundos de audio sin procesar.
            # Se vacía sin traducir los parciales (no aportan nada) para llegar
            # antes al cierre del último segmento.
            self.draining = True
            await self.queue.put(None)
            try:
                await asyncio.wait_for(self.consumer, timeout=30)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                log.warning("el pipeline no cerró a tiempo; se cancela")
                self.consumer.cancel()
            self.consumer = None
        self.asr = None

    def push_audio(self, data: bytes) -> None:
        if self.consumer is not None:
            self.queue.put_nowait(data)

    # ── Bucle de procesamiento ───────────────────────────────────────────

    async def _consume(self) -> None:
        assert self.asr is not None
        try:
            while True:
                chunk = await self.queue.get()
                if chunk is None:
                    final = await asyncio.to_thread(self.asr.flush)
                    if final:
                        await self.emit(final)
                    return
                pcm = pcm_from_int16(chunk)
                self.audio_clock += pcm.size / SAMPLE_RATE
                for event in await asyncio.to_thread(self.asr.feed, pcm):
                    if self.draining and not event.final:
                        continue
                    await self.emit(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("fallo en el pipeline")
            await self.send({"type": "error", "message": "Fallo interno del pipeline"})

    async def emit(self, event: Event) -> None:
        text = event.text.strip()
        if event.final and not text:
            # Silencio sin habla: cierra el segmento sin añadir una línea vacía.
            self.seg += 1
            self.seg_start_clock += event.audio_end
            return

        lag = max(0.0, self.audio_clock - (self.seg_start_clock + event.audio_end))
        now = time.perf_counter()
        translate = event.final or (
            now - self._last_mt > MT_THROTTLE_S and text != self._last_mt_text
        )

        mt_ms = 0.0
        if text and translate:
            self._last_mt, self._last_mt_text = now, text
            t0 = time.perf_counter()
            self.translations = await asyncio.to_thread(self._translate, text)
            mt_ms = (time.perf_counter() - t0) * 1000

        await self.send(
            {
                "type": "final" if event.final else "partial",
                "seg": self.seg,
                "floor": text,
                "translations": {
                    c["id"]: self.translations.get(c["id"], "") for c in self.channels
                },
                "latency": {
                    "total_ms": round(lag * 1000 + event.asr_ms + mt_ms),
                    "audio_lag_ms": round(lag * 1000),
                    "asr_ms": round(event.asr_ms),
                    "mt_ms": round(mt_ms),
                },
            }
        )

        if event.final:
            self.seg += 1
            self.seg_start_clock += event.audio_end
            self._last_mt_text = ""
            if text and self.tts == "kokoro" and self.active:
                asyncio.create_task(self._speak(self.seg - 1, self.active))

    def _translate(self, text: str) -> dict[str, str]:
        """Traduce a los canales directos y, desde estos, a los de relé."""
        assert self.engine is not None
        by_id = {c["id"]: c for c in self.channels}
        out: dict[str, str] = {}

        direct = [c for c in self.channels if not c["relay"]]
        langs = sorted({c["lang"] for c in direct})
        result = self.engine.translator.translate_many(text, self.floor, langs)
        for channel in direct:
            out[channel["id"]] = result.get(channel["lang"], "")

        for channel in (c for c in self.channels if c["relay"]):
            source = by_id.get(channel["relay"] or "")
            source_text = out.get(channel["relay"] or "", "")
            source_lang = source["lang"] if source else self.floor
            if not source_text:
                source_text, source_lang = text, self.floor
            result = self.engine.translator.translate_many(
                source_text, source_lang, [channel["lang"]]
            )
            out[channel["id"]] = result.get(channel["lang"], "")
        return out

    async def _speak(self, seg: int, channel_id: str) -> None:
        assert self.engine is not None
        channel = next((c for c in self.channels if c["id"] == channel_id), None)
        text = self.translations.get(channel_id, "")
        if not channel or not text:
            return
        voice = languages.get(channel["lang"])["kokoro"]
        wav = await asyncio.to_thread(self.engine.tts.speak, text, voice)
        if wav:
            await self.send(
                {
                    "type": "audio",
                    "seg": seg,
                    "channel": channel_id,
                    "wav": base64.b64encode(wav).decode(),
                }
            )

    async def send(self, payload: dict) -> None:
        try:
            await self.ws.send_text(json.dumps(payload, ensure_ascii=False))
        except (WebSocketDisconnect, RuntimeError):
            pass


# ── Rutas ────────────────────────────────────────────────────────────────


@app.get("/api/config")
async def api_config() -> JSONResponse:
    kokoro = False
    if _engine is not None:
        kokoro = await asyncio.to_thread(_engine.tts.available)
    return JSONResponse(
        {
            "languages": languages.catalog(),
            "max_channels": config.MAX_CHANNELS,
            "profile": config.PROFILE,
            "sample_rate": SAMPLE_RATE,
            "tts": {"browser": True, "kokoro": kokoro},
            "kokoro_model": config.YOVOICE_MODEL,
        }
    )


@app.get("/api/health")
async def api_health() -> JSONResponse:
    return JSONResponse({"ok": True, "engine": _engine is not None})


@app.websocket("/ws")
async def websocket(ws: WebSocket) -> None:
    await ws.accept()
    session = Session(ws)
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            if (data := message.get("bytes")) is not None:
                session.push_audio(data)
            elif (text := message.get("text")) is not None:
                try:
                    payload = json.loads(text)
                except json.JSONDecodeError:
                    continue
                kind = payload.get("type")
                if kind == "start":
                    try:
                        await session.start(payload)
                    except ValueError as exc:
                        await session.send({"type": "error", "message": str(exc)})
                elif kind == "active":
                    if payload.get("channel") in [c["id"] for c in session.channels]:
                        session.active = payload["channel"]
                elif kind == "stop":
                    await session.stop()
                    await session.send({"type": "stopped"})
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("error en el WebSocket")
    finally:
        await session.stop()


app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="ui")
