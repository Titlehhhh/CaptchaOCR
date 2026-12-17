import { decodeLogits } from './decode.js';
import { MODELS, getModel, loadModel } from './model.js';
import { IMG_H, MAX_W, computeBox, prepareTensor } from './preprocess.js';
import { SAMPLES } from './samples.js';
import {
  clearResult, dom, finishProgress, renderResult, setBusy, setHasImage,
  setLoadButton, setModelLoaded, setProgress, setStatus, showError, showPreview
} from './ui.js';

const state = {
  session: null,
  chars: null,
  img: null,
  roi: null,
  box: null,
  requestId: 0,
  modelLoadId: 0,
  modelId: MODELS[0].id,
  modelReady: false,
  busy: false
};

function idleStatus(model) {
  const mb = (model.bytes / 1048576).toFixed(1);
  return `Model is not loaded yet. Press Load model to download it from Hugging Face (${mb} MB).`;
}

function showModelChoice(model) {
  dom.modelName.textContent = model.label;
  dom.modelMeta.textContent = model.meta;
}

function resetProgress() {
  dom.progress.classList.remove('is-done');
  dom.progressFill.style.width = '0%';
  dom.progress.setAttribute('aria-valuenow', '0');
}

function populateModels() {
  dom.modelSelect.innerHTML = '';
  MODELS.forEach((m) => {
    const o = document.createElement('option');
    o.value = m.id;
    o.textContent = m.label;
    dom.modelSelect.appendChild(o);
  });
  dom.modelSelect.value = state.modelId;
}

function loadImageFromUrl(url, roi) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve({ img, roi });
    img.onerror = () => reject(new Error('Could not load image: ' + url));
    img.src = url;
  });
}

function updateSampleSelection(activeButton) {
  dom.samples.querySelectorAll('button').forEach((b) => {
    b.setAttribute('aria-pressed', b === activeButton ? 'true' : 'false');
  });
}

function selectImage(img, roi, label, activeButton) {
  state.img = img;
  state.roi = roi;
  state.box = computeBox(img, roi);
  state.requestId += 1;
  state.busy = false;
  clearResult();
  showError('');
  showPreview(img, state.box);
  dom.cropInfo.textContent = `${label}: crop [${state.box.x}, ${state.box.y}, ${state.box.w}, ${state.box.h}] → 320×48`;
  if (activeButton) updateSampleSelection(activeButton);
  setHasImage(true);
  if (state.modelReady) setStatus('Image ready. Press Recognize.', true);
}

async function recognize() {
  if (!state.session || !state.img || state.busy) return;
  const requestId = ++state.requestId;
  state.busy = true;
  setBusy(true);
  showError('');
  setStatus('Recognizing…');
  try {
    const t0 = performance.now();
    const prep = prepareTensor(state.img, state.box);
    const prepMs = performance.now() - t0;
    const feeds = {};
    feeds[state.session.inputNames[0]] = new ort.Tensor('float32', prep.tensor, [1, 3, IMG_H, MAX_W]);
    const t1 = performance.now();
    const results = await state.session.run(feeds);
    const inferMs = performance.now() - t1;
    if (requestId !== state.requestId) return;
    const out = results[state.session.outputNames[0]];
    const decoded = decodeLogits(out.data, out.dims[1], out.dims[2], state.chars);
    renderResult(decoded, {
      timing: `prepare ${prepMs.toFixed(0)} ms + infer ${inferMs.toFixed(0)} ms`,
      box: `[${state.box.x}, ${state.box.y}, ${state.box.w}, ${state.box.h}] → ${prep.outW}×${IMG_H}, padded to ${MAX_W}`
    });
    setStatus(`Done in ${(inferMs + prepMs).toFixed(0)} ms.`, true);
  } catch (e) {
    if (requestId === state.requestId) {
      showError('Recognition failed: ' + (e && e.message ? e.message : e));
      setStatus('Recognition failed.');
    }
  } finally {
    if (requestId === state.requestId) {
      state.busy = false;
      setBusy(false);
    }
  }
}

function buildSamples() {
  SAMPLES.forEach((s) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('aria-pressed', 'false');
    b.setAttribute('aria-label', 'Sample ' + s.name);
    const im = document.createElement('img');
    im.src = s.src;
    im.alt = '';
    const span = document.createElement('span');
    span.textContent = s.name;
    b.appendChild(im);
    b.appendChild(span);
    b.addEventListener('click', () => {
      if (state.busy) return;
      loadImageFromUrl(s.src, s.roi)
        .then((x) => selectImage(x.img, x.roi, s.name, b))
        .catch((e) => showError(String(e.message || e)));
    });
    dom.samples.appendChild(b);
  });
}

function wireEvents() {
  dom.file.addEventListener('change', () => {
    const f = dom.file.files && dom.file.files[0];
    if (!f || state.busy) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      loadImageFromUrl(ev.target.result, null)
        .then((x) => selectImage(x.img, null, f.name, null))
        .catch((e) => showError(String(e.message || e)));
    };
    reader.readAsDataURL(f);
  });
  dom.recognize.addEventListener('click', recognize);
  dom.loadModel.addEventListener('click', () => initModel(dom.modelSelect.value));
  dom.modelSelect.addEventListener('change', () => initModel(dom.modelSelect.value));
}

function releaseSession() {
  if (state.session) {
    const oldSession = state.session;
    state.session = null;
    try {
      if (oldSession.release) oldSession.release();
    } catch (e) {
      // Ignore a session that is already released.
    }
  }
  state.modelReady = false;
  state.chars = null;
  dom.recognize.dataset.ready = 'false';
}

async function initModel(modelId) {
  const model = getModel(modelId || dom.modelSelect.value);
  const loadId = ++state.modelLoadId;
  state.modelId = model.id;
  dom.modelSelect.value = model.id;
  showModelChoice(model);
  showError('');
  releaseSession();
  resetProgress();
  setProgress(0, model.bytes);
  setLoadButton('loading');
  setBusy(true);
  try {
    const loaded = await loadModel(model.id, (loadedBytes, total, fromCache) => {
      if (loadId !== state.modelLoadId) return;
      setProgress(loadedBytes, total, fromCache);
    }, (stage) => {
      if (loadId !== state.modelLoadId) return;
      if (stage === 'character list') setStatus('Loading character list…');
      else if (stage === 'character list cached') setStatus('Character list loaded from cache.');
      else if (stage === 'weights cached') setStatus('Loading model weights from cache…');
      else setStatus('Downloading model weights from Hugging Face…');
    });
    if (loadId !== state.modelLoadId) {
      if (loaded.session && loaded.session.release) loaded.session.release();
      return;
    }
    state.session = loaded.session;
    state.chars = loaded.chars;
    state.modelReady = true;
    state.busy = false;
    dom.progressFill.style.width = '100%';
    dom.progress.setAttribute('aria-valuenow', '100');
    finishProgress();
    setLoadButton('ready');
    setModelLoaded(true);
    dom.recognize.dataset.hasImage = state.img ? 'true' : 'false';
    setStatus(state.img ? 'Model ready. Press Recognize.' : 'Model ready. Pick an image or a sample.', true);
  } catch (e) {
    if (loadId !== state.modelLoadId) return;
    state.modelReady = false;
    state.session = null;
    dom.recognize.dataset.ready = 'false';
    setLoadButton('idle');
    showError('Could not load the model: ' + (e && e.message ? e.message : e));
    setStatus('Model failed to load. Press Load model to retry.');
    setBusy(false);
  }
}

function init() {
  populateModels();
  buildSamples();
  wireEvents();
  const model = getModel(state.modelId);
  showModelChoice(model);
  resetProgress();
  setLoadButton('idle');
  dom.recognize.dataset.ready = 'false';
  dom.recognize.disabled = true;
  setStatus(idleStatus(model));
  const first = SAMPLES[1];
  loadImageFromUrl(first.src, first.roi)
    .then((x) => selectImage(x.img, x.roi, first.name, dom.samples.querySelector('button:nth-child(2)')))
    .catch((e) => showError(String(e.message || e)));
}

init();
