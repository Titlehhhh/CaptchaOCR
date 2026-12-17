import { decodeLogits } from './decode.js';
import { MODELS, getModel, loadModel } from './model.js';
import { IMG_H, MAX_W, computeBox, cropGeometry, prepareTensor } from './preprocess.js';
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
  selectId: 0,
  modelId: MODELS[0].id,
  modelReady: false,
  loading: false,
  recognizing: false,
  loadController: null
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

function isBusy() {
  return state.loading || state.recognizing;
}

function selectImage(img, roi, label, activeButton) {
  if (isBusy()) return;
  state.img = img;
  state.roi = roi;
  state.box = computeBox(img, roi);
  state.requestId += 1;
  clearResult();
  showError('');
  showPreview(img, state.box);
  const geom = cropGeometry(img, state.box);
  dom.cropInfo.textContent = `${label}: crop [${geom.sx}, ${geom.sy}, ${geom.sw}, ${geom.sh}] → ${geom.outW}×${IMG_H}, padded to ${MAX_W}`;
  updateSampleSelection(activeButton || null);
  setHasImage(true);
  if (state.modelReady) setStatus('Image ready. Press Recognize.', true);
}

async function recognize() {
  if (!state.session || !state.img || !state.modelReady || isBusy()) return;
  const requestId = ++state.requestId;
  const session = state.session;
  const chars = state.chars;
  const img = state.img;
  const box = state.box;
  state.recognizing = true;
  setBusy(state.loading, state.recognizing);
  showError('');
  setStatus('Recognizing…');
  try {
    const t0 = performance.now();
    const prep = prepareTensor(img, box);
    const prepMs = performance.now() - t0;
    const feeds = {};
    feeds[session.inputNames[0]] = new ort.Tensor('float32', prep.tensor, [1, 3, IMG_H, MAX_W]);
    const t1 = performance.now();
    const results = await session.run(feeds);
    const inferMs = performance.now() - t1;
    if (requestId !== state.requestId || !state.modelReady || state.session !== session) return;
    const out = results[session.outputNames[0]];
    const decoded = decodeLogits(out.data, out.dims[1], out.dims[2], chars);
    renderResult(decoded, {
      timing: `prepare ${prepMs.toFixed(0)} ms + infer ${inferMs.toFixed(0)} ms`,
      box: `[${box.x}, ${box.y}, ${box.w}, ${box.h}] → ${prep.outW}×${IMG_H}, padded to ${MAX_W}`
    });
    setStatus(`Done in ${(inferMs + prepMs).toFixed(0)} ms.`, true);
  } catch (e) {
    if (requestId === state.requestId && state.modelReady && state.session === session) {
      showError('Recognition failed: ' + (e && e.message ? e.message : e));
      setStatus('Recognition failed.');
    }
  } finally {
    state.recognizing = false;
    setBusy(state.loading, state.recognizing);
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
      if (isBusy()) return;
      dom.file.value = '';
      const selectId = ++state.selectId;
      loadImageFromUrl(s.src, s.roi)
        .then((x) => {
          if (selectId !== state.selectId || isBusy()) return;
          selectImage(x.img, x.roi, s.name, b);
        })
        .catch((e) => {
          if (selectId === state.selectId) showError(String(e.message || e));
        });
    });
    dom.samples.appendChild(b);
  });
}

function loadFile(file, label) {
  if (!file || isBusy()) return;
  const selectId = ++state.selectId;
  const reader = new FileReader();
  reader.onload = (ev) => {
    if (selectId !== state.selectId || isBusy()) return;
    loadImageFromUrl(ev.target.result, null)
      .then((x) => {
        if (selectId !== state.selectId || isBusy()) return;
        selectImage(x.img, null, label || file.name || 'Pasted image', null);
      })
      .catch((e) => {
        if (selectId === state.selectId) showError(String(e.message || e));
      });
  };
  reader.onerror = () => {
    if (selectId === state.selectId) showError('Could not read the image file.');
  };
  reader.readAsDataURL(file);
}

function pastedImage(data) {
  if (!data) return null;
  if (data.items) {
    for (const item of Array.from(data.items)) {
      if (item.kind === 'file' && item.type && item.type.startsWith('image/')) {
        const f = item.getAsFile();
        if (f) return f;
      }
    }
  }
  if (data.files) {
    for (const f of Array.from(data.files)) {
      if (f.type && f.type.startsWith('image/')) return f;
    }
  }
  return null;
}

function wireEvents() {
  dom.file.addEventListener('change', () => {
    const f = dom.file.files && dom.file.files[0];
    if (!f) return;
    dom.file.value = '';
    loadFile(f, f.name);
  });
  document.addEventListener('paste', (e) => {
    const file = pastedImage(e.clipboardData);
    if (!file) return;
    e.preventDefault();
    if (isBusy()) return;
    dom.file.value = '';
    loadFile(file, 'Pasted image');
  });
  dom.recognize.addEventListener('click', recognize);
  dom.loadModel.addEventListener('click', () => initModel(dom.modelSelect.value));
  dom.modelSelect.addEventListener('change', () => initModel(dom.modelSelect.value));
}

async function releaseSession() {
  const oldSession = state.session;
  state.session = null;
  state.chars = null;
  state.modelReady = false;
  dom.recognize.dataset.ready = 'false';
  if (oldSession && oldSession.release) {
    try {
      await oldSession.release();
    } catch (e) {
      // Ignore a session that is already released.
    }
  }
}

async function initModel(modelId) {
  const model = getModel(modelId || dom.modelSelect.value);
  if (state.loadController) state.loadController.abort();
  const loadId = ++state.modelLoadId;
  const controller = new AbortController();
  state.loadController = controller;
  state.modelId = model.id;
  state.requestId += 1;
  state.loading = true;
  dom.modelSelect.value = model.id;
  showModelChoice(model);
  showError('');
  setBusy(state.loading, state.recognizing);
  await releaseSession();
  if (loadId !== state.modelLoadId) return;
  resetProgress();
  setProgress(0, model.bytes);
  setLoadButton('loading');
  setBusy(state.loading, state.recognizing);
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
    }, controller.signal);
    if (loadId !== state.modelLoadId || controller.signal.aborted) {
      if (loaded.session && loaded.session.release) {
        try {
          await loaded.session.release();
        } catch (e) {
          // Ignore a session that is already released.
        }
      }
      return;
    }
    state.session = loaded.session;
    state.chars = loaded.chars;
    state.modelReady = true;
    state.loading = false;
    state.loadController = null;
    dom.progressFill.style.width = '100%';
    dom.progress.setAttribute('aria-valuenow', '100');
    finishProgress();
    setLoadButton('ready');
    setModelLoaded(true);
    dom.recognize.dataset.hasImage = state.img ? 'true' : 'false';
    setBusy(state.loading, state.recognizing);
    setStatus(state.img ? 'Model ready. Press Recognize.' : 'Model ready. Pick an image or a sample.', true);
  } catch (e) {
    if (loadId !== state.modelLoadId || controller.signal.aborted) return;
    state.modelReady = false;
    state.session = null;
    state.loading = false;
    state.loadController = null;
    dom.recognize.dataset.ready = 'false';
    setLoadButton('idle');
    showError('Could not load the model: ' + (e && e.message ? e.message : e));
    setStatus('Model failed to load. Press Load model to retry.');
    setBusy(state.loading, state.recognizing);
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
  setBusy(false, false);
  setStatus(idleStatus(model));
  const first = SAMPLES[1];
  const selectId = ++state.selectId;
  loadImageFromUrl(first.src, first.roi)
    .then((x) => {
      if (selectId !== state.selectId || isBusy()) return;
      selectImage(x.img, x.roi, first.name, dom.samples.querySelector('button:nth-child(2)'));
    })
    .catch((e) => showError(String(e.message || e)));
}

init();
