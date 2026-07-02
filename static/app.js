const form = document.querySelector("#linkForm");
const urlInput = document.querySelector("#listingUrl");
const grid = document.querySelector("#grid");
const message = document.querySelector("#message");
const countText = document.querySelector("#countText");
const selectedText = document.querySelector("#selectedText");
const downloadSelectedBtn = document.querySelector("#downloadSelectedBtn");
const downloadAllBtn = document.querySelector("#downloadAllBtn");
const selectAllBtn = document.querySelector("#selectAllBtn");
const clearBtn = document.querySelector("#clearBtn");
const sourceFallback = document.querySelector("#sourceFallback");
const sourceInput = document.querySelector("#sourceInput");
const sourceBtn = document.querySelector("#sourceBtn");

let images = [];
let selected = new Set();

function setStatus() {}

function showMessage(text) {
  message.hidden = !text;
  message.textContent = text || "";
}

function setFallbackVisible(isVisible) {
  sourceFallback.hidden = !isVisible;
}

function imageLabel(index) {
  return `Image ${String(index + 1).padStart(2, "0")}`;
}

function imageMeta(image) {
  const ext = (image.filename.split(".").pop() || "JPG").toUpperCase();
  return image.dimensions ? `${ext} • ${image.dimensions}` : `${ext} • loading`;
}

function updateActions() {
  const selectedCount = selected.size;
  selectedText.textContent = `${selectedCount} selected`;
  downloadSelectedBtn.disabled = selectedCount === 0;
  downloadAllBtn.disabled = images.length === 0;
  clearBtn.disabled = selectedCount === 0;
  selectAllBtn.disabled = images.length === 0;
}

function toggleImage(index, shouldSelect) {
  if (shouldSelect) {
    selected.add(index);
  } else {
    selected.delete(index);
  }
  renderSelectionState();
}

function renderSelectionState() {
  document.querySelectorAll(".image-card").forEach((card, index) => {
    const checked = selected.has(index);
    card.setAttribute("aria-selected", String(checked));
    const checkbox = card.querySelector("input[type='checkbox']");
    if (checkbox) checkbox.checked = checked;
  });
  updateActions();
}

function updateImageDimensions(index, dimensions) {
  if (!images[index] || images[index].dimensions === dimensions) return;
  images[index].dimensions = dimensions;
  const meta = document.querySelector(`[data-image-index="${index}"] .card-subtitle`);
  if (meta) meta.textContent = imageMeta(images[index]);
}

function renderImages(nextImages) {
  images = nextImages;
  selected = new Set();
  grid.innerHTML = "";

  if (!images.length) {
    countText.textContent = "0 images found";
    grid.innerHTML = `<div class="empty-state">Paste an Etsy URL and click Get Images.</div>`;
    updateActions();
    return;
  }

  countText.textContent = `${images.length} images found`;

  const fragment = document.createDocumentFragment();
  images.forEach((image, index) => {
    const card = document.createElement("article");
    card.className = "image-card";
    card.setAttribute("aria-selected", "false");

    const thumb = `<div class="thumb"><img src="${image.url}" alt="Etsy listing image ${index + 1}" loading="lazy" /></div>`;

    card.innerHTML = `
      <div class="card-check">
        <input type="checkbox" aria-label="Select ${imageLabel(index)}" />
      </div>
      ${thumb}
      <div class="card-meta">
        <div>
          <span class="card-title">${imageLabel(index)}</span>
          <span class="card-subtitle">${imageMeta(image)}</span>
        </div>
        <span class="card-line"></span>
      </div>
    `;
    card.dataset.imageIndex = String(index);

    card.addEventListener("click", (event) => {
      const checkbox = card.querySelector("input[type='checkbox']");
      if (event.target !== checkbox) {
        checkbox.checked = !checkbox.checked;
      }
      toggleImage(index, checkbox.checked);
    });

    card.querySelector("img").addEventListener("load", (event) => {
      const img = event.currentTarget;
      if (img.naturalWidth && img.naturalHeight) {
        updateImageDimensions(index, `${img.naturalWidth} × ${img.naturalHeight}`);
      }
    });

    fragment.append(card);
  });

  grid.append(fragment);
  updateActions();
}

async function fetchImages(url) {
  const response = await fetch(`/api/extract?url=${encodeURIComponent(url)}`);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || "Could not fetch Etsy images.");
    error.blocked = Boolean(data.blocked);
    throw error;
  }
  return data.images || [];
}

async function extractSource(source) {
  const response = await fetch("/api/extract-source", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source }),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Could not extract images from source.");
  }
  return data.images || [];
}

async function downloadZip(urls, filename) {
  const response = await fetch("/api/download-zip", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ urls }),
  });
  const data = await response.blob();
  if (!response.ok) {
    throw new Error("Download failed.");
  }

  const blobUrl = URL.createObjectURL(data);
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(blobUrl);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showMessage("");
  setStatus("FETCHING");
  form.querySelector("button").disabled = true;

  try {
    const nextImages = await fetchImages(urlInput.value.trim());
    setFallbackVisible(false);
    renderImages(nextImages);
    setStatus("READY");
  } catch (error) {
    renderImages([]);
    showMessage(error.message);
    setFallbackVisible(Boolean(error.blocked));
    setStatus("ERROR");
  } finally {
    form.querySelector("button").disabled = false;
  }
});

sourceBtn.addEventListener("click", async () => {
  showMessage("");
  setStatus("READING");
  sourceBtn.disabled = true;

  try {
    const nextImages = await extractSource(sourceInput.value);
    renderImages(nextImages);
    setStatus("READY");
  } catch (error) {
    renderImages([]);
    showMessage(error.message);
    setStatus("ERROR");
  } finally {
    sourceBtn.disabled = false;
  }
});

selectAllBtn.addEventListener("click", () => {
  selected = new Set(images.map((_, index) => index));
  renderSelectionState();
});

clearBtn.addEventListener("click", () => {
  selected.clear();
  renderSelectionState();
});

downloadSelectedBtn.addEventListener("click", async () => {
  const urls = [...selected].map((index) => images[index].url).filter(Boolean);
  if (!urls.length) return;
  showMessage("");
  try {
    await downloadZip(urls, "etsy-selected-images.zip");
  } catch (error) {
    showMessage(error.message);
  }
});

downloadAllBtn.addEventListener("click", async () => {
  const urls = images.map((image) => image.url).filter(Boolean);
  if (!urls.length) return;
  showMessage("");
  try {
    await downloadZip(urls, "etsy-all-images.zip");
  } catch (error) {
    showMessage(error.message);
  }
});

renderImages([]);
