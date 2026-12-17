export const MODELS = [
  {
    id: 'universal_v1',
    label: 'PP-OCRv6 medium - universal_v1 (published)',
    meta: '18,762 classes - 19.1M params - 36.6 MB',
    url: 'model_fp16.onnx',
    charsUrl: 'character_list.txt',
    bytes: 38367706
  },
  {
    id: 'small_kd_all_v2',
    label: 'PP-OCRv6 small - small_kd_all_v2 (latest)',
    meta: '18,762 classes - 5.3M params - 10.2 MB',
    url: 'model_small_kd_all_v2_fp16.onnx',
    charsUrl: 'character_list.txt',
    bytes: 10682282
  },
  {
    id: 'small_kd_all_v1',
    label: 'PP-OCRv6 small - small_kd_all_v1',
    meta: '18,762 classes - 5.3M params - 10.2 MB',
    url: 'model_small_kd_all_v1_fp16.onnx',
    charsUrl: 'character_list.txt',
    bytes: 10682282
  },
  {
    id: 'small_stage1_v1',
    label: 'PP-OCRv6 small - small_stage1_v1',
    meta: '18,762 classes - 5.3M params - 10.2 MB',
    url: 'model_small_stage1_v1_fp16.onnx',
    charsUrl: 'character_list.txt',
    bytes: 10682282
  }
];

export function getModel(id) {
  return MODELS.find((m) => m.id === id) || MODELS[0];
}

const ORT_VERSION = '1.31.1';
const ORT_BASE = `https://cdn.jsdelivr.net/npm/onnxruntime-web@${ORT_VERSION}/dist/`;

export async function fetchWithProgress(url, onProgress) {
  const resp = await fetch(url);
  if (!resp.ok) throw new Error(`${url}: HTTP ${resp.status}`);
  const total = Number(resp.headers.get('content-length')) || 0;
  if (!resp.body || !resp.body.getReader) {
    const buf = await resp.arrayBuffer();
    if (onProgress) onProgress(buf.byteLength, total || buf.byteLength);
    return buf;
  }
  const reader = resp.body.getReader();
  const chunks = [];
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    received += value.length;
    if (onProgress) onProgress(received, total || received);
  }
  const out = new Uint8Array(received);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out.buffer;
}

export async function loadModel(modelId, onProgress, onStage) {
  const model = getModel(modelId);
  if (onStage) onStage('character list');
  const charsResp = await fetch(model.charsUrl);
  if (!charsResp.ok) throw new Error(`${model.charsUrl}: HTTP ${charsResp.status}`);
  const chars = (await charsResp.text()).split(/\r?\n/);
  while (chars.length && chars[chars.length - 1] === '') chars.pop();

  if (onStage) onStage('runtime and weights');
  const buffer = await fetchWithProgress(model.url, (loaded, total) => {
    if (onProgress) onProgress(loaded, total);
  });
  ort.env.wasm.wasmPaths = ORT_BASE;
  ort.env.wasm.proxy = true;
  const session = await ort.InferenceSession.create(new Uint8Array(buffer), {
    executionProviders: ['wasm'],
    graphOptimizationLevel: 'all'
  });
  return { session, chars, model };
}
