// Browser side of the call (text provider): Web Speech API for STT/TTS, or typing.
const token = location.pathname.split("/").filter(Boolean).pop();
const $ = (id) => document.getElementById(id);
const LOCALES = { en: "en-US", de: "de-AT" };

let ws = null;
let lang = "en";
let ended = false;
let pendingShare = null;
let recognition = null;
let listening = false;
let autoListen = true;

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

// ---------- websocket ----------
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
    if (!ended && autoListen && !pendingShare) listen();
  } else if (msg.type === "switch_language") {
    lang = msg.lang;
    addMsg("system", lang === "de" ? "Language: German" : "Language: English");
  } else if (msg.type === "request_screen_share") {
    pendingShare = msg.question_id;
    $("sharePrompt").textContent = "Optional: share your screen to show your work. Only one screenshot of the screen is saved, no camera.";
    $("shareBox").hidden = false;
  } else if (msg.type === "screen_received") {
    addMsg("system", "Screen received: " + msg.description);
    if (autoListen) listen();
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

// ---------- screen share ----------
async function shareScreen() {
  try {
    const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
    const video = $("shareVideo");
    video.srcObject = stream;
    video.hidden = false;
    await new Promise((r) => (video.onloadedmetadata = r));
    await new Promise((r) => setTimeout(r, 800));
    const scale = Math.min(1, 1280 / video.videoWidth);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    const image = canvas.toDataURL("image/jpeg", 0.8);
    stream.getTracks().forEach((t) => t.stop());
    video.hidden = true;
    send({ type: "screen_snapshot", question_id: pendingShare, image });
    addMsg("system", "Screenshot sent. The assistant is looking at it…");
  } catch (e) {
    send({ type: "screen_share_declined", question_id: pendingShare });
    addMsg("system", "Screen sharing skipped.");
  }
  pendingShare = null;
  $("shareBox").hidden = true;
}

// ---------- wiring ----------
async function init() {
  try {
    const info = await (await fetch(`/call/${token}/info`)).json();
    $("company").textContent = info.company;
    $("title").textContent = info.job_title;
    $("hello").textContent = `Hello ${info.candidate_first_name}! This call takes about 5 minutes. You can speak (Chrome or Edge) or type your answers.`;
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
  $("intro").hidden = true;
  $("callArea").hidden = false;
  setupRecognition();
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/call/${token}`);
  ws.onopen = () => { setStatus("Connected", true); send({ type: "start" }); };
  ws.onmessage = onMessage;
  ws.onclose = () => { if (!ended) { addMsg("system", "Connection closed."); finish(); } };
};
$("micBtn").onclick = () => (listening ? recognition.stop() : listen());
$("sendBtn").onclick = () => { const t = $("textInput").value.trim(); $("textInput").value = ""; if (recognition && listening) recognition.abort(); sendAnswer(t); };
$("textInput").addEventListener("keydown", (e) => { if (e.key === "Enter") $("sendBtn").click(); });
$("textInput").addEventListener("focus", () => { autoListen = false; if (recognition && listening) recognition.abort(); });
$("shareBtn").onclick = shareScreen;
$("skipShareBtn").onclick = () => { send({ type: "screen_share_declined", question_id: pendingShare }); pendingShare = null; $("shareBox").hidden = true; listen(); };
$("hangupBtn").onclick = () => { send({ type: "hangup" }); finish(); };
init();
