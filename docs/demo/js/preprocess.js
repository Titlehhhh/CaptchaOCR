export const IMG_H = 48;
export const MAX_W = 320;
export const MIN_W = 16;

export function inkBox(img) {
  const c = document.createElement('canvas');
  c.width = img.width;
  c.height = img.height;
  const ctx = c.getContext('2d');
  ctx.drawImage(img, 0, 0);
  const d = ctx.getImageData(0, 0, c.width, c.height).data;
  const counts = new Map();
  let bg = null;
  for (let i = 0; i < d.length; i += 4) {
    const key = (d[i] << 16) | (d[i + 1] << 8) | d[i + 2];
    const n = (counts.get(key) || 0) + 1;
    counts.set(key, n);
    if (bg === null || n > counts.get(bg)) bg = key;
  }
  const br = (bg >> 16) & 255;
  const bgc = (bg >> 8) & 255;
  const bb = bg & 255;
  let minX = img.width, minY = img.height, maxX = -1, maxY = -1;
  for (let y = 0; y < img.height; y++) {
    for (let x = 0; x < img.width; x++) {
      const off = (y * img.width + x) * 4;
      const diff = Math.max(
        Math.abs(d[off] - br),
        Math.abs(d[off + 1] - bgc),
        Math.abs(d[off + 2] - bb)
      );
      if (diff > 24) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (maxX < 0) return { x: 0, y: 0, w: img.width, h: img.height };
  return { x: minX, y: minY, w: maxX - minX + 1, h: maxY - minY + 1 };
}

export function clampBox(box, width, height) {
  const x = Math.max(0, Math.min(box[0], width - 1));
  const y = Math.max(0, Math.min(box[1], height - 1));
  const w = Math.max(1, Math.min(box[2], width - x));
  const h = Math.max(1, Math.min(box[3], height - y));
  return { x, y, w, h };
}

function rowStats(img, box) {
  const c = document.createElement('canvas');
  c.width = box.w;
  c.height = box.h;
  const ctx = c.getContext('2d');
  ctx.drawImage(img, box.x, box.y, box.w, box.h, 0, 0, box.w, box.h);
  const d = ctx.getImageData(0, 0, box.w, box.h).data;
  const stats = [];
  for (let y = 0; y < box.h; y++) {
    let sum = 0, sum2 = 0;
    for (let x = 0; x < box.w; x++) {
      const off = (y * box.w + x) * 4;
      const lum = 0.299 * d[off] + 0.587 * d[off + 1] + 0.114 * d[off + 2];
      sum += lum;
      sum2 += lum * lum;
    }
    const n = box.w;
    const mean = sum / n;
    stats.push(Math.sqrt(Math.max(0, sum2 / n - mean * mean)));
  }
  return stats;
}

function contentRows(img, box) {
  const stats = rowStats(img, box);
  const busy = stats.map(v => v > 6.0);
  let top = -1, bottom = -1;
  for (let i = 0; i < busy.length; i++) {
    if (busy[i]) {
      if (top < 0) top = i;
      bottom = i;
    }
  }
  if (top < 0) return { top: 0, bottom: box.h - 1 };
  return { top, bottom };
}

function lineHeight(img, box) {
  const stats = rowStats(img, box);
  const busy = stats.map(v => v > 6.0);
  const runs = [];
  let start = -1;
  for (let i = 0; i < busy.length; i++) {
    if (busy[i] && start < 0) start = i;
    else if (!busy[i] && start >= 0) { runs.push(i - start); start = -1; }
  }
  if (start >= 0) runs.push(busy.length - start);
  const good = runs.filter(r => r >= 2);
  if (!good.length) return box.h;
  good.sort((a, b) => a - b);
  return Math.max(1, Math.floor(good[Math.floor(good.length / 2)]));
}

export function computeBox(img, roi) {
  if (roi) return Object.assign(clampBox(roi, img.width, img.height), { glyph: false, noRoi: false });
  return { x: 0, y: 0, w: img.width, h: img.height, glyph: true, noRoi: true };
}

export function prepareTensor(img, box) {
  let sx = box.x, sy = box.y, sw = box.w, sh = box.h;
  let scale;
  if (box.glyph) {
    const rows = contentRows(img, box);
    const line = lineHeight(img, box);
    sy = box.y + rows.top;
    sh = Math.max(1, rows.bottom - rows.top + 1);
    scale = IMG_H / Math.max(1, line);
  } else {
    scale = IMG_H / Math.max(1, box.h);
  }
  let outW = Math.max(MIN_W, Math.min(MAX_W, Math.round(sw * scale)));
  if (box.noRoi) outW = Math.max(outW, Math.min(MAX_W, Math.max(MIN_W, 96)));
  const c = document.createElement('canvas');
  c.width = outW;
  c.height = IMG_H;
  const ctx = c.getContext('2d');
  ctx.imageSmoothingEnabled = true;
  ctx.drawImage(img, sx, sy, sw, sh, 0, 0, outW, IMG_H);
  const d = ctx.getImageData(0, 0, outW, IMG_H).data;
  const tensor = new Float32Array(3 * IMG_H * MAX_W);
  for (let yy = 0; yy < IMG_H; yy++) {
    for (let xx = 0; xx < outW; xx++) {
      const off = (yy * outW + xx) * 4;
      const r = d[off], g = d[off + 1], b = d[off + 2];
      const base = yy * MAX_W + xx;
      tensor[base] = (b / 255 - 0.5) / 0.5;
      tensor[IMG_H * MAX_W + base] = (g / 255 - 0.5) / 0.5;
      tensor[2 * IMG_H * MAX_W + base] = (r / 255 - 0.5) / 0.5;
    }
  }
  return { tensor, outW, inputW: outW, inputH: IMG_H };
}
