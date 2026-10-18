"""Reconocimiento de voz en streaming.

Política **LocalAgreement-2**, la de la familia Whisper-Streaming / WhisperLiveKit
(Liu et al. 2020; SimulStreaming 2025). Sobre un búfer acumulado se transcribe y solo
se *confirma* el prefijo de palabras en el que coinciden dos hipótesis consecutivas.
Lo no confirmado se sigue mostrando como texto provisional, así que la línea crece en
vivo aunque nada esté todavía confirmado.

Tres mecanismos mantienen el coste acotado en un M1 de 8 GB:

1. **Recorte por detrás** (`MIN_TRIM_S`): cuando el búfer pasa de 2,5 s se suelta el audio
   anterior a la última palabra confirmada, así cada iteración transcribe unos segundos y
   no toda la intervención.
2. **Contexto en palabras enteras** (`CONTEXT_WORDS`): el recorte cae en el **inicio** de
   una palabra, nunca a media. Un fragmento de palabra hace que Whisper invente lo que
   falta y el texto se degrade. Las palabras de contexto ya se enviaron, y `st.emitted`
   lleva la cuenta para no emitirlas dos veces.
3. **Corte por silencio o por duración** (`MAX_SEGMENT_S`): un silencio sostenido cierra
   el segmento, y un orador que no calla nunca también, para que haya traducción firme y
   voz.

El motor se inyecta desde fuera (`WhisperModel`), de modo que el mismo módulo sirve
para los perfiles `lite` / `balanced` / `quality`.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

SAMPLE_RATE = 16_000
MIN_CHUNK_S = 0.8       # audio nuevo mínimo antes de volver a transcribir
MAX_BUFFER_S = 20.0     # red de seguridad: nunca acumular más que esto
MIN_TRIM_S = 2.5        # el búfer no se recorta hasta pasar de aquí
CONTEXT_WORDS = 2       # palabras enteras que se conservan antes del corte
SILENCE_RMS = 0.006     # umbral de silencio sobre señal normalizada
SILENCE_HOLD_S = 0.9    # silencio sostenido que cierra el segmento
# Un orador que no calla nunca cerraría el segmento, y sin cierre no hay traducción
# firme ni voz. Se corta a intervalos, como haría un intérprete. Este valor es el
# primer latido del controlador de latencia (V3): subirlo da más contexto al
# traductor, bajarlo adelanta la salida.
MAX_SEGMENT_S = 10.0


@dataclass
class Event:
    """Un cambio de estado del segmento en curso."""

    text: str                # texto completo del segmento (confirmado + provisional)
    confirmed: str           # solo la parte confirmada
    partial: str             # solo la parte provisional
    final: bool = False
    audio_end: float = 0.0   # instante del audio (s, dentro del segmento) donde acaba
    asr_ms: float = 0.0


@dataclass
class _State:
    """Estado de un segmento. Se reinicia al cerrarlo."""

    buf: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.float32))
    words: list[tuple[str, float, float]] = field(default_factory=list)
    emitted: int = 0          # palabras de `words` ya enviadas (incluye el contexto)
    confirmed_words: list[tuple[str, float, float]] = field(default_factory=list)
    seg: int = 0
    start: float = 0.0        # instante del audio donde empieza `buf`
    silence: float = 0.0
    transcribed: float = 0.0  # segundos del búfer ya transcritos
    text: str = ""            # último texto completo conocido


def _norm(word: str) -> str:
    return word.strip().strip(".,!?;:¡¿\"'").lower()


def _is_ellipsis(word: str) -> bool:
    """Whisper marca con puntos suspensivos el audio que se corta a media frase."""
    return word.strip() in {"...", "…", "..", ". . ."}


def _common_prefix(a: list[tuple], b: list[tuple]) -> int:
    """Palabras iniciales en las que coinciden dos hipótesis consecutivas."""
    n = 0
    for left, right in zip(a, b):
        if _norm(left[0]) != _norm(right[0]):
            break
        n += 1
    return n


def _join(words: list[tuple[str, float, float]]) -> str:
    # Whisper devuelve cada palabra con su espacio inicial, así que unir basta.
    return "".join(w[0] for w in words).strip()


def _junction(confirmed: list[tuple], words: list[tuple]) -> list[tuple]:
    """Arregla la primera palabra de `words` al unirla con lo ya confirmado.

    Whisper devuelve cada tramo con su propio criterio: la primera palabra de un
    tramo puede venir sin espacio inicial (no abre el audio) o en minúscula (no
    abría frase). En la unión es donde se nota.
    """
    if not words or not confirmed:
        return words
    token, start, end = words[0]
    word = token.strip()
    head = word[:1]
    if not (head.isascii() and head.isalnum()):
        return words
    if head.islower() and _join(confirmed)[-1:] in ".!?":
        word = head.upper() + word[1:]
    return [(f" {word}", start, end), *words[1:]]


def _whole(confirmed: list[tuple], tail: list[tuple]) -> str:
    """Texto completo del segmento: lo confirmado más lo provisional."""
    return _join([*confirmed, *_junction(confirmed, tail)])


class StreamingASR:
    """Transcribe PCM float32 mono a 16 kHz y emite eventos incrementales."""

    def __init__(
        self,
        model,
        language: str | None = None,
        on_event: Callable[[Event], None] | None = None,
    ) -> None:
        self.model = model
        self.language = language
        self.on_event = on_event
        self.st = _State()
        self._last_text = ""

    # ── API ──────────────────────────────────────────────────────────────

    def feed(self, pcm: np.ndarray) -> list[Event]:
        """Añade audio y devuelve los eventos generados (puede ser una lista vacía)."""
        if pcm.size == 0:
            return []
        st = self.st
        st.buf = np.concatenate([st.buf, pcm]) if st.buf.size else pcm

        rms = float(np.sqrt(np.mean(pcm.astype(np.float32) ** 2)))
        st.silence = st.silence + pcm.size / SAMPLE_RATE if rms < SILENCE_RMS else 0.0

        if st.silence >= SILENCE_HOLD_S and self._has_content():
            return self._close_segment()

        buffer_s = st.buf.size / SAMPLE_RATE
        if st.words and st.start + buffer_s >= MAX_SEGMENT_S:
            return self._close_segment()
        if st.words and buffer_s >= MAX_BUFFER_S:
            return self._close_segment()
        if buffer_s - st.transcribed >= MIN_CHUNK_S:
            event = self._step()
            return [event] if event else []
        return []

    def flush(self) -> Event | None:
        """Cierra el segmento en curso (al parar la captura)."""
        if not self._has_content():
            return None
        return self._close_segment()[-1]

    # ── Interno ──────────────────────────────────────────────────────────

    def _has_content(self) -> bool:
        """¿Hay algo que merezca cerrarse? Lo confirmado también cuenta."""
        st = self.st
        return bool(st.words or st.confirmed_words or st.buf.size)

    def _close_segment(self) -> list[Event]:
        """Transcribe lo que quede pendiente y cierra el segmento."""
        st = self.st
        events: list[Event] = []
        pending = st.buf.size / SAMPLE_RATE - st.transcribed
        if st.buf.size >= int(0.2 * SAMPLE_RATE) and pending > 0.15:
            step = self._step()
            if step:
                events.append(step)
        events.append(self._finalize())
        return events

    def _finalize(self) -> Event:
        """Cierra el segmento sin volver a transcribir.

        Re-transcribir un fragmento corto hace que Whisper alucine el contexto que
        falta y repita palabras. Se usa la última hipótesis, que ya está emparejada
        con lo confirmado.
        """
        st = self.st
        tail = st.words[st.emitted:]
        if tail and _is_ellipsis(tail[-1][0]):
            tail = tail[:-1]
        text = _whole(st.confirmed_words, tail) or st.text
        event = Event(
            text=text,
            confirmed=text,
            partial="",
            final=True,
            audio_end=st.start + st.buf.size / SAMPLE_RATE,
            asr_ms=0.0,
        )
        self.st = _State(seg=st.seg + 1)
        self._last_text = ""
        return event

    def _step(self) -> Event | None:
        st = self.st
        started = time.perf_counter()
        st.transcribed = st.buf.size / SAMPLE_RATE

        # Sobre silencio o ruido de fondo Whisper inventa frases enteras (el clásico
        # «¡Suscríbete!»). Mejor no transcribir que transcribir basura.
        if st.buf.size and float(np.sqrt(np.mean(st.buf**2))) < SILENCE_RMS:
            return None

        words = self._transcribe(st.buf)
        if not words:
            return None

        audio_end = st.start + st.buf.size / SAMPLE_RATE

        # Se confirma hasta donde coinciden las dos hipótesis, nunca por detrás de lo
        # ya enviado (las palabras del contexto no se vuelven a emitir).
        agreed = min(len(words), _common_prefix(st.words, words))
        agreed = min(len(words), max(agreed, st.emitted))

        if agreed > st.emitted:
            st.confirmed_words.extend(
                _junction(st.confirmed_words, words[st.emitted:agreed])
            )
            st.emitted = agreed
            if st.buf.size / SAMPLE_RATE > MIN_TRIM_S:
                self._trim(words)
            else:
                st.words = words
        else:
            st.words = words

        text = _whole(st.confirmed_words, st.words[st.emitted:])
        st.text = text

        if text == self._last_text:
            return None
        self._last_text = text

        return Event(
            text=text,
            confirmed=_join(st.confirmed_words),
            partial=_join(st.words[st.emitted:]),
            final=False,
            audio_end=audio_end,
            asr_ms=(time.perf_counter() - started) * 1000,
        )

    def _trim(self, words: list[tuple[str, float, float]]) -> None:
        """Suelta el audio anterior al último confirmado, conservando contexto.

        El corte cae en el **inicio de una palabra entera**, nunca a media palabra:
        un fragmento hace que Whisper invente lo que falta y el texto se degrade.
        """
        st = self.st
        first = max(0, st.emitted - CONTEXT_WORDS)
        while first > 0 and words[first - 1][2] > words[first][1]:
            first -= 1
        cut = max(0.0, words[first][1])

        offset = min(int(cut * SAMPLE_RATE), st.buf.size)
        st.buf = st.buf[offset:]
        st.start += offset / SAMPLE_RATE
        st.words = [(w[0], w[1] - cut, w[2] - cut) for w in words[first:]]
        st.emitted = max(0, st.emitted - first)
        st.transcribed = st.buf.size / SAMPLE_RATE

    def _transcribe(self, audio: np.ndarray) -> list[tuple[str, float, float]]:
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            task="transcribe",
            beam_size=1,
            best_of=1,
            temperature=0.0,
            condition_on_previous_text=False,
            word_timestamps=True,
            vad_filter=False,
            without_timestamps=False,
        )
        words: list[tuple[str, float, float]] = []
        for segment in segments:
            # Descarta lo que el propio modelo marca como «no es habla».
            if getattr(segment, "no_speech_prob", 0.0) > 0.7:
                continue
            for word in segment.words or ():
                if word.word and word.word.strip():
                    words.append((word.word, float(word.start), float(word.end)))
        return words


def pcm_from_int16(data: bytes) -> np.ndarray:
    """Convierte PCM little-endian con signo de 16 bits a float32 normalizado."""
    return (np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0).copy()
