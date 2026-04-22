const form = document.getElementById("infer-form");
const outputEl = document.getElementById("output");
const rawEl = document.getElementById("raw");
const healthEl = document.getElementById("health");
const ttsPlayBtn = document.getElementById("tts-play");
const ttsStopBtn = document.getElementById("tts-stop");
const ttsBackendToggle = document.getElementById("tts-backend-toggle");
const ttsVoiceSelect = document.getElementById("tts-voice");
const ttsSpeedInput = document.getElementById("tts-speed");
const ttsSpeedValue = document.getElementById("tts-speed-value");
const ttsStatus = document.getElementById("tts-status");

let lastOutputText = "";
let backendAudio = null;

async function loadHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    healthEl.textContent = `Backend: ${data.status} | NIM reachable: ${data.nim_reachable} | ${data.detail}`;
  } catch (err) {
    healthEl.textContent = `Health check failed: ${err}`;
  }
}

async function loadVoices() {
  ttsVoiceSelect.innerHTML = "";
  const defaultOption = document.createElement("option");
  defaultOption.value = "";
  defaultOption.textContent = "Default voice";
  ttsVoiceSelect.appendChild(defaultOption);
  try {
    const res = await fetch("/tts/voices");
    if (!res.ok) {
      ttsStatus.textContent = "Could not load backend voices.";
      return;
    }
    const data = await res.json();
    for (const voice of data.voices || []) {
      const option = document.createElement("option");
      option.value = voice;
      option.textContent = voice;
      ttsVoiceSelect.appendChild(option);
    }
    if (data.default_voice) {
      ttsVoiceSelect.value = data.default_voice;
    }
  } catch (_err) {
    ttsStatus.textContent = "Backend voices unavailable; browser speech still works.";
  }
}

function stopSpeech() {
  if (window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
  if (backendAudio) {
    backendAudio.pause();
    backendAudio.currentTime = 0;
    backendAudio = null;
  }
}

async function playWithBackend(text) {
  const speed = Number(ttsSpeedInput.value);
  const voice = ttsVoiceSelect.value || null;
  const response = await fetch("/tts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice, speed }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${response.status}`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  backendAudio = new Audio(url);
  backendAudio.onended = () => {
    URL.revokeObjectURL(url);
    backendAudio = null;
    ttsStatus.textContent = "TTS playback finished.";
  };
  await backendAudio.play();
}

async function playWithBrowser(text) {
  if (!window.speechSynthesis) {
    throw new Error("Web Speech API unavailable.");
  }
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = Number(ttsSpeedInput.value);
  return new Promise((resolve, reject) => {
    utterance.onend = () => resolve();
    utterance.onerror = () => reject(new Error("Browser speech failed."));
    window.speechSynthesis.speak(utterance);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  outputEl.textContent = "Running inference...";
  rawEl.textContent = "Running inference...";

  const data = new FormData(form);
  const prompt = data.get("prompt");
  if (!prompt || !String(prompt).trim()) {
    outputEl.textContent = "Prompt is required.";
    rawEl.textContent = "Prompt is required.";
    return;
  }

  try {
    const res = await fetch("/infer", {
      method: "POST",
      body: data,
    });
    const body = await res.json();
    if (!res.ok) {
      outputEl.textContent = `Error: ${body.detail || res.status}`;
      rawEl.textContent = JSON.stringify(body, null, 2);
      lastOutputText = "";
      return;
    }
    lastOutputText = body.output_text || "";
    outputEl.textContent = lastOutputText || "(empty model output)";
    rawEl.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    outputEl.textContent = `Request failed: ${err}`;
    rawEl.textContent = `Request failed: ${err}`;
    lastOutputText = "";
  }
});

ttsPlayBtn.addEventListener("click", async () => {
  if (!lastOutputText.trim()) {
    ttsStatus.textContent = "No output text to read yet.";
    return;
  }
  stopSpeech();
  ttsStatus.textContent = "Starting TTS playback...";
  try {
    if (ttsBackendToggle.checked) {
      await playWithBackend(lastOutputText);
      ttsStatus.textContent = "Playing with backend TTS.";
      return;
    }
    await playWithBrowser(lastOutputText);
    ttsStatus.textContent = "Played with browser speech.";
  } catch (_err) {
    try {
      await playWithBackend(lastOutputText);
      ttsStatus.textContent = "Browser speech failed; using backend TTS.";
    } catch (fallbackErr) {
      ttsStatus.textContent = `TTS failed: ${fallbackErr}`;
    }
  }
});

ttsStopBtn.addEventListener("click", () => {
  stopSpeech();
  ttsStatus.textContent = "TTS stopped.";
});

ttsSpeedInput.addEventListener("input", () => {
  ttsSpeedValue.textContent = `${Number(ttsSpeedInput.value).toFixed(1)}x`;
});

loadVoices();
loadHealth();
