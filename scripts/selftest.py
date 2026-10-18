"""Autocomprobación de Polyglot: ASR en streaming + traducción multi-canal.

Trocea un audio como lo haría el navegador (bloques de 1024 muestras a 16 kHz),
lo pasa por el mismo `StreamingASR` que usa el servidor y comprueba que sale texto
en el idioma de sala y traducción en los tres canales.

    .venv/bin/python scripts/selftest.py [audio.wav]

Sin argumento genera un audio de prueba con la voz del sistema (macOS).
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config, languages  # noqa: E402
from backend.asr import StreamingASR  # noqa: E402
from backend.mt import Translator  # noqa: E402

PHRASE = (
    "Buenos días. Bienvenidos a la sesión plenaria. "
    "Vamos a revisar el presupuesto del próximo ejercicio."
)


def make_audio(path: Path) -> None:
    """Genera un WAV mono de 16 kHz con la voz del sistema (solo macOS)."""
    with tempfile.TemporaryDirectory() as tmp:
        aiff = Path(tmp) / "voz.aiff"
        subprocess.run(
            ["say", "-v", "Monica", "-o", str(aiff), PHRASE],
            check=True, capture_output=True,
        )
        subprocess.run(
            ["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1",
             str(aiff), str(path)],
            check=True, capture_output=True,
        )


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as handle:
        assert handle.getsampwidth() == 2, "se espera PCM de 16 bits"
        assert handle.getnchannels() == 1, "se espera mono"
        assert handle.getframerate() == 16000, "se espera 16 kHz"
        data = handle.readframes(handle.getnframes())
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


def stream(asr, audio: np.ndarray, label: str) -> list[str]:
    """Trocea en bloques de 1024 muestras, como el navegador, y devuelve los cierres."""
    finals: list[str] = []
    for start in range(0, audio.size, 1024):
        for event in asr.feed(audio[start:start + 1024]):
            print(f"  [{label}/{ 'final' if event.final else 'parcial' }] {event.text}")
            if event.final:
                finals.append(event.text)
    tail = asr.flush()
    if tail and tail.text.strip():
        finals.append(tail.text)
        print(f"  [{label}/final] {tail.text}")
    return finals


def main() -> int:
    audio_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "polyglot-selftest.wav"
    if not audio_path.exists():
        print(f"· generando audio de prueba en {audio_path}")
        make_audio(audio_path)
    audio = read_wav(audio_path)
    print(f"· audio: {audio.size / 16000:.1f} s")

    print("· cargando modelos")
    from faster_whisper import WhisperModel

    profile = config.profile()
    whisper = WhisperModel(
        str(config.model_path("asr")), device="cpu",
        compute_type=profile["asr_compute"], cpu_threads=profile["threads"],
    )
    translator = Translator(
        str(config.model_path("mt")), profile["mt_compute"], profile["threads"]
    )

    print("· transcribiendo en streaming")
    asr = StreamingASR(whisper, language="es")
    floor_text = " ".join(stream(asr, audio, "corto")).strip()
    assert floor_text, "el ASR no ha producido texto"
    assert "presupuesto" in floor_text.lower(), f"transcripción inesperada: {floor_text!r}"

    # Habla continua sin pausas: el segmento debe cerrarse por duración, no esperar
    # a un silencio que nunca llega.
    print("· habla continua (12 s) → debe haber más de un cierre")
    long_audio = np.concatenate([audio, np.zeros(int(0.3 * 16000), dtype=np.float32), audio])
    segments = stream(StreamingASR(whisper, language="es"), long_audio, "largo")
    assert len(segments) >= 2, f"no se cerró por duración: {len(segments)} cierre(s)"
    for segment in segments:
        assert segment.strip(), "cierre vacío"

    print("· traduciendo a tres canales")
    targets = ["en", "fr", "de"]
    result = translator.translate_many(floor_text, "es", targets)
    for code in targets:
        text = result.get(code, "")
        print(f"  {code}: {text}")
        assert text, f"sin traducción a {code}"
        assert text.lower() != floor_text.lower(), f"la traducción a {code} no lo es"

    print("· comprobando los códigos de idioma del catálogo")
    for code in ["es", "en", "fr", "de", "ar", "zh", "ja"]:
        assert languages.nllb(code), f"falta el código NLLB de {code}"

    print("\n✓ Autocomprobación superada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
