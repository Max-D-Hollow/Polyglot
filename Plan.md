# Polyglot — Plan de proyecto

> Traducción simultánea local, multi-canal, con arquitectura abierta de modelos.
> Documento vivo. Última revisión: 2026-10-18.

---

## 1. Qué es Polyglot

Una aplicación web que escucha a un ponente en un **idioma de sala** (*floor*) y ofrece
**interpretación simultánea** hacia varios **canales** de destino a la vez (3 en la V1,
ampliable), mostrando la transcripción original y traducida, y reproduciendo el audio
traducido del canal seleccionado.

Dos ideas la separan de "otro traductor":

1. **El controlador de latencia manda, no el LLM.** El valor está en sincronizar la salida
   con el ritmo del ponente (segmentación + compresión + velocidad de habla), no en elegir
   un modelo concreto. Los modelos son intercambiables.
2. **Polyglot es un *model manager* de traducción.** Cada usuario/organización decide qué
   modelo y qué potencia usa en cada momento (local o futuro servidor), con perfiles de
   calidad. Esto es lo que permite correr en un portátil hoy y en una GPU mañana sin
   reescribir nada.

---

## 2. Origen: qué dicen realmente las patentes de KUDO

Inventor único (**Claudio Fantinuoli**), familia con prioridad **2022-10-31**, expiración
prevista ~**2042**. Ambas **activas**.

| Patente | Tipo | Notas |
|---|---|---|
| `US11704507B1` | Original | Concedida 2023-07-18 |
| `US12079588B2` | Continuación | Concedida 2024-09-03 |
| `EP4362011A1` | Europea | **Relevante para España/gobierno (vía EPO)** |

**La reivindicación central**: una cascada de modelos

```
ASR → segmentador → compresor → MT → TTS
                     ↑
              orquestador (control de latencia)
```

El **orquestador**:
- mide la longitud del transcript y el **word/time ratio** (palabras por segundo);
- **sube el nivel de compresión** si el ratio excede un umbral;
- **ajusta la velocidad del TTS** según la latencia acumulada;
- inyecta **terminología conocida** (glosario) en ASR y MT.

La "compresión" reivindicada es modesta: quitar muletillas (*um, like, uh*), repetir menos,
simplificar, acortar, sustituir por hiperónimos.

### Conclusión estratégica

- La patente **no** protege un LLM concreto → el margen está en el controlador de tiempo.
- Existe **prior art académico anterior y abierto**: `LocalAgreement` (Liu et al., 2020) y
  `AlignAtt` (2023). Construimos sobre esa línea (MIT), no sobre la patente.
- **Diseño: controlador de latencia propio, clean-room**, basado en literatura pública
  (políticas de streaming, presupuesto de latencia, adaptación de tasa de habla).
- ⚠️ **Antes de comercializar a gobierno**: análisis FTO (freedom-to-operate) sobre
  US12079588B2 y EP4362011A1. Esto no es asesoría legal.

---

## 3. Repos evaluados

| Repo | Qué es | Licencia | Decisión |
|---|---|---|---|
| `ufal/SimulStreaming` | SOTA 2025. Políticas AlignAtt + LocalAgreement, Whisper + EuroLLM | MIT | **Base conceptual** del streaming |
| `collabora/WhisperLive` | Servidor ASR (faster-whisper / TensorRT / OpenVINO), REST OpenAI, diarización | MIT | Referencia de infra |
| `QuentinFuxa/WhisperLiveKit` | Envuelve los dos anteriores + NLLB + UI + WebSocket | MIT/Apache | **Base de la V1** |
| `yuiyeong/whisper-live-kit` | Fork de 1★ de WhisperLiveKit | — | Descartado (es un fork) |
| `leemysw/yovoice` | Estudio de voz local, clonación, CLI + API + MCP | Apache-2.0 | **Capa de voz (V2)** |

### Decisión V1

Reutilizar la **política de streaming** de la familia Whisper-Streaming/WhisperLiveKit
(`LocalAgreement`) sobre `faster-whisper` (CTranslate2, **sin torch** → cabe en 8 GB), con
un **fan-out propio** a NLLB para los 3 canales. La traducción NLLB de WhisperLiveKit es
de un solo destino por sesión; Polyglot necesita **1→N desde un único ASR**, que es la pieza
que aportamos.

WhisperLiveKit / SimulStreaming / EuroLLM quedan como **motores intercambiables** para
cuando haya GPU (ver §7).

---

## 4. Normativa y terminología (uso real y gobierno)

### Servicios y calidad

| Norma | Ámbito | Implicación para Polyglot |
|---|---|---|
| `ISO 17100:2015` | Traducción | Exige **revisión humana**. La salida MT no es entregable certificado por sí sola. |
| `ISO 18587:2017` | Post-edición de MT | Ruta para validar la salida con humano en el bucle. |
| `ISO 18841:2018` | Interpretación | Requisitos generales del servicio. |
| `ISO 13611:2014` | Interpretación comunitaria | Contextos públicos (inmigración, sanidad, educación). |
| `ISO 20228:2019` | Interpretación legal/judicial | Neutralidad y exactitud terminológica. |
| `ISO 21998:2020` | Interpretación sanitaria | Privacidad y seguridad del paciente. |

### Equipos y entorno

| Norma | Ámbito |
|---|---|
| `ISO 20108:2017` | Calidad y transmisión de sonido e imagen |
| `ISO 20109:2016` | Requisitos de equipos de interpretación simultánea |
| `ISO 2603:2016` | Cabinas fijas |
| `ISO 4043:2016` | Cabinas móviles |
| `ISO 24019` | Plataformas de interpretación remota |
| `ISO 17651-x` | Entorno de trabajo del intérprete |

### Terminología operativa (modelo de datos de Polyglot)

Tomada del pupitre Bosch **DCN IDESK** (referencia oficial del sector):

| Término Bosch | Significado | En Polyglot |
|---|---|---|
| **Idioma de sala** (*floor*) | Idioma del orador | `floor` |
| **Canal de traducción** | Salida hacia un idioma destino (hasta 31 + sala) | `channel` |
| **Idioma de relé** (*relay*) | Canal cuyo origen es **otro canal**, no la sala | `relay` |
| **Canal A / B** | Los dos canales de salida de un pupitre | `channel.role = A | B` |
| **Hablar más despacio** | Aviso al orador | `speak_slower` (futuro) |

Ancho de banda de audio del pupitre de referencia: **30 Hz – 20 kHz**. Es el techo de
calidad que perseguimos documentar en `docs/AUDIO-ROUTING.md`.

### Realidad legal

Para traducción **oficial/certificada** o **gubernamental**, se necesita **humano en el
bucle** (ISO 17100/18587). Posicionamiento de Polyglot: **subtítulos + interpretación en
vivo + borrador**, con revisión humana; no sustituto certificado. No es asesoría legal.

---

## 5. Decisiones tomadas (cuestionario 2026-10-18)

| Tema | Decisión |
|---|---|
| Idiomas | Catálogo completo (mín. 30 idiomas de conferencia ONU/UE). **3 canales activos a la vez**, rotables |
| Fuente de audio | Micrófono del navegador (con selector de dispositivo) + captura de audio de sistema/pestaña + subida de archivo |
| Salida de audio | Selector de dispositivo de salida; ruteo a otras apps (Zoom/Discord/Meet) vía dispositivo virtual |
| Pantalla | **Original + traducción** en paralelo |
| Ponentes | 1 en V1; **hasta 5+** en el futuro (diarización) |
| TTS V1 | **Kokoro** si la latencia es razonable; si no, **SpeechSynthesis** del navegador. Motor intercambiable. Qwen3-TTS (clonación) → V2 |
| Base técnica | Reutilizar la línea WhisperLiveKit/WhisperStreaming |
| Backend | **Python + FastAPI + WebSocket** |
| Cómputo | Indefinido: diseño local-first y preparado para servidor/GPU |
| Modelos | `Whisper small` + `NLLB-200 distilled 600M` |
| Nombre | **Polyglot** |
| Repo | `Max-D-Hollow/Polyglot`, **privado** |
| Licencia | **Open source con modelo de pago** → ver §6 |
| Privacidad | **No se persiste audio.** Solo procesamiento en memoria |
| Oyentes | 1 en V1, con opción de **compartir por enlace efímero** (túnel) |
| Cloud | **100 % local** |
| Publicación | App **standalone**, enlazada desde la web |
| UI | **Español + inglés** desde el inicio |
| Estética | Look del tema *Hollow Sound*, **sin cursor personalizado** |
| Terminología | **Bosch desde la V1** (floor / relé / canales A-B) |
| Obsidian | `###/Polyglot/{Roadmap.md,ToDo.md,Info.md}` |

---

## 6. Licencia y modelo de negocio

Requisito: **código abierto** pero **que se pague**.

MIT no sirve: cualquiera puede tomar el código, cerrarlo y venderlo sin pagarte. El modelo
estándar para "open source de pago" es **dual licensing**:

- **Núcleo: AGPL-3.0** — cualquiera puede usarlo, estudiarlo y modificarlo; si lo ofrecen
  como **servicio en red**, deben **publicar sus cambios**. Esto protege comercialmente.
- **Licencia comercial** para quien quiera usarlo **sin** las obligaciones de la AGPL
  (p. ej. integrarlo en un producto cerrado). Esa es la vía de ingreso.

Es el modelo de Ghost, Plausible, MongoDB (histórico), Grafana, etc.

Las dependencias permisivas (MIT/Apache: faster-whisper, NLLB, Kokoro, yovoice) se pueden
combinar dentro de un trabajo AGPL sin problema.

⚠️ **Cuidado con los pesos de los modelos.** No todos permiten uso comercial:

| Modelo | Licencia de pesos | ¿Comercial? |
|---|---|---|
| Qwen3-TTS (Base / CustomVoice / VoiceDesign) | Apache-2.0 | ✅ |
| Kokoro-82M | Apache-2.0 | ✅ |
| IndexTTS 2.x | Licencia propia | ⚠️ revisar |
| OmniVoice | CC-BY-NC | ❌ no comercial |
| YuE2 | CC BY-NC 4.0 | ❌ no comercial |
| Breeze TTS 2 | BreezeBlue Non-Commercial | ❌ no comercial |
| NLLB-200 | CC-BY-NC-4.0 | ⚠️ **revisar para uso comercial** |
| Whisper (openai) | MIT | ✅ |

> **NLLB-200 es CC-BY-NC-4.0.** Para el MVP (pruebas internas) no hay problema. Para
> comercializar hay que **sustituir el motor de MT** por uno con licencia comercial
> (p. ej. MADLAD-400, o un LLM abierto tipo Qwen/EuroLLM con licencia Apache). El módulo
> `mt.py` está diseñado para que ese cambio sea de configuración, no de arquitectura.

---

## 7. Arquitectura

```
┌──────────────────────────── NAVEGADOR ────────────────────────────┐
│  Micrófono / Audio de sistema / Archivo                            │
│  UISelector: floor · canales A/B/C · relé · dispositivos E/S       │
│  Panel: transcripción original + traducción (por canal)            │
│  Audio: Kokoro (servidor) o SpeechSynthesis (navegador)            │
└───────────────────────────────┬───────────────────────────────────┘
                PCM 16 kHz mono │ WebSocket
┌───────────────────────────────▼───────────────────────────────────┐
│                     BACKEND  (FastAPI)                             │
│                                                                    │
│   ┌── VAD / segmentación (Silero / energía) ──┐                    │
│   │                                            ▼                   │
│   │   ASR streaming  (faster-whisper + LocalAgreement)            │
│   │            │  segmento confirmado                             │
│   │            ▼                                                  │
│   │   MT fan-out  (NLLB-200 600M, 1 → 3 canales)                 │
│   │            │                                                  │
│   │            ▼                                                  │
│   │   TTS (Kokoro vía yovoice CLI, caché por segmento)            │
│   │            │                                                  │
│   └────────────┴──► WS out: {original, channels{txt,audio}}       │
└────────────────────────────────────────────────────────────────────┘
```

### Motores intercambiables (el *model manager*)

`config.py` define perfiles; cambiar de motor es cambiar de perfil:

| Perfil | ASR | MT | TTS | Hardware |
|---|---|---|---|---|
| `lite` (V1, 8 GB) | faster-whisper `base`/`small` | NLLB-600M (ct2, int8) | Kokoro / navegador | CPU / MPS |
| `balanced` | faster-whisper `small`/`medium` | NLLB-1.3B | Kokoro | GPU 6-8 GB |
| `quality` | Whisper `large-v3` (SimulStreaming) | EuroLLM-9B | Qwen3-TTS | GPU 16 GB+ |

---

## 8. Roadmap

### V1 — Web app funcional · **hoy**
- Backend FastAPI + WebSocket, pipeline ASR → MT fan-out → TTS.
- UI estilo *Hollow Sound*: selección de **idioma de sala**, **3 canales** con rotación,
  y opción de **relé**.
- Transcripción **original + traducida**, en vivo.
- Audio traducido del canal seleccionado.
- Selectores de dispositivo de entrada y salida.
- i18n **español/inglés**.
- Terminología Bosch (floor / relé / canal A-B).
- Sin persistencia de audio.

### V1.1 — Compartir y rutear
- Enlace efímero para que lo pruebe otra persona (túnel: `cloudflared` / `tailscale`).
- Ruteo de audio a Zoom/Discord/Meet (BlackHole + dispositivo multi-salida).

### V2 — Voz del ponente · *días/semanas*
- Clonación de voz y **perfiles de ponente** (yovoice + Qwen3-TTS Base, Apache-2.0).
- Asignación: "cuando hable el Ponente X, usa su perfil de voz".
- Cambio de motor TTS desde la UI.

### V3 — Controlador de latencia avanzado
- Presupuesto de latencia adaptativo (inspiración patente, implementación propia).
- Compresión de discurso (muletillas, repeticiones, simplificación).
- Aviso "hablar más despacio" y ajuste de velocidad de salida.

### Vx — Multiplataforma · *semanas tras V2*
- Escritorio (Windows / macOS / Linux) y móvil (Android / iOS, tablets).
- Candidato natural: envolver la web en **Tauri** (Rust, ligero, el mismo stack que yovoice).

### Comercial
- Pruebas reales con empresas: **antes de fin de año**.
- Análisis FTO de patentes antes de oferta a gobierno.
- Sustituir NLLB por MT con licencia comercial.

---

## 9. Riesgos

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Mac mini M1 / **8 GB** | No cabe ASR grande + MT + TTS simultáneos | Perfil `lite`; modelos cuantizados; TTS en navegador como fallback |
| Latencia de TTS por segmento | La clonación de voz **no es streaming** | TTS por segmento confirmado; Kokoro (82M) o navegador; clonación en V2 |
| Patentes US/EP activas | Bloqueo comercial/gobierno | Implementación clean-room sobre prior art académico; FTO antes de vender |
| NLLB es **CC-BY-NC** | No comercial | Motor MT intercambiable; sustituir en fase comercial |
| Pesos no comerciales (OmniVoice, YuE2, Breeze) | No comercial | Usar Qwen3-TTS / Kokoro (Apache-2.0) |
| ISO 17100 exige humano | No se puede vender como traducción certificada | Posicionar como interpretación/asistencia + post-edición humana |
| Audio de reuniones sensibles | GDPR / seguridad | Sin persistencia de audio; 100 % local por defecto |

---

## 10. Referencias

- Patentes: <https://patents.google.com/patent/US12079588B2/en> · <https://patents.google.com/patent/US11704507B1/en>
- KUDO: <https://kudo.ai/>
- SimulStreaming: <https://github.com/ufal/SimulStreaming>
- WhisperLiveKit: <https://github.com/QuentinFuxa/WhisperLiveKit>
- WhisperLive: <https://github.com/collabora/WhisperLive>
- yovoice: <https://github.com/leemysw/yovoice>
- Bosch DCN IDESK: <https://assets.catalog.boschbuildingtechnologies.com/public/documents/Data_sheet_esES_1799145995.pdf>
- BlackHole (ruteo de audio macOS): <https://github.com/ExistentialAudio/BlackHole>
