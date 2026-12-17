const el = (id) => document.getElementById(id);

export const dom = {
  status: el('status'),
  progress: el('progress'),
  progressFill: el('progressFill'),
  loadModel: el('loadModel'),
  modelName: el('modelName'),
  modelMeta: el('modelMeta'),
  modelSelect: el('modelSelect'),
  panel: el('panel'),
  preview: el('preview'),
  cropInfo: el('cropInfo'),
  file: el('file'),
  samples: el('samples'),
  recognize: el('recognize'),
  error: el('error'),
  answer: el('answer'),
  perchar: el('perchar'),
  timing: el('timing'),
  boxInfo: el('boxInfo')
};

export function setStatus(text, ready) {
  dom.status.textContent = text;
  dom.status.classList.toggle('is-ready', !!ready);
}

export function setProgress(loaded, total, fromCache) {
  if (fromCache) {
    dom.progressFill.style.width = '100%';
    dom.progress.setAttribute('aria-valuenow', '100');
    dom.status.textContent = `Loaded model from cache (${(loaded / 1048576).toFixed(1)} MB)`;
    return;
  }
  const pct = total > 0 ? Math.max(0, Math.min(100, Math.round((loaded / total) * 100))) : 0;
  dom.progressFill.style.width = pct + '%';
  dom.progress.setAttribute('aria-valuenow', String(pct));
  if (total > 0) {
    dom.status.textContent = `Downloading model ${pct}% (${(loaded / 1048576).toFixed(1)} of ${(total / 1048576).toFixed(1)} MB)`;
  } else {
    dom.status.textContent = `Downloading model ${(loaded / 1048576).toFixed(1)} MB`;
  }
}

export function setLoadButton(state) {
  dom.loadModel.hidden = state === 'ready';
  dom.loadModel.disabled = state === 'loading';
  dom.loadModel.textContent = state === 'loading' ? 'Loading model…' : 'Load model';
}

export function finishProgress() {
  dom.progress.classList.add('is-done');
}

function refreshControls() {
  const ready = dom.recognize.dataset.ready === 'true';
  const hasImage = dom.recognize.dataset.hasImage === 'true';
  const loading = dom.panel.dataset.loading === 'true';
  const recognizing = dom.panel.dataset.recognizing === 'true';
  const busy = loading || recognizing;
  dom.panel.setAttribute('aria-busy', busy ? 'true' : 'false');
  dom.recognize.disabled = busy || !ready || !hasImage;
  dom.file.disabled = busy;
  dom.modelSelect.disabled = recognizing;
  Array.from(dom.samples.querySelectorAll('button')).forEach((b) => { b.disabled = busy; });
}

export function setBusy(loading, recognizing) {
  dom.panel.dataset.loading = loading ? 'true' : 'false';
  dom.panel.dataset.recognizing = recognizing ? 'true' : 'false';
  refreshControls();
}

export function setModelLoaded(loaded) {
  dom.recognize.dataset.ready = loaded ? 'true' : 'false';
  refreshControls();
}

export function setHasImage(hasImage) {
  dom.recognize.dataset.hasImage = hasImage ? 'true' : 'false';
  refreshControls();
}

export function showError(message) {
  dom.error.textContent = message || '';
  dom.error.hidden = !message;
}

export function clearResult() {
  dom.answer.textContent = 'No text yet';
  dom.perchar.innerHTML = '';
  dom.timing.textContent = '-';
  dom.boxInfo.textContent = '-';
}

export function showPreview(img, box) {
  const ctx = dom.preview.getContext('2d');
  const scale = Math.min(320 / img.width, 200 / img.height);
  const w = Math.max(1, Math.round(img.width * scale));
  const h = Math.max(1, Math.round(img.height * scale));
  const ox = Math.round((320 - w) / 2);
  const oy = Math.round((200 - h) / 2);
  dom.preview.width = 320;
  dom.preview.height = 200;
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, 320, 200);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(img, ox, oy, w, h);
  const rx = ox + Math.round(box.x * scale);
  const ry = oy + Math.round(box.y * scale);
  const rw = Math.max(1, Math.round(box.w * scale));
  const rh = Math.max(1, Math.round(box.h * scale));
  ctx.strokeStyle = '#b8451f';
  ctx.lineWidth = 2;
  ctx.strokeRect(rx + 0.5, ry + 0.5, rw, rh);
}

export function renderResult(decoded, stats) {
  dom.answer.textContent = decoded.text || '(empty)';
  dom.perchar.innerHTML = '';
  decoded.chars.forEach((ch, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.textContent = ch;
    chip.setAttribute('aria-label', `${ch}: confidence ${decoded.probs[i].toFixed(3)}`);
    const p = document.createElement('span');
    p.textContent = decoded.probs[i].toFixed(3);
    chip.appendChild(p);
    dom.perchar.appendChild(chip);
  });
  dom.timing.textContent = stats.timing;
  dom.boxInfo.textContent = stats.box;
}
