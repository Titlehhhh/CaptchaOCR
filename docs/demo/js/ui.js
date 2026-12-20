const el = (id) => document.getElementById(id);

export const dom = {
  status: el('status'),
  progress: el('progress'),
  progressFill: el('progressFill'),
  loadModel: el('loadModel'),
  modelMeta: el('modelMeta'),
  modelSelect: el('modelSelect'),
  modelError: el('modelError'),
  panel: el('panel'),
  preview: el('preview'),
  cropInfo: el('cropInfo'),
  file: el('file'),
  pasteBtn: el('pasteBtn'),
  samples: el('samples'),
  recognize: el('recognize'),
  error: el('error'),
  resultCol: el('resultCol'),
  answer: el('answer'),
  copyAnswer: el('copyAnswer'),
  expected: el('expected'),
  perchar: el('perchar'),
  percharLabel: el('percharLabel'),
  timing: el('timing'),
  boxInfo: el('boxInfo')
};

let lastMilestone = -1;
let copyTimer = 0;

export function setStatus(text, ready) {
  dom.status.textContent = text;
  dom.status.classList.toggle('is-ready', !!ready);
}

export function setProgress(loaded, total, fromCache) {
  if (fromCache) {
    dom.progressFill.style.width = '100%';
    dom.progress.setAttribute('aria-valuenow', '100');
    dom.progress.setAttribute('aria-valuetext', '100%');
    dom.status.textContent = `Loaded model from cache (${(loaded / 1048576).toFixed(1)} MB)`;
    lastMilestone = 100;
    return;
  }
  const pct = total > 0 ? Math.max(0, Math.min(100, Math.round((loaded / total) * 100))) : 0;
  dom.progressFill.style.width = pct + '%';
  dom.progress.setAttribute('aria-valuenow', String(pct));
  dom.progress.setAttribute('aria-valuetext', pct + '%');
  // Announce milestones instead of every chunk to avoid spamming live regions.
  const milestone = Math.floor(pct / 10) * 10;
  if (milestone !== lastMilestone || pct === 100) {
    lastMilestone = milestone;
    if (total > 0) {
      dom.status.textContent = `Downloading model ${milestone}% (${(loaded / 1048576).toFixed(1)} of ${(total / 1048576).toFixed(1)} MB)`;
    } else {
      dom.status.textContent = `Downloading model (${(loaded / 1048576).toFixed(1)} MB)`;
    }
  }
}

export function setLoadButton(state) {
  dom.loadModel.hidden = state === 'ready';
  dom.loadModel.disabled = state === 'loading';
  dom.loadModel.textContent = state === 'loading' ? 'Loading model…' : 'Load model';
  if (state === 'idle') dom.progress.classList.add('is-idle');
  else dom.progress.classList.remove('is-idle');
}

export function finishProgress() {
  dom.progress.classList.remove('is-idle');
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
  dom.recognize.textContent = recognizing ? 'Recognising…' : 'Recognise';
  dom.recognize.setAttribute('aria-busy', recognizing ? 'true' : 'false');
  dom.file.disabled = busy;
  dom.modelSelect.disabled = busy;
  if (dom.pasteBtn) dom.pasteBtn.disabled = busy;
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

export function showModelError(message) {
  dom.modelError.textContent = message || '';
  dom.modelError.hidden = !message;
}

export function setExpected(text, matched) {
  if (!text) {
    dom.expected.hidden = true;
    dom.expected.textContent = '';
    dom.expected.className = 'expected';
    return;
  }
  dom.expected.hidden = false;
  let suffix = '';
  if (matched === true) suffix = ' · matches';
  else if (matched === false) suffix = ' · does not match';
  dom.expected.textContent = `Expected: ${text}${suffix}`;
  dom.expected.className = 'expected' + (matched === true ? ' is-match' : matched === false ? ' is-miss' : '');
}

export function scrollToResult() {
  if (window.matchMedia('(max-width: 760px)').matches) {
    dom.resultCol.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
      block: 'start'
    });
  }
}

export function revealRecognize() {
  if (window.matchMedia('(max-width: 760px)').matches) {
    dom.recognize.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
      block: 'center'
    });
  }
}

export function clearResult() {
  dom.answer.textContent = 'Choose an image or sample, then press Recognise';
  dom.answer.classList.add('is-empty');
  dom.copyAnswer.hidden = true;
  dom.copyAnswer.textContent = 'Copy';
  dom.perchar.innerHTML = '';
  dom.percharLabel.hidden = true;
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
  dom.answer.classList.toggle('is-empty', !decoded.text);
  dom.copyAnswer.hidden = !decoded.text;
  dom.copyAnswer.textContent = 'Copy';
  dom.perchar.innerHTML = '';
  dom.percharLabel.hidden = decoded.chars.length === 0;
  decoded.chars.forEach((ch, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.textContent = ch;
    const pct = (decoded.probs[i] * 100).toFixed(1);
    chip.setAttribute('aria-label', `${ch}: confidence ${pct}%`);
    const p = document.createElement('span');
    p.textContent = pct + '%';
    chip.appendChild(p);
    dom.perchar.appendChild(chip);
  });
  dom.timing.textContent = stats.timing;
  dom.boxInfo.textContent = stats.box;
}

function fallbackCopy(text) {
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  document.body.removeChild(area);
  return ok;
}

if (dom.copyAnswer) {
  dom.copyAnswer.addEventListener('click', async () => {
    const text = dom.answer.classList.contains('is-empty') ? '' : dom.answer.textContent;
    if (!text) return;
    let ok = false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        ok = true;
      }
    } catch (e) {
      ok = false;
    }
    if (!ok) ok = fallbackCopy(text);
    dom.copyAnswer.textContent = ok ? 'Copied' : 'Copy failed';
    clearTimeout(copyTimer);
    copyTimer = setTimeout(() => { dom.copyAnswer.textContent = 'Copy'; }, 1500);
  });
}
