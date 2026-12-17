export function softmaxAt(logits, t, numClasses) {
  const off = t * numClasses;
  let m = -Infinity;
  for (let k = 0; k < numClasses; k++) if (logits[off + k] > m) m = logits[off + k];
  let sum = 0;
  for (let k = 0; k < numClasses; k++) sum += Math.exp(logits[off + k] - m);
  let best = 0;
  let bestVal = -Infinity;
  for (let k = 0; k < numClasses; k++) {
    if (logits[off + k] > bestVal) { bestVal = logits[off + k]; best = k; }
  }
  return { index: best, prob: Math.exp(bestVal - m) / sum };
}

export function decodeLogits(data, seqLength, numClasses, chars) {
  const out = [];
  const probs = [];
  let prev = -1;
  for (let t = 0; t < seqLength; t++) {
    const s = softmaxAt(data, t, numClasses);
    if (s.index !== prev && s.index !== 0) {
      out.push(chars[s.index] || '');
      probs.push(s.prob);
    }
    prev = s.index;
  }
  return { text: out.join(''), chars: out, probs };
}

export function normalizeChars(text) {
  const chars = text.split(/\r?\n/);
  while (chars.length && chars[chars.length - 1] === '') chars.pop();
  return chars;
}
