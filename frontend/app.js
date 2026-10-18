/* ═══════════════════════════════════════════════════════════════════════
   Polyglot — lógica de la interfaz

   Captura audio a 16 kHz mono, lo envía por WebSocket y pinta la
   transcripción original y traducida de cada canal. El audio traducido se
   reproduce con la voz del navegador o con Kokoro (servidor yovoice).
   ═══════════════════════════════════════════════════════════════════════ */
"use strict";

const $ = (sel) => document.querySelector(sel);

const MAX_LINES = 240;
const SLOTS = ["A", "B", "C"];
const FRAME = 2048;             // muestras por envío (128 ms a 16 kHz)

// Idiomas donde el código del catálogo no es el que espera SpeechSynthesis.
const SPEECH_LANG = { zh: "zh-CN", tl: "fil-PH", he: "he-IL", no: "nb-NO", sr: "sr-RS" };

const WORKLET = `
class PCM16 extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = Math.max(1, Math.round(sampleRate / 16000));
    this.frame = [];
    this.acc = 0;
    this.n = 0;
  }
  process(inputs) {
    const input = inputs[0];
    if (!input || !input.length) return true;
    const ch = input[0];
    for (let i = 0; i < ch.length; i++) {
      this.acc += ch[i];
      if (++this.n >= this.ratio) {
        this.frame.push(this.acc / this.n);
        this.acc = 0;
        this.n = 0;
      }
    }
    while (this.frame.length >= 1024) {
      const block = this.frame.splice(0, 1024);
      const out = new Int16Array(1024);
      for (let i = 0; i < 1024; i++) {
        const s = Math.max(-1, Math.min(1, block[i]));
        out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      this.port.postMessage(out.buffer, [out.buffer]);
    }
    return true;
  }
}
registerProcessor("pcm16", PCM16);
`;

const state = {
  config: null,
  langs: new Map(),
  floor: "es",
  channels: SLOTS.map((_, i) => ({ on: i === 0, lang: ["en", "fr", "de"][i], relay: null })),
  active: "A",
  idOf: {},          // ranura → id del servidor ("A"…)
  langOf: {},        // id del servidor → código de idioma
  source: "mic",
  inputDevice: "",
  outputDevice: "",
  tts: "browser",
  running: false,
  ws: null,
  ctx: null,
  node: null,
  stream: null,
  fileTimer: null,
  lines: new Map(),
};

/* ── Utilidades ──────────────────────────────────────────────────────── */

const setStatus = (key) => {
  $("#status").dataset.state = key;
  $("#status-text").textContent = I18N.t(`status.${key}`);
};

const setHint = (text) => {
  $("#io-hint").textContent = text || I18N.t("io.hintMic");
};

const langName = (code) => state.langs.get(code)?.[I18N.lang] || code;

const speechLang = (code) => SPEECH_LANG[code] || code;

const isRtl = (code) => Boolean(state.langs.get(code)?.rtl);

function fillSelect(select, items, value) {
  select.replaceChildren(
    ...items.map(({ value: v, label }) => {
      const option = document.createElement("option");
      option.value = v;
      option.textContent = label;
      return option;
    })
  );
  if (value !== undefined) select.value = value;
}

/* ── Mesa de interpretación ──────────────────────────────────────────── */

function languageItems(codes) {
  return codes.map((code) => ({ value: code, label: langName(code) }));
}

function renderFloor() {
  const floorCodes = [...state.langs.entries()]
    .filter(([, lang]) => lang.floor)
    .map(([code]) => code);
  fillSelect($("#floor"), languageItems(floorCodes), state.floor);
}

function renderChannels() {
  const host = $("#channels");
  host.replaceChildren();

  state.channels.forEach((channel, index) => {
    const id = SLOTS[index];
    const card = document.createElement("article");
    card.className = "ch-card";
    card.dataset.slot = id;
    card.dataset.on = String(channel.on);
    card.dataset.live = String(channel.on && id === state.active);

    const head = document.createElement("div");
    head.className = "ch-head";

    const title = document.createElement("span");
    title.className = "ch-id";
    title.textContent = `${I18N.t("setup.channel")} ${id}`;

    const toggleLabel = document.createElement("label");
    toggleLabel.className = "ch-switch";
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.checked = channel.on;
    toggle.addEventListener("change", () => {
      channel.on = toggle.checked;
      if (!channel.on && state.active === id) activate(firstEnabled());
      renderChannels();
      repush();
    });
    const toggleText = document.createElement("span");
    toggleText.textContent = I18N.t("setup.target");
    toggleLabel.append(toggle, toggleText);
    head.append(title, toggleLabel);

    const langRow = document.createElement("div");
    langRow.className = "ch-row";
    const langLabel = document.createElement("span");
    langLabel.textContent = I18N.t("setup.target");
    const langSelect = document.createElement("select");
    fillSelect(
      langSelect,
      languageItems([...state.langs.keys()]),
      channel.lang
    );
    langSelect.disabled = !channel.on;
    langSelect.addEventListener("change", () => {
      channel.lang = langSelect.value;
      repush();
    });
    langRow.append(langLabel, langSelect);

    const relayRow = document.createElement("div");
    relayRow.className = "ch-row";
    const relayLabel = document.createElement("span");
    relayLabel.textContent = I18N.t("setup.from");
    const relaySelect = document.createElement("select");
    // Solo se puede tomar como fuente un canal anterior: evita ciclos.
    const sources = [{ value: "", label: I18N.t("setup.fromFloor") }].concat(
      SLOTS.slice(0, index)
        .filter((slot) => state.channels[SLOTS.indexOf(slot)].on)
        .map((slot) => ({ value: slot, label: `${I18N.t("setup.relay")} ${slot}` }))
    );
    fillSelect(relaySelect, sources, channel.relay || "");
    relaySelect.disabled = !channel.on || index === 0;
    relaySelect.addEventListener("change", () => {
      channel.relay = relaySelect.value || null;
      repush();
    });
    relayRow.append(relayLabel, relaySelect);

    const listen = document.createElement("button");
    listen.type = "button";
    listen.className = "ch-listen";
    listen.textContent = I18N.t("setup.listenShort");
    listen.title = I18N.t("setup.listen");
    listen.disabled = !channel.on;
    listen.addEventListener("click", () => activate(id));

    card.append(head, langRow, relayRow, listen);
    host.append(card);
  });

  renderBadge();
}

function enabled() {
  return state.channels
    .map((channel, index) => ({ ...channel, slot: SLOTS[index] }))
    .filter((channel) => channel.on);
}

function firstEnabled() {
  return enabled()[0]?.slot || null;
}

function activate(slot) {
  if (!slot) return;
  state.active = slot;
  for (const card of $("#channels").children) {
    card.dataset.live = String(card.dataset.slot === slot && card.dataset.on === "true");
  }
  for (const line of state.lines.values()) {
    for (const row of line.querySelectorAll(".tr")) row.dataset.live = String(row.dataset.ch === state.active);
  }
  renderBadge();
  if (state.running && state.ws?.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify({ type: "active", channel: state.idOf[slot] }));
  }
}

function renderBadge() {
  const channel = state.channels[SLOTS.indexOf(state.active)];
  $("#active-badge").textContent = channel
    ? `${I18N.t("setup.channel")} ${state.active} · ${langName(channel.lang)}`
    : "";
}

function payload() {
  const list = enabled();
  state.idOf = {};
  state.langOf = {};
  list.forEach((channel, index) => {
    const id = SLOTS[index];
    state.idOf[channel.slot] = id;
    state.langOf[id] = channel.lang;
  });
  return {
    type: "start",
    floor: state.floor,
    active: state.idOf[state.active] || SLOTS[0],
    tts: state.tts,
    channels: list.map((channel) => ({
      lang: channel.lang,
      relay: channel.relay ? state.idOf[channel.relay] || null : null,
    })),
  };
}

function repush() {
  if (!state.running) return;
  for (const line of state.lines.values()) line.remove();
  state.lines.clear();
  state.ws?.send(JSON.stringify(payload()));
}

/* ── Transcripción ───────────────────────────────────────────────────── */

function lineFor(seg) {
  let line = state.lines.get(seg);
  if (line) return line;

  line = document.createElement("div");
  line.className = "line";
  line.dataset.final = "false";
  line.innerHTML = '<div class="cell original"></div><div class="cell translation"></div>';
  state.lines.set(seg, line);
  $("#lines").append(line);
  $("#empty").hidden = true;

  if (state.lines.size > MAX_LINES) {
    const oldest = Math.min(...state.lines.keys());
    state.lines.get(oldest)?.remove();
    state.lines.delete(oldest);
  }
  return line;
}

function draw(payload_) {
  const line = lineFor(payload_.seg);
  line.dataset.final = String(payload_.type === "final");
  line.querySelector(".cell.original").textContent = payload_.floor;

  const cell = line.querySelector(".cell.translation");
  cell.replaceChildren();
  for (const [id, lang] of Object.entries(state.langOf)) {
    const row = document.createElement("div");
    row.className = "tr";
    row.dataset.ch = id;
    row.dataset.live = String(id === state.active);

    const badge = document.createElement("b");
    badge.textContent = `${id} · ${langName(lang)}`;

    const text = document.createElement("span");
    text.textContent = payload_.translations[id] || I18N.t("live.untranslated");
    if (isRtl(lang)) text.dir = "rtl";

    row.append(badge, text);
    cell.append(row);
  }

  const lines = $("#lines");
  const nearBottom = lines.scrollHeight - lines.scrollTop - lines.clientHeight < 120;
  if (nearBottom) lines.scrollTop = lines.scrollHeight;

  if (payload_.latency) {
    const latency = $("#latency");
    latency.hidden = false;
    latency.textContent = `${I18N.t("latency")} ${(payload_.latency.total_ms / 1000).toFixed(1)} s`;
  }
}

/* ── Voz ─────────────────────────────────────────────────────────────── */

function speak(text, langCode) {
  if (!text || !window.speechSynthesis) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = speechLang(langCode);
  utterance.rate = 1.02;
  const base = speechLang(langCode).slice(0, 2);
  const voice = speechSynthesis
    .getVoices()
    .find((v) => v.lang.startsWith(base) && v.localService) ||
    speechSynthesis.getVoices().find((v) => v.lang.startsWith(base));
  if (voice) utterance.voice = voice;
  speechSynthesis.cancel(); // el intérprete no debe ir acumulando retraso
  speechSynthesis.speak(utterance);
}

function playWav(base64) {
  const player = $("#player");
  player.src = `data:audio/wav;base64,${base64}`;
  if (state.outputDevice && player.setSinkId) {
    player.setSinkId(state.outputDevice).catch(() => {});
  }
  player.play().catch(() => {});
}

/* ── Conexión ────────────────────────────────────────────────────────── */

function connect() {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${scheme}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  return new Promise((resolve, reject) => {
    ws.onopen = () => resolve(ws);
    ws.onerror = () => reject(new Error(I18N.t("err.server")));
  });
}

function onMessage(event) {
  if (typeof event.data !== "string") return;
  const message = JSON.parse(event.data);
  switch (message.type) {
    case "ready":
      setStatus("listening");
      break;
    case "partial":
    case "final":
      draw(message);
      if (message.type === "final" && state.tts === "browser") {
        const channel = state.channels[SLOTS.indexOf(state.active)];
        if (channel) speak(message.translations[state.active], channel.lang);
      }
      break;
    case "audio":
      playWav(message.wav);
      break;
    case "stopped":
      state.onStopped?.();
      break;
    case "error":
      setStatus("error");
      setHint(message.message);
      break;
  }
}

/* ── Captura de audio ────────────────────────────────────────────────── */

async function startCapture() {
  if (state.source === "system") {
    state.stream = await navigator.mediaDevices.getDisplayMedia({
      audio: true,
      video: true,
    });
    if (!state.stream.getAudioTracks().length) {
      throw new Error(I18N.t("err.system"));
    }
  } else {
    state.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        deviceId: state.inputDevice ? { exact: state.inputDevice } : undefined,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
  }
  await refreshDevices();

  let ctx;
  try {
    ctx = new AudioContext({ sampleRate: 16000 });
  } catch {
    ctx = new AudioContext();
  }
  state.ctx = ctx;
  await ctx.resume();

  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  await ctx.audioWorklet.addModule(url);
  URL.revokeObjectURL(url);

  state.node = new AudioWorkletNode(ctx, "pcm16");
  state.node.port.onmessage = (message) => {
    if (state.ws?.readyState !== WebSocket.OPEN) return;
    state.ws.send(message.data);
    meter(message.data);
  };
  ctx.createMediaStreamSource(state.stream).connect(state.node);
}

async function playFile(file) {
  const ctx = new AudioContext();
  const decoded = await ctx.decodeAudioData(await file.arrayBuffer());
  await ctx.close();

  const off = new OfflineAudioContext(1, Math.ceil(decoded.duration * 16000), 16000);
  const source = off.createBufferSource();
  source.buffer = decoded;
  source.connect(off.destination);
  source.start();
  const rendered = await off.startRendering();
  const channel = rendered.getChannelData(0);

  let offset = 0;
  const pump = () => {
    if (!state.running) return;
    const slice = channel.subarray(offset, offset + 2 * FRAME);
    offset += 2 * FRAME;
    if (slice.length) {
      const pcm = new Int16Array(slice.length);
      for (let i = 0; i < slice.length; i++) {
        const s = Math.max(-1, Math.min(1, slice[i]));
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      if (state.ws?.readyState === WebSocket.OPEN) state.ws.send(pcm.buffer);
      meter(pcm.buffer);
      state.fileTimer = setTimeout(pump, 128);
    } else {
      stop();
    }
  };
  pump();
}

function meter(buffer) {
  const pcm = new Int16Array(buffer);
  let sum = 0;
  for (let i = 0; i < pcm.length; i++) sum += (pcm[i] / 32768) ** 2;
  const rms = Math.sqrt(sum / pcm.length);
  $("#meter").style.transform = `scaleX(${Math.min(1, rms * 12)})`;
}

/* ── Dispositivos ────────────────────────────────────────────────────── */

async function refreshDevices() {
  if (!navigator.mediaDevices?.enumerateDevices) return;
  const devices = await navigator.mediaDevices.enumerateDevices();
  const named = (list, fallback) =>
    [{ value: "", label: fallback }].concat(
      list.map((device, index) => ({
        value: device.deviceId,
        label: device.label || `Dispositivo ${index + 1}`,
      }))
    );

  fillSelect(
    $("#input-device"),
    named(devices.filter((d) => d.kind === "audioinput"), "Predeterminado"),
    state.inputDevice
  );
  fillSelect(
    $("#output-device"),
    named(devices.filter((d) => d.kind === "audiooutput"), "Predeterminado"),
    state.outputDevice
  );
}

/* ── Arranque y parada ───────────────────────────────────────────────── */

async function start() {
  setStatus("loading");
  setHint("");
  try {
    state.ws = await connect();
    state.ws.onmessage = onMessage;
    state.ws.onclose = () => {
      if (state.running) {
        setStatus("error");
        setHint(I18N.t("err.server"));
      }
    };
    state.ws.send(JSON.stringify(payload()));

    if (state.source === "file") {
      const file = $("#file").files[0];
      if (!file) throw new Error(I18N.t("err.file"));
      state.running = true;
      await playFile(file);
    } else {
      await startCapture();
      state.running = true;
    }

    $("#toggle").dataset.on = "true";
    $("#toggle").querySelector("span").textContent = I18N.t("io.stop");
  } catch (error) {
    setStatus("error");
    setHint(error.message);
    await stop();
  }
}

async function stop() {
  const wasRunning = state.running;
  state.running = false;
  clearTimeout(state.fileTimer);
  window.speechSynthesis?.cancel();
  $("#player").pause();

  // Al parar, el motor puede tener unos segundos de audio en cola. Se le da
  // margen para que emita el cierre del último segmento antes de cortar.
  if (wasRunning && state.ws?.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify({ type: "stop" }));
    await new Promise((resolve) => {
      state.onStopped = resolve;
      setTimeout(resolve, 6000);
    });
    state.onStopped = null;
  }

  state.node?.disconnect();
  state.node = null;
  state.stream?.getTracks().forEach((track) => track.stop());
  state.stream = null;
  if (state.ctx && state.ctx.state !== "closed") await state.ctx.close();
  state.ctx = null;

  if (state.ws) {
    if (state.ws.readyState === WebSocket.OPEN) state.ws.close();
    state.ws = null;
  }

  $("#meter").style.transform = "scaleX(0)";
  $("#toggle").dataset.on = "false";
  $("#toggle").querySelector("span").textContent = I18N.t("io.start");
  setStatus("idle");
  setHint("");
}

/* ── Interfaz ────────────────────────────────────────────────────────── */

function toggleSourceFields() {
  $("#field-file").hidden = state.source !== "file";
  $("#field-mic").hidden = state.source === "file";
  setHint(I18N.t(`io.hint${state.source === "mic" ? "Mic" : state.source === "system" ? "System" : "File"}`));
}

function bind() {
  $("#floor").addEventListener("change", (event) => {
    state.floor = event.target.value;
    repush();
  });

  $("#source").addEventListener("change", (event) => {
    state.source = event.target.value;
    toggleSourceFields();
  });

  $("#input-device").addEventListener("change", (event) => {
    state.inputDevice = event.target.value;
  });

  $("#output-device").addEventListener("change", (event) => {
    state.outputDevice = event.target.value;
  });

  $("#tts").addEventListener("change", (event) => {
    state.tts = event.target.value;
    repush();
  });

  $("#toggle").addEventListener("click", () => (state.running ? stop() : start()));

  for (const button of document.querySelectorAll("[data-ui-lang]")) {
    button.addEventListener("click", () => {
      I18N.set(button.dataset.uiLang);
      for (const other of document.querySelectorAll("[data-ui-lang]")) {
        other.setAttribute("aria-pressed", String(other === button));
      }
      renderFloor();
      renderChannels();
      toggleSourceFields();
      setStatus($("#status").dataset.state);
      document
        .querySelectorAll("#tts option")
        .forEach((option) => (option.textContent = I18N.t(option.dataset.i18n || "")));
      document
        .querySelectorAll("#source option")
        .forEach((option) => (option.textContent = I18N.t(option.dataset.i18n || "")));
    });
  }

  navigator.mediaDevices?.addEventListener("devicechange", refreshDevices);
  window.speechSynthesis?.addEventListener?.("voiceschanged", () => {});
}

async function init() {
  state.config = await (await fetch("/api/config")).json();
  for (const language of state.config.languages) state.langs.set(language.code, language);
  $("#profile").textContent = state.config.profile.toUpperCase();

  const kokoro = $("#tts").querySelector('option[value="kokoro"]');
  kokoro.disabled = !state.config.tts.kokoro;
  if (!state.config.tts.kokoro) {
    kokoro.textContent = `${I18N.t("io.voiceKokoro")} — yovoice no disponible`;
  }

  renderFloor();
  renderChannels();
  toggleSourceFields();
  bind();
  await refreshDevices();
  setStatus("idle");
}

init().catch((error) => {
  setStatus("error");
  setHint(error.message);
});
