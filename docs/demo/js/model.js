export const MODELS = [
  {
    id: 'medium',
    label: 'PP-OCRv6 medium',
    meta: '18,762 classes - 19.1M params - 36.6 MB',
    url: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium_onnx/resolve/957b4a3782a85ea760a09c78b8b1224bdcebb738/model_fp16.onnx',
    charsUrl: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium_onnx/resolve/957b4a3782a85ea760a09c78b8b1224bdcebb738/character_list.txt',
    bytes: 38392301,
    classes: 18762
  },
  {
    id: 'small',
    label: 'PP-OCRv6 small',
    meta: '18,762 classes - 5.3M params - 10.2 MB',
    url: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small_onnx/resolve/02d2d0e9dd104201b01882c5a94f4ef12ddede57/model_fp16.onnx',
    charsUrl: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small_onnx/resolve/02d2d0e9dd104201b01882c5a94f4ef12ddede57/character_list.txt',
    bytes: 10682282,
    classes: 18762
  }
];

export function getModel(id) {
  return MODELS.find((m) => m.id === id) || MODELS[0];
}

const ORT_VERSION = '1.31.1';
const ORT_BASE = `https://cdn.jsdelivr.net/npm/onnxruntime-web@${ORT_VERSION}/dist/`;
// Cache entries are keyed by pinned URL. Bump this when the cache format or the
// validation rules change (document the bump in docs/DEVELOPMENT.md).
const CACHE_NAME = 'captchaocr-demo-models-v4';

function abortError() {
  const error = new Error('Aborted');
  error.name = 'AbortError';
  return error;
}

function throwIfAborted(signal) {
  if (signal && signal.aborted) throw abortError();
}

async function openCache() {
  if (typeof caches === 'undefined' || !caches.open) return null;
  try {
    return await caches.open(CACHE_NAME);
  } catch (e) {
    return null;
  }
}

async function cacheMatch(cache, url) {
  if (!cache) return null;
  try {
    return await cache.match(url);
  } catch (e) {
    return null;
  }
}

async function cacheDelete(cache, url) {
  if (!cache) return;
  try {
    await cache.delete(url);
  } catch (e) {
    // Ignore a cache that cannot be edited.
  }
}

async function cachePut(cache, url, buffer, signal) {
  if (!cache || (signal && signal.aborted)) return;
  try {
    // Response copies the ArrayBuffer into the body stream, so the caller's bytes
    // stay usable without an extra multi-megabyte slice.
    await cache.put(url, new Response(buffer, {
      headers: { 'Content-Type': 'application/octet-stream' }
    }));
  } catch (e) {
    // Quota or storage errors must not break a successful download.
  }
}

function decodeChars(buffer) {
  const chars = new TextDecoder().decode(new Uint8Array(buffer)).split(/\r?\n/);
  while (chars.length && chars[chars.length - 1] === '') chars.pop();
  return chars;
}

function validChars(chars, model) {
  return chars.length === model.classes && chars.every((ch) => ch.length > 0);
}

function validateChars(model) {
  return (buffer) => {
    try {
      return validChars(decodeChars(buffer), model);
    } catch (e) {
      return false;
    }
  };
}

function validateWeights(model) {
  return (buffer) => buffer.byteLength === model.bytes;
}

async function fetchBytes(url, onProgress, cache, signal, validate) {
  throwIfAborted(signal);
  const cached = await cacheMatch(cache, url);
  if (cached) {
    let buffer = null;
    try {
      buffer = await cached.arrayBuffer();
    } catch (e) {
      buffer = null;
    }
    if (buffer && buffer.byteLength > 0 && (!validate || validate(buffer))) {
      if (onProgress) onProgress(buffer.byteLength, buffer.byteLength, true);
      return { buffer, cached: true };
    }
    await cacheDelete(cache, url);
  }

  throwIfAborted(signal);
  const resp = await fetch(url, signal ? { signal } : undefined);
  if (!resp.ok) throw new Error(`${url}: HTTP ${resp.status}`);
  const total = Number(resp.headers.get('content-length')) || 0;
  let buffer;
  if (!resp.body || !resp.body.getReader) {
    buffer = await resp.arrayBuffer();
    if (onProgress) onProgress(buffer.byteLength, total, false);
  } else {
    const reader = resp.body.getReader();
    const chunks = [];
    let received = 0;
    for (;;) {
      throwIfAborted(signal);
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      received += value.length;
      if (onProgress) onProgress(received, total, false);
    }
    const out = new Uint8Array(received);
    let offset = 0;
    for (const chunk of chunks) {
      out.set(chunk, offset);
      offset += chunk.length;
    }
    buffer = out.buffer;
  }
  throwIfAborted(signal);
  if (validate && !validate(buffer)) {
    throw new Error(`Unexpected content from ${url}`);
  }
  await cachePut(cache, url, buffer, signal);
  return { buffer, cached: false };
}

export async function fetchWithProgress(url, onProgress, cache, signal) {
  const store = cache === undefined ? await openCache() : cache;
  const result = await fetchBytes(url, onProgress, store, signal);
  return result.buffer;
}

export async function loadModel(modelId, onProgress, onStage, signal) {
  const model = getModel(modelId);
  const cache = await openCache();
  throwIfAborted(signal);

  if (onStage) onStage('character list');
  const charsResult = await fetchBytes(model.charsUrl, (loaded, total, fromCache) => {
    if (fromCache && onStage) onStage('character list cached');
  }, cache, signal, validateChars(model));
  throwIfAborted(signal);
  const chars = decodeChars(charsResult.buffer);
  if (!validChars(chars, model)) {
    await cacheDelete(cache, model.charsUrl);
    throw new Error('Unexpected character list');
  }

  if (onStage) onStage(await cacheMatch(cache, model.url) ? 'weights cached' : 'runtime and weights');
  const onWeightsProgress = (loaded, total, fromCache) => {
    if (onProgress) onProgress(loaded, total, fromCache);
  };
  const weights = await fetchBytes(model.url, onWeightsProgress, cache, signal,
    validateWeights(model));
  throwIfAborted(signal);

  ort.env.wasm.wasmPaths = ORT_BASE;
  ort.env.wasm.proxy = true;
  throwIfAborted(signal);

  const createSession = (buffer) => ort.InferenceSession.create(new Uint8Array(buffer), {
    executionProviders: ['wasm'],
    graphOptimizationLevel: 'all'
  });
  if (onStage) onStage('session');
  let session;
  try {
    session = await createSession(weights.buffer);
  } catch (e) {
    if (signal && signal.aborted) throw abortError();
    await cacheDelete(cache, model.url);
    if (!weights.cached) throw e;
    // Cached bytes failed to create a session: evict them and refetch once.
    const fresh = await fetchBytes(model.url, onWeightsProgress, cache, signal,
      validateWeights(model));
    throwIfAborted(signal);
    if (onStage) onStage('session');
    try {
      session = await createSession(fresh.buffer);
    } catch (e2) {
      await cacheDelete(cache, model.url);
      throw e2;
    }
  }
  if (signal && signal.aborted) {
    try {
      if (session.release) await session.release();
    } catch (e) {
      // Ignore a session that is already released.
    }
    throw abortError();
  }
  return { session, chars, model };
}
