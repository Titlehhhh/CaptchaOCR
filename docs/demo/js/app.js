import { decodeLogits } from './decode.js';
import { MODELS, getModel, loadModel } from './model.js';
import { IMG_H, MAX_W, computeBox, cropGeometry, prepareTensor } from './preprocess.js';
import { SAMPLES } from './samples.js';
import {
  clearResult, dom, finishProgress, renderResult, revealRecognize, scrollToResult,
  setBusy, setExpected, setHasImage, setLoadButton, setModelLoaded, setProgress,
  setStatus, showError, showModelError, showPreview
} from './ui.js';

const state = {
  session: null,
  chars: null,
  img: null,
  roi: null,
  box: null,
  expectedText: null,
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
  return `Model is not loaded yet. Press Load model to download it once from Hugging Face (${mb} MB); later visits use the browser cache.`;
}

function showModelChoice(model) {
  dom.modelMeta.textContent = model.meta;
}

function resetProgress() {
  dom.progress.classList.remove('is-done');
  dom.progressFill.style.width = '0%';
  dom.progress.setAttribute('aria-valuenow', '0');
  dom.progress.setAttribute('aria-valuetext', '0%');
}

function populateModels() {
  dom.modelSelect.innerHTML = '';
  MODELS.forEach((m) => {
    const o = document.createElement('option');
    o.value = m.id;
    const tradeoff = m.id === 'medium' ? 'best accuracy' : 'faster, weaker on Cyrillic';
    o.textContent = `${m.label} — ${tradeoff}`;
    dom.modelSelect.appendChild(o);
  });
  dom.modelSelect.value = state.modelId;
}

function loadImageFromUrl(url, roi) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve({ img, roi });
    img.onerror = () => reject(new Error('Could not load this image. Choose a PNG or JPG file.'));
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

function selectImage(img, roi, label, activeButton, expectedText) {
  if (isBusy()) return;
  state.img = img;
  state.roi = roi;
  state.box = computeBox(img, roi);
  state.expectedText = expectedText || null;
  state.requestId += 1;
  clearResult();
  showError('');
  showPreview(img, state.box);
  dom.cropInfo.textContent = `${label} · ${roi ? 'reading the marked line' : 'reading the whole frame'}`;
  setExpected(state.expectedText);
  updateSampleSelection(activeButton || null);
  setHasImage(true);
  if (state.modelReady) {
    setStatus('Image ready. Recognising…');
    recognize();
  }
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
  setStatus('Recognising…');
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
    const matched = state.expectedText ? decoded.text === state.expectedText : undefined;
    setExpected(state.expectedText, matched);
    setStatus(`Done in ${(inferMs + prepMs).toFixed(0)} ms.`, true);
    scrollToResult();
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
    const expectedLabel = s.expected ? `, expected ${s.expected}` : '';
    b.setAttribute('aria-label', 'Sample ' + s.name + expectedLabel);
    if (s.expected) b.title = `Expected: ${s.expected}`;
    const im = document.createElement('img');
    im.src = s.src;
    im.alt = '';
    const span = document.createElement('span');
    span.textContent = s.name;
    b.appendChild(im);
    b.appendChild(span);
    b.addEventListener('click', () => {
      if (isBusy() || state.loading) return;
      dom.file.value = '';
      const selectId = ++state.selectId;
      loadImageFromUrl(s.src, s.roi)
        .then((x) => {
          if (selectId !== state.selectId || isBusy()) return;
          selectImage(x.img, x.roi, s.name, b, s.expected);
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
        selectImage(x.img, null, label || file.name || 'Pasted image', null, null);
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

async function pasteFromClipboard() {
  if (isBusy()) return;
  try {
    if (!navigator.clipboard || !navigator.clipboard.read) {
      throw new Error('unsupported');
    }
    const items = await navigator.clipboard.read();
    for (const item of items) {
      const type = item.types.find((t) => t.startsWith('image/'));
      if (!type) continue;
      const blob = await item.getType(type);
      loadFile(new File([blob], 'Pasted image', { type }), 'Pasted image');
      return;
    }
    showError('No image found in the clipboard.');
  } catch (e) {
    showError('Could not read the clipboard. Press Ctrl+V or choose an image file instead.');
  }
}

function wireEvents() {
  dom.file.addEventListener('change', () => {
    const f = dom.file.files && dom.file.files[0];
    if (!f) return;
    dom.file.value = '';
    loadFile(f, f.name);
  });
  if (dom.pasteBtn) {
    if (navigator.clipboard && navigator.clipboard.read) dom.pasteBtn.hidden = false;
    dom.pasteBtn.addEventListener('click', pasteFromClipboard);
  }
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
  dom.modelSelect.addEventListener('change', () => changeModel(dom.modelSelect.value));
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

async function changeModel(modelId) {
  if (isBusy()) return;
  const model = getModel(modelId);
  if (model.id === state.modelId && (state.modelReady || !state.session)) return;
  state.modelId = model.id;
  state.requestId += 1;
  showModelChoice(model);
  showModelError('');
  showError('');
  await releaseSession();
  state.loadController = null;
  resetProgress();
  dom.progress.classList.remove('is-done');
  dom.progress.classList.add('is-idle');
  setLoadButton('idle');
  dom.modelSelect.value = model.id;
  setModelLoaded(false);
  setBusy(false, state.recognizing);
  setStatus(idleStatus(model));
  clearResult();
  setExpected(null);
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
  showModelError('');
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
      else if (stage === 'session') setStatus('Starting model…');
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
    dom.progress.setAttribute('aria-valuetext', '100%');
    finishProgress();
    setLoadButton('ready');
    setModelLoaded(true);
    dom.recognize.dataset.hasImage = state.img ? 'true' : 'false';
    setBusy(state.loading, state.recognizing);
    if (state.img) {
      setStatus('Model ready. Recognising the selected image…', true);
      recognize();
    } else {
      setStatus('Model ready. Pick an image or a sample.', true);
      revealRecognize();
    }
  } catch (e) {
    if (loadId !== state.modelLoadId || controller.signal.aborted) return;
    state.modelReady = false;
    state.session = null;
    state.loading = false;
    state.loadController = null;
    dom.recognize.dataset.ready = 'false';
    setLoadButton('idle');
    showModelError('Could not load the model: ' + (e && e.message ? e.message : e));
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
  const first = SAMPLES.find((s) => s.name === 'Limbo/digits') || SAMPLES[0];
  const firstIndex = SAMPLES.indexOf(first);
  const selectId = ++state.selectId;
  loadImageFromUrl(first.src, first.roi)
    .then((x) => {
      if (selectId !== state.selectId || isBusy()) return;
      selectImage(x.img, x.roi, first.name, dom.samples.querySelectorAll('button')[firstIndex], first.expected);
    })
    .catch((e) => showError(String(e.message || e)));
}

init();
