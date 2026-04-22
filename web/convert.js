const form = document.getElementById("convert-form");
const statusEl = document.getElementById("status");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  statusEl.textContent = "Uploading and converting...";
  statusEl.className = "status";

  const formData = new FormData(form);
  const file = formData.get("video");
  if (!(file instanceof File) || !file.name.toLowerCase().endsWith(".mov")) {
    statusEl.textContent = "Please choose a .MOV file.";
    statusEl.className = "status err";
    return;
  }

  try {
    const response = await fetch("/convert-mov", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const body = await response.json();
        detail = body.detail || detail;
      } catch (_ignored) {
        // No-op when error body is not JSON.
      }
      statusEl.textContent = `Conversion failed: ${detail}`;
      statusEl.className = "status err";
      return;
    }

    const blob = await response.blob();
    const downloadUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const basename = file.name.replace(/\.mov$/i, "");
    a.href = downloadUrl;
    a.download = `${basename}.mp4`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(downloadUrl);

    statusEl.textContent = "Conversion complete. Download started.";
    statusEl.className = "status ok";
  } catch (err) {
    statusEl.textContent = `Conversion failed: ${err}`;
    statusEl.className = "status err";
  }
});
