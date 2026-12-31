const $ = (selector) => document.querySelector(selector);
const serverInput = $("#server-url");
const workflowInput = $("#workflow-file");
const generateButton = $("#generate-button");
const promptInput = $("#prompt");
const toast = $("#toast");

let workflow = null;
let toastTimer;
const stored = JSON.parse(localStorage.getItem("open-video-studio-settings") || "{}");
if (stored.serverUrl) serverInput.value = stored.serverUrl;
if (stored.prompt) promptInput.value = stored.prompt;
if (stored.negativePrompt) $("#negative-prompt").value = stored.negativePrompt;
$("#prompt-count").textContent = `${promptInput.value.length.toLocaleString()} / 8,000`;

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 4000);
}

function saveSettings() {
  localStorage.setItem("open-video-studio-settings", JSON.stringify({
    serverUrl: serverInput.value,
    prompt: promptInput.value,
    negativePrompt: $("#negative-prompt").value,
  }));
}

function updateGenerateButton() {
  generateButton.disabled = !workflow || !promptInput.value.trim();
}

function setConnection(connected, message) {
  const status = $("#connection-status");
  status.innerHTML = `<span class="status-dot ${connected ? "" : "offline"}"></span> ${message}`;
}

async function connect() {
  setConnection(false, "Connecting...");
  $("#connection-status .status-dot").classList.add("pending");
  $("#connect-button").disabled = true;
  try {
    const response = await fetch(`/api/connect?serverUrl=${encodeURIComponent(serverInput.value.trim())}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    setConnection(true, "ComfyUI connected");
    saveSettings();
    showToast("Connected to your local ComfyUI server.");
  } catch (error) {
    setConnection(false, "Not connected");
    showToast(error.message || "Could not connect to ComfyUI.", true);
  } finally {
    $("#connect-button").disabled = false;
  }
}

$("#connect-button").addEventListener("click", connect);
serverInput.addEventListener("change", saveSettings);

promptInput.addEventListener("input", () => {
  $("#prompt-count").textContent = `${promptInput.value.length.toLocaleString()} / 8,000`;
  saveSettings();
  updateGenerateButton();
});
$("#negative-prompt").addEventListener("input", saveSettings);

workflowInput.addEventListener("change", async () => {
  const file = workflowInput.files[0];
  if (!file) return;
  try {
    const parsed = JSON.parse(await file.text());
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("The workflow must be a ComfyUI API-format JSON object.");
    }
    workflow = parsed;
    $("#workflow-name").textContent = file.name;
    updateGenerateButton();
    showToast(`Loaded ${file.name}`);
  } catch (error) {
    workflow = null;
    $("#workflow-name").textContent = "Choose workflow JSON";
    updateGenerateButton();
    showToast(error.message || "Could not read the workflow JSON.", true);
  }
});

function appendResult(output) {
  $("#empty-state")?.remove();
  const card = document.createElement("article");
  card.className = "result-card";
  const media = document.createElement(output.kind === "video" ? "video" : "img");
  media.className = "result-media";
  media.src = output.url;
  media.alt = output.filename || "Generated output";
  if (output.kind === "video") {
    media.controls = true;
    media.loop = true;
    media.playsInline = true;
  }
  const info = document.createElement("div");
  info.className = "result-info";
  const title = document.createElement("strong");
  title.textContent = output.filename || "Generated output";
  const type = document.createElement("small");
  type.textContent = output.kind.toUpperCase();
  info.append(title, type);
  card.append(media, info);
  $("#result-list").prepend(card);
  $("#result-count").textContent = String($("#result-list").querySelectorAll(".result-card").length);
}

async function pollStatus(promptId) {
  const started = Date.now();
  while (Date.now() - started < 30 * 60 * 1000) {
    await new Promise((resolve) => setTimeout(resolve, 2500));
    const response = await fetch(`/api/status?serverUrl=${encodeURIComponent(serverInput.value.trim())}&id=${encodeURIComponent(promptId)}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    if (result.state === "completed") {
      if (!result.outputs.length) throw new Error("ComfyUI finished, but the workflow returned no viewable outputs.");
      result.outputs.forEach(appendResult);
      return;
    }
  }
  throw new Error("Generation is taking longer than expected. Check ComfyUI and try refreshing the results.");
}

generateButton.addEventListener("click", async () => {
  updateGenerateButton();
  if (generateButton.disabled) return;
  generateButton.disabled = true;
  generateButton.innerHTML = "<span>◌</span> Sending to ComfyUI...";
  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        serverUrl: serverInput.value.trim(),
        workflow,
        prompt: promptInput.value.trim(),
        negativePrompt: $("#negative-prompt").value,
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    generateButton.innerHTML = "<span>◌</span> Generating locally...";
    showToast("Generation started. Your local model is working.");
    await pollStatus(result.promptId);
    showToast("Your generation is ready.");
  } catch (error) {
    showToast(error.message || "Generation failed.", true);
  } finally {
    generateButton.innerHTML = '<span>✳</span> Generate video <span class="button-hint">LOCAL</span>';
    updateGenerateButton();
  }
});

updateGenerateButton();
