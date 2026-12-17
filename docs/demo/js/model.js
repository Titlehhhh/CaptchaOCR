export const MODELS = [
  {
    id: 'medium',
    label: 'PP-OCRv6 medium',
    meta: '18,762 classes - 19.1M params - 36.6 MB',
    url: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium_onnx/resolve/a0e4c79282c23601a1f0d9a539ba9babba213107/model_fp16.onnx',
    charsUrl: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium_onnx/resolve/a0e4c79282c23601a1f0d9a539ba9babba213107/character_list.txt',
    bytes: 38367706
  },
  {
    id: 'small',
    label: 'PP-OCRv6 small',
    meta: '18,762 classes - 5.3M params - 10.2 MB',
    url: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small_onnx/resolve/bcfff210f6c655c79e8a2f5c658c92700ed225e5/model_fp16.onnx',
    charsUrl: 'https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small_onnx/resolve/bcfff210f6c655c79e8a2f5c658c92700ed225e5/character_list.txt',
    bytes: 10682282
  }
];

export function getModel(id) {
  return MODELS.find((m) => m.id === id) || MODELS[0];
}

const ORT_VERSION = '1.31.1';
const ORT_BASE = `https://cdn.jsdelivr.net/npm/onnxruntime-web@${ORT_VERSION}/dist/`;
const CACHE_NAME = 'captchaocr-demo-models-v1';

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

async function cachePut(cache, url, buffer) {
  if (!cache) return;
  try {
    // Copy the buffer so the Response body does not detach the bytes we return.
    await cache.put(url, new Response(buffer.slice(0), {
      headers: { 'Content-Type': 'application/octet-stream' }
    }));
  } catch (e) {
    // Quota or storage errors must not break a successful download.
  }
}

async function fetchBytes(url, onProgress, cache) {
  const cached = await cacheMatch(cache, url);
  if (cached) {
    const buffer = await cached.arrayBuffer();
    if (onProgress) onProgress(buffer.byteLength, buffer.byteLength, true);
    return { buffer, cached: true };
  }

  const resp = await fetch(url);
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
  await cachePut(cache, url, buffer);
  return { buffer, cached: false };
}

export async function fetchWithProgress(url, onProgress, cache) {
  const store = cache === undefined ? await openCache() : cache;
  const result = await fetchBytes(url, onProgress, store);
  return result.buffer;
}

export async function loadModel(modelId, onProgress, onStage) {
  const model = getModel(modelId);
  const cache = await openCache();

  if (onStage) onStage('character list');
  const charsResult = await fetchBytes(model.charsUrl, (loaded, total, fromCache) => {
    if (fromCache && onStage) onStage('character list cached');
  }, cache);
  const chars = new TextDecoder().decode(new Uint8Array(charsResult.buffer)).split(/\r?\n/);
  while (chars.length && chars[chars.length - 1] === '') chars.pop();

  if (onStage) onStage(await cacheMatch(cache, model.url) ? 'weights cached' : 'runtime and weights');
  const weights = await fetchBytes(model.url, (loaded, total, fromCache) => {
    if (onProgress) onProgress(loaded, total, fromCache);
  }, cache);

  ort.env.wasm.wasmPaths = ORT_BASE;
  ort.env.wasm.proxy = true;
  const session = await ort.InferenceSession.create(new Uint8Array(weights.buffer), {
    executionProviders: ['wasm'],
    graphOptimizationLevel: 'all'
  });
  return { session, chars, model };
}
