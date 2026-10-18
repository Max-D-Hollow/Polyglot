# Polyglot

Interpretación simultánea **local**, multi-canal: oye a un orador y devuelve el texto
y la voz en hasta **tres idiomas de destino a la vez**, rotables sobre un catálogo de 79.

Nada sale de tu equipo: ni el audio, ni el texto. No se guarda audio en ningún momento.

```
micrófono / audio del sistema ──▶ Whisper (streaming) ──▶ NLLB-200 ──┬─▶ canal A
                                                          │           ├─▶ canal B
                                                          │           └─▶ canal C
                                                          └─▶ voz (navegador o Kokoro)
```

## Puesta en marcha

Requiere macOS o Linux, [uv](https://docs.astral.sh/uv/) y unos 4 GB de disco libre.

```sh
./scripts/setup.sh     # entorno Python 3.12 + dependencias + modelos (~3 GB)
./scripts/run.sh       # http://127.0.0.1:8000
```

Abre esa dirección en Chrome, Edge o Safari, elige el idioma de sala y pulsa **Iniciar**.

> La primera vez, el servidor tarda en cargar los modelos (ver *Rendimiento*). El
> indicador de estado pasa a **En el aire** cuando está listo.

## Uso

| Elemento | Qué hace |
|---|---|
| **Idioma de sala** | El idioma que habla el ponente. Es el que reconoce Whisper. |
| **Canal A / B / C** | Cada canal tiene su idioma de destino. La casilla lo activa; **Escuchar** lo marca como el canal que suena. |
| **Traduce desde** | Por defecto, desde la sala. Si eliges otro canal, ese canal pasa a ser **relé**: se traduce lo que ya salió en él (p. ej. sala → inglés → alemán). |
| **Entrada** | *Micrófono*, *audio del sistema o pestaña*, o un *archivo* de audio. |
| **Voz** | *Voz del navegador* (instantánea, sin coste) o *Kokoro-82M* (más natural, necesita el servicio de yovoice). |

El texto aparece en dos columnas —original y traducción— y crece mientras el ponente
habla. Cada vez que hay una pausa, o cada 10 s de habla continua, el segmento se cierra
y se convierte en traducción firme y en voz.

### Capturar otra aplicación (Zoom, Meet, Discord…)

El navegador solo puede capturar el micrófono o una pestaña. Para traducir una reunión
y **devolver la traducción** a la reunión hace falta un dispositivo de audio virtual:

```sh
brew install --cask blackhole-2ch
```

El procedimiento completo, por aplicación y con el aviso de bucles de realimentación,
está en [`docs/AUDIO-ROUTING.md`](docs/AUDIO-ROUTING.md).

### Voz más natural (opcional)

La voz del navegador es instantánea y gratis, pero suena a sistema. Para usar
**Kokoro-82M**, arranca el servicio de yovoice en otra terminal y vuelve a cargar la
página: la opción *Kokoro-82M* se activa sola cuando el servicio responde.

```sh
export YOVOICE_API_TOKEN="$(openssl rand -hex 32)"     # 32 caracteres o más
/Volumes/VM/VoiceAi/yovoice-cli/yovoice serve --data-dir /Volumes/VM/VoiceAi/yovoice-data
```

Polyglot lo busca en `http://127.0.0.1:8080` y lee el token de `YOVOICE_API_TOKEN`;
la dirección se cambia con `POLYGLOT_YOVOICE_URL`. Kokoro no hace streaming: sintetiza
cada segmento confirmado en segundo plano.

### Compartir una prueba

```sh
./scripts/tunnel.sh    # túnel efímero de Cloudflare; imprime una URL pública
```

⚠️ Esa URL es pública y no tiene autenticación: cualquiera que la tenga puede usar tu
equipo para traducir. Compártela por un canal privado y ciérrala con `Ctrl-C`.

## Canciones, no latencia

Lo que decide si esto sirve para interpretación real no es el modelo de lenguaje, sino el
**controlador de latencia**: cuánto audio se acumula antes de traducir. Aquí vive en
`backend/asr.py` (`MIN_CHUNK_S`, `MAX_SEGMENT_S`, `CONTEXT_WORDS`) y en
`backend/main.py` (`MT_THROTTLE_S`). Medido en un Mac mini M1 de 8 GB:

| Métrica | Valor |
|---|---|
| Latencia extremo a extremo | **0,8 – 1,8 s** |
| ASR (Whisper small, float32, 8 hilos) | ~4× tiempo real |
| Traducción a 3 canales | ~0,35 s |
| Carga de modelos (disco externo exFAT) | ~90 s |
| Consumo de memoria | ~4 GB |

Referencias: un intérprete humano tarda 2–4 s en empezar a hablar; KUDO AI publica
~1,4 s de mediana.

## Arquitectura

```
backend/
  config.py      perfiles de modelos (lite / balanced / quality) y red
  languages.py   catálogo: código NLLB, de Whisper y voz de Kokoro por idioma
  asr.py         Whisper en streaming con política LocalAgreement-2
  mt.py          traducción 1→N con NLLB-200 (CTranslate2)
  tts.py         voz de alta calidad vía yovoice (servicio HTTP local)
  main.py        FastAPI: WebSocket, sesiones, validación y reparto
frontend/
  index.html · styles.css · app.js · i18n.js     (español e inglés)
```

El audio se captura a 16 kHz mono en el navegador (AudioWorklet), viaja en bloques de
PCM por WebSocket y se procesa en memoria. El protocolo está documentado en la cabecera
de `backend/main.py`.

### Motores intercambiables

| Perfil | Uso |
|---|---|
| `lite` | Por defecto. CPU, 8 GB. Whisper small float32 + NLLB-200 600M int8. |
| `balanced` | Portátil con GPU modesta. |
| `quality` | Servidor con GPU: apuntar a `large-v3` y NLLB-1.3B. |

`POLYGLOT_PROFILE=balanced ./scripts/run.sh`

Cambiar de motor es cambiar de perfil: ningún otro módulo conoce los modelos.

## Comprobaciones

```sh
.venv/bin/python scripts/selftest.py
```

Genera audio de prueba con la voz del sistema, lo trocea como lo haría el navegador y
comprueba la transcripción, el cierre por duración, la traducción a tres canales y los
códigos de idioma del catálogo.

## Licencia

**Doble licencia**: AGPL-3.0 para uso abierto (ver [`LICENSE`](LICENSE)) y licencia
comercial para uso propietario (términos aún por redactar). Sin la licencia comercial,
la AGPL-3.0 obliga a publicar el código de cualquier servicio que se ofrezca por red.

⚠️ **Antes de uso comercial hay dos cosas que resolver**, ambas anotadas en `Plan.md`:

1. Los pesos de **NLLB-200 son CC-BY-NC-4.0** (prohibido el uso comercial). Hay que
   sustituir el motor de traducción; es un cambio de perfil, no de arquitectura.
2. Existen patentes de terceros sobre la orquestación ASR → traducción → voz con control
   de latencia. Conviene un análisis de libertad de operación antes de vender el producto.

Kokoro-82M y Qwen3-TTS son Apache-2.0 y no tienen ese problema.
