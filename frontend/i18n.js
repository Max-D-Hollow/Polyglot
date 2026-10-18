/* Textos de la interfaz. Español por defecto; inglés completo. */
const STRINGS = {
  es: {
    tagline: "Interpretación simultánea",
    uiLang: "Idioma de la interfaz",
    "status.idle": "En espera",
    "status.loading": "Cargando modelos",
    "status.listening": "En el aire",
    "status.error": "Error",
    "setup.title": "Mesa de interpretación",
    "setup.floor": "Idioma de sala",
    "setup.floorHint": "El idioma que habla el ponente.",
    "setup.channelHint": "Hasta tres canales a la vez. El canal marcado es el que suena.",
    "setup.channel": "Canal",
    "setup.disabled": "Sin usar",
    "setup.target": "Idioma de destino",
    "setup.from": "Traduce desde",
    "setup.fromFloor": "Sala",
    "setup.relay": "relé",
    "setup.listen": "Escuchar este canal",
    "setup.listenShort": "Escuchar",
    "io.title": "Señal",
    "io.source": "Entrada",
    "io.mic": "Micrófono",
    "io.system": "Audio del sistema o pestaña",
    "io.file": "Archivo de audio",
    "io.inputDevice": "Dispositivo de entrada",
    "io.outputDevice": "Dispositivo de salida",
    "io.voice": "Voz",
    "io.voiceBrowser": "Voz del navegador",
    "io.voiceKokoro": "Kokoro-82M",
    "io.filePick": "Archivo",
    "io.start": "Iniciar",
    "io.stop": "Detener",
    "io.hintMic": "Habla con normalidad. La traducción aparece mientras hablas.",
    "io.hintSystem": "Elige la pestaña o la pantalla que quieras traducir y comparte su audio.",
    "io.hintFile": "Se reproduce a velocidad real, como si fuera en directo.",
    "io.noOutput": "El dispositivo de salida solo se aplica a la voz Kokoro; la voz del navegador usa la salida del sistema.",
    "live.title": "En vivo",
    "live.original": "Original",
    "live.translation": "Traducción",
    "live.empty": "Pulsa «Iniciar» y habla: aquí aparecerá el texto en vivo.",
    "live.untranslated": "…",
    "foot.privacy": "Se procesa en tu equipo. No se guarda el audio.",
    "err.mic": "No se pudo acceder al micrófono.",
    "err.system": "No se pudo capturar el audio del sistema.",
    "err.file": "No se pudo leer el archivo de audio.",
    "err.server": "No hay conexión con el motor.",
    "err.audio": "El navegador no soporta la captura de audio necesaria.",
    "latency": "latencia",
  },
  en: {
    tagline: "Simultaneous interpreting",
    uiLang: "Interface language",
    "status.idle": "Idle",
    "status.loading": "Loading models",
    "status.listening": "On air",
    "status.error": "Error",
    "setup.title": "Interpreter desk",
    "setup.floor": "Floor language",
    "setup.floorHint": "The language the speaker is using.",
    "setup.channelHint": "Up to three channels at once. The marked one is what you hear.",
    "setup.channel": "Channel",
    "setup.disabled": "Off",
    "setup.target": "Target language",
    "setup.from": "Translates from",
    "setup.fromFloor": "Floor",
    "setup.relay": "relay",
    "setup.listen": "Listen to this channel",
    "setup.listenShort": "Listen",
    "io.title": "Signal",
    "io.source": "Input",
    "io.mic": "Microphone",
    "io.system": "System or tab audio",
    "io.file": "Audio file",
    "io.inputDevice": "Input device",
    "io.outputDevice": "Output device",
    "io.voice": "Voice",
    "io.voiceBrowser": "Browser voice",
    "io.voiceKokoro": "Kokoro-82M",
    "io.filePick": "File",
    "io.start": "Start",
    "io.stop": "Stop",
    "io.hintMic": "Speak normally. The translation appears as you speak.",
    "io.hintSystem": "Pick the tab or screen you want translated and share its audio.",
    "io.hintFile": "Played at real speed, as if it were live.",
    "io.noOutput": "The output device only applies to the Kokoro voice; the browser voice uses the system output.",
    "live.title": "Live",
    "live.original": "Original",
    "live.translation": "Translation",
    "live.empty": "Press Start and speak: the live text shows up here.",
    "live.untranslated": "…",
    "foot.privacy": "Processed on your machine. Audio is not stored.",
    "err.mic": "Could not access the microphone.",
    "err.system": "Could not capture the system audio.",
    "err.file": "Could not read the audio file.",
    "err.server": "No connection to the engine.",
    "err.audio": "This browser does not support the required audio capture.",
    "latency": "latency",
  },
};

const I18N = {
  lang: "es",
  t(key) {
    return STRINGS[this.lang]?.[key] ?? STRINGS.es[key] ?? key;
  },
  apply(root = document) {
    for (const node of root.querySelectorAll("[data-i18n]")) {
      node.textContent = this.t(node.dataset.i18n);
    }
    for (const node of root.querySelectorAll("[data-i18n-aria]")) {
      node.setAttribute("aria-label", this.t(node.dataset.i18nAria));
    }
    document.documentElement.lang = this.lang;
  },
  set(lang) {
    this.lang = STRINGS[lang] ? lang : "es";
    localStorage.setItem("polyglot.ui", this.lang);
    this.apply();
  },
};

I18N.set(localStorage.getItem("polyglot.ui") || (navigator.language || "es").slice(0, 2));
