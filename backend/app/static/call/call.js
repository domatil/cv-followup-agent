// Call page. text: browser speech or typing. mazed: Percept-1 in a LiveKit room.
const token = location.pathname.split("/").filter(Boolean).pop();
const $ = (id) => document.getElementById(id);
const LOCALES = { en: "en-US", de: "de-AT" };

let ws = null;
let lang = "en";
let ended = false;
let recognition = null;
let listening = false;
let autoListen = true;
let provider = "text";
let room = null;
const segmentBubbles = new Map();

function setStatus(text, live = false) {
  $("status").textContent = text;
  $("status").classList.toggle("live", live);
}

function addMsg(kind, text) {
  const div = document.createElement("div");
  div.className = `msg ${kind}`;
  if (kind !== "system") {
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = kind === "agent" ? "AI assistant" : "You";
    div.appendChild(who);
  }
  div.appendChild(document.createTextNode(text));
  $("log").appendChild(div);
  $("log").scrollTop = $("log").scrollHeight;
}

// ---------- text to speech ----------
function pickVoice(locale) {
  const voices = speechSynthesis.getVoices();
  return voices.find((v) => v.lang === locale) || voices.find((v) => v.lang.startsWith(locale.slice(0, 2)));
}

function speak(text) {
  return new Promise((resolve) => {
    if (!("speechSynthesis" in window)) return resolve();
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = LOCALES[lang] || "en-US";
    const v = pickVoice(u.lang);
    if (v) u.voice = v;
    u.rate = 1.03;
    u.onend = resolve;
    u.onerror = resolve;
    speechSynthesis.speak(u);
  });
}

// ---------- speech to text ----------
function setupRecognition() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    $("micBtn").disabled = true;
    $("micLabel").textContent = "Speech not supported, please type";
    autoListen = false;
    return;
  }
  recognition = new SR();
  recognition.interimResults = true;
  recognition.continuous = false;
  let finalText = "";
  recognition.onstart = () => { listening = true; finalText = ""; $("micBtn").classList.add("listening"); $("micLabel").textContent = "Listening…"; };
  recognition.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      if (e.results[i].isFinal) finalText += e.results[i][0].transcript;
      else interim += e.results[i][0].transcript;
    }
    $("interim").textContent = interim || finalText;
  };
  recognition.onend = () => {
    listening = false;
    $("micBtn").classList.remove("listening");
    $("micLabel").textContent = "Speak";
    $("interim").textContent = "";
    if (finalText.trim()) sendAnswer(finalText.trim());
  };
  recognition.onerror = () => {};
}

function listen() {
  if (!recognition || listening || ended) return;
  recognition.lang = LOCALES[lang] || "en-US";
  try { recognition.start(); } catch (_) {}
}

// ---------- websocket (browser fallback) ----------
function send(obj) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); }

function sendAnswer(text) {
  if (!text || ended) return;
  addMsg("candidate", text);
  send({ type: "candidate_text", text, lang });
  setStatus("Thinking…", true);
}

async function onMessage(ev) {
  const msg = JSON.parse(ev.data);
  if (msg.type === "agent_text") {
    addMsg("agent", msg.text);
    setStatus("Assistant speaking", true);
    await speak(msg.text);
    setStatus(ended ? "Call ended" : "Your turn", !ended);
    if (!ended && autoListen) listen();
  } else if (msg.type === "switch_language") {
    lang = msg.lang;
    addMsg("system", lang === "de" ? "Language: German" : "Language: English");
  } else if (msg.type === "ended") {
    finish();
  } else if (msg.type === "error") {
    addMsg("system", "Error: " + msg.message);
  }
}

function finish() {
  if (ended) return;
  ended = true;
  setStatus("Call ended");
  if (recognition && listening) recognition.abort();
  setTimeout(() => { $("callArea").hidden = true; $("done").hidden = false; }, 1500);
}

// ---------- LiveKit (Percept-1) ----------
function transcriptIdentity(participantInfo) {
  if (!participantInfo) return "";
  if (typeof participantInfo === "string") return participantInfo;
  return participantInfo.identity || "";
}

function scrollLog() {
  const log = $("log");
  log.scrollTop = log.scrollHeight;
}

function openSegment(segmentId, kind) {
  const div = document.createElement("div");
  div.className = `msg ${kind}`;
  const who = document.createElement("span");
  who.className = "who";
  who.textContent = kind === "agent" ? "AI assistant" : "You";
  const body = document.createElement("span");
  body.className = "body";
  div.appendChild(who);
  div.appendChild(body);
  $("log").appendChild(div);
  const entry = { el: div, body };
  if (segmentId) segmentBubbles.set(segmentId, entry);
  return entry;
}

function streamPiece(chunk) {
  return typeof chunk === "string" ? chunk : String(chunk ?? "");
}

async function onTranscription(reader, participantInfo) {
  const identity = transcriptIdentity(participantInfo);
  // The worker sends the transcript that stays in time with the audio.
  // The Percept-1 participant repeats that text, so those streams are skipped.
  if (identity.startsWith("percept-1-")) {
    try {
      for await (const chunk of reader) {
        void chunk;
      }
    } catch (_) {}
    return;
  }
  const attrs = (reader.info && reader.info.attributes) || {};
  const segmentId = attrs["lk.segment_id"] || "";
  const isFinal = attrs["lk.transcription_final"] === "true";
  const candidate = identity.startsWith("candidate-");
  let entry = segmentId ? segmentBubbles.get(segmentId) : null;
  try {
    if (!candidate) {
      for await (const chunk of reader) {
        const piece = streamPiece(chunk);
        if (!piece) continue;
        if (!entry) entry = openSegment(segmentId, "agent");
        entry.body.textContent += piece;
        scrollLog();
      }
      return;
    }
    let message = "";
    for await (const chunk of reader) {
      message += streamPiece(chunk);
      const shown = message.trim();
      if (!shown) continue;
      if (!entry) entry = openSegment(segmentId, "candidate");
      entry.body.textContent = shown;
      entry.el.classList.toggle("interim", !isFinal);
      scrollLog();
    }
  } catch (_) {}
}

async function startMazed() {
  $("intro").hidden = true;
  $("callArea").hidden = false;
  $("micBtn").hidden = true;
  $("textInput").hidden = true;
  $("sendBtn").hidden = true;
  const LK = window.LivekitClient;
  if (!LK) {
    addMsg("system", "The call library did not load. Check the network and try again.");
    setStatus("Not connected");
    return;
  }
  setStatus("Connecting", true);
  let creds;
  try {
    const res = await fetch(`/call/${token}/livekit`);
    creds = await res.json();
    if (!res.ok) throw new Error(creds.detail || "Could not start the LiveKit call.");
  } catch (e) {
    addMsg("system", e.message || "Could not start the LiveKit call.");
    setStatus("Not connected");
    return;
  }
  room = new LK.Room();
  room.on(LK.RoomEvent.TrackSubscribed, (track) => {
    if (track.kind === LK.Track.Kind.Audio) {
      const el = track.attach();
      el.autoplay = true;
      el.dataset.livekitAudio = "1";
      document.body.appendChild(el);
    }
  });
  room.on(LK.RoomEvent.Disconnected, () => { if (!ended) finish(); });
  room.registerTextStreamHandler("lk.transcription", onTranscription);
  try {
    await room.connect(creds.url, creds.token);
    await room.startAudio();
    await room.localParticipant.setMicrophoneEnabled(true);
    setStatus("Connected", true);
  } catch (e) {
    addMsg("system", "Could not connect to the call.");
    setStatus("Not connected");
  }
}

function startText() {
  $("intro").hidden = true;
  $("callArea").hidden = false;
  setupRecognition();
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/call/${token}`);
  ws.onopen = () => { setStatus("Connected", true); send({ type: "start" }); };
  ws.onmessage = onMessage;
  ws.onclose = () => { if (!ended) { addMsg("system", "Connection closed."); finish(); } };
}

// ---------- wiring ----------
async function init() {
  try {
    const info = await (await fetch(`/call/${token}/info`)).json();
    provider = info.provider || "text";
    $("company").textContent = info.company;
    $("title").textContent = info.job_title;
    if (provider === "mazed") {
      $("hello").textContent = `Hello ${info.candidate_first_name}! This call takes about 5 minutes and is in English. It is audio only. The assistant uses your microphone.`;
    } else {
      $("hello").textContent = `Hello ${info.candidate_first_name}! This call takes about 5 minutes. You can speak (Chrome or Edge) or type your answers.`;
    }
    if (info.status === "ENDED") {
      $("startBtn").disabled = true;
      $("hello").textContent = "This call has already taken place. Thank you!";
    }
  } catch (_) {
    $("hello").textContent = "This call link is not valid.";
    $("startBtn").disabled = true;
  }
  speechSynthesis && speechSynthesis.getVoices();
}

$("startBtn").onclick = () => {
  if (provider === "mazed") startMazed();
  else startText();
};
$("micBtn").onclick = () => (listening ? recognition.stop() : listen());
$("sendBtn").onclick = () => { const t = $("textInput").value.trim(); $("textInput").value = ""; if (recognition && listening) recognition.abort(); sendAnswer(t); };
$("textInput").addEventListener("keydown", (e) => { if (e.key === "Enter") $("sendBtn").click(); });
$("textInput").addEventListener("focus", () => { autoListen = false; if (recognition && listening) recognition.abort(); });
$("hangupBtn").onclick = () => {
  if (provider === "mazed") {
    if (room) room.disconnect();
    finish();
    return;
  }
  send({ type: "hangup" });
  finish();
};
init();
