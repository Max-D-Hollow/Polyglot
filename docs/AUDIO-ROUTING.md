# Enrutado de audio (macOS)

Cómo meter el audio de una reunión en Polyglot y cómo devolver la traducción a la
reunión, para Zoom, Meet, Discord o cualquier app de llamada.

## El problema

Un navegador solo puede capturar dos cosas por sí mismo:

- tu **micrófono** (`getUserMedia`);
- la **pestaña o pantalla** que elijas compartir con audio (`getDisplayMedia`).

Para capturar el audio de **otra aplicación** de forma continua, o para **inyectar** la
traducción como si fuera un micrófono, macOS necesita un **dispositivo de audio virtual**.

## La solución gratuita: BlackHole

[BlackHole](https://github.com/ExistentialAudio/BlackHole) es un controlador de audio
virtual libre (GPL). Aparece como un dispositivo más y no cuesta nada.

```sh
brew install --cask blackhole-2ch
```

Reinicia el Mac después de instalarlo. Verás **BlackHole 2ch** en Sonido y en los
selectores de dispositivo de Polyglot.

### 1 · Traer el audio de la reunión a Polyglot

1. Abre **Configuración de Audio MIDI** (Aplicaciones › Utilidades).
2. Crea un **dispositivo de salida múltiple** con tu salida habitual + **BlackHole 2ch**.
   Marks both, so you keep hearing the meeting and BlackHole gets a copy.
3. En **Ajustes › Sonido**, elige ese dispositivo de salida múltiple.
4. En Polyglot: *Entrada* → **Micrófono**, *Dispositivo de entrada* → **BlackHole 2ch**.

Ahora Polyglot oye exactamente lo que sale por los altavoces.

> Sin BlackHole, la vía rápida es *Entrada* → **Audio del sistema o pestaña** y compartir
> la pestaña de la reunión. Funciona en Chrome y Edge; en macOS no permite capturar todo
> el sistema, solo la pestaña elegida.

### 2 · Devolver la traducción a la reunión

1. En Polyglot, *Voz* → **Kokoro-82M** (la voz del navegador no se puede rutear) y
   *Dispositivo de salida* → **BlackHole 2ch**.
2. En Discord, Zoom o Meet, elige **BlackHole 2ch** como **micrófono**.

Los demás oirán la traducción como si la dijeras tú.

> ⚠️ Si además tienes BlackHole como dispositivo de entrada en Polyglot, se produce un
> bucle: la traducción vuelve a entrar y se vuelve a traducir. Usa dispositivos distintos
> para oír la reunión y para devolver la traducción, o
> [BlackHole 16ch](https://github.com/ExistentialAudio/BlackHole), que permite canales
> separados en un mismo dispositivo.

## Por aplicación

| App | Capturar su audio | Enviarle la traducción |
|---|---|---|
| **Discord** | Salida múltiple con BlackHole | Micrófono = BlackHole |
| **Zoom** | Salida múltiple con BlackHole · o *Compartir audio del ordenador* si la reunión es tuya | Micrófono = BlackHole · en Zoom puedes usar un segundo micrófono |
| **Meet** | Salida múltiple con BlackHole · o compartir la pestaña | Micrófono = BlackHole |
| **Teams** | Salida múltiple con BlackHole | Micrófono = BlackHole |

## Equivalencias en otros sistemas

| Sistema | Dispositivo virtual |
|---|---|
| macOS | BlackHole, Loopback (de pago) |
| Windows | [VB-CABLE](https://vb-audio.com/Cable/) |
| Linux | PipeWire / PulseAudio (`pactl load-module module-null-sink`) |

Esto importa para la fase multiplataforma (Vx): el ruteo no es igual en cada sistema y
conviene que Polyglot detecte y explique la vía disponible en cada uno.

## Calidad

El pupitre de referencia del sector (Bosch DCN IDESK) trabaja de 30 Hz a 20 kHz. Para
interpretación real eso exige que **ningún tramo** del camino sea de banda estrecha: el
dispositivo virtual, la reunión y el navegador deben usar al menos 16 kHz (lo que usa
Polyglot internamente) y evitar el modo «manos libres» o la cancelación de eco cuando se
procesa voz de otra fuente.
