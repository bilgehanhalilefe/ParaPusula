/* Görüntü işlemleri. Görüntü: { width, height, data } ve data RGBA baytlarıdır (ImageData gibi). */

/** Görüntüyü çift doğrusal örneklemeyle boyutlandırıp modelin beklediği BGR tensörüne çevirir. */
export function toTensor(image, width, height, mean, std) {
  const { data, width: sw, height: sh } = image;
  const plane = width * height;
  const out = new Float32Array(plane * 3);
  const scaleX = sw / width;
  const scaleY = sh / height;
  for (let y = 0; y < height; y += 1) {
    const sy = Math.max(0, Math.min(sh - 1, (y + 0.5) * scaleY - 0.5));
    const y0 = Math.floor(sy);
    const y1 = Math.min(sh - 1, y0 + 1);
    const fy = sy - y0;
    for (let x = 0; x < width; x += 1) {
      const sx = Math.max(0, Math.min(sw - 1, (x + 0.5) * scaleX - 0.5));
      const x0 = Math.floor(sx);
      const x1 = Math.min(sw - 1, x0 + 1);
      const fx = sx - x0;
      const a = (y0 * sw + x0) * 4;
      const b = (y0 * sw + x1) * 4;
      const c = (y1 * sw + x0) * 4;
      const d = (y1 * sw + x1) * 4;
      const at = y * width + x;
      for (let channel = 0; channel < 3; channel += 1) {
        const k = 2 - channel; // RGB → BGR
        const top = data[a + k] + (data[b + k] - data[a + k]) * fx;
        const bottom = data[c + k] + (data[d + k] - data[c + k]) * fx;
        out[channel * plane + at] = ((top + (bottom - top) * fy) / 255 - mean[channel]) / std[channel];
      }
    }
  }
  return out;
}

/** Eğik bir satırı düzleştirip verilen yüksekliğe getirir; tanıma modelinin girdisidir. */
export function cropLine(image, box, height, maxWidth) {
  const { data, width: sw, height: sh } = image;
  const width = Math.max(16, Math.min(maxWidth, Math.round((height * box.width) / box.height)));
  const plane = width * height;
  const out = new Float32Array(plane * 3);
  const cos = Math.cos(box.angle);
  const sin = Math.sin(box.angle);
  const stepU = box.width / width;
  const stepV = box.height / height;
  // Küçültürken her hedef noktada birkaç örnek alınır; yoksa ince çizgiler kaybolur.
  const samples = Math.max(1, Math.min(3, Math.round(stepV)));
  const weight = 1 / (samples * samples * 127.5);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let red = 0;
      let green = 0;
      let blue = 0;
      for (let j = 0; j < samples; j += 1) {
        const v = (y + (j + 0.5) / samples) * stepV - box.height / 2;
        for (let i = 0; i < samples; i += 1) {
          const u = (x + (i + 0.5) / samples) * stepU - box.width / 2;
          const sx = Math.max(0, Math.min(sw - 1.001, box.cx + u * cos - v * sin - 0.5));
          const sy = Math.max(0, Math.min(sh - 1.001, box.cy + u * sin + v * cos - 0.5));
          const x0 = sx | 0;
          const y0 = sy | 0;
          const fx = sx - x0;
          const fy = sy - y0;
          const p = (y0 * sw + x0) * 4;
          const q = p + sw * 4;
          const w00 = (1 - fx) * (1 - fy);
          const w10 = fx * (1 - fy);
          const w01 = (1 - fx) * fy;
          const w11 = fx * fy;
          red += data[p] * w00 + data[p + 4] * w10 + data[q] * w01 + data[q + 4] * w11;
          green += data[p + 1] * w00 + data[p + 5] * w10 + data[q + 1] * w01 + data[q + 5] * w11;
          blue += data[p + 2] * w00 + data[p + 6] * w10 + data[q + 2] * w01 + data[q + 6] * w11;
        }
      }
      const at = y * width + x;
      out[at] = blue * weight - 1;
      out[plane + at] = green * weight - 1;
      out[2 * plane + at] = red * weight - 1;
    }
  }
  return { data: out, width, height };
}

/** Görüntüyü saat yönünde 90°'nin katı kadar döndürür. */
export function rotate(image, quarterTurns) {
  const turns = ((quarterTurns % 4) + 4) % 4;
  if (turns === 0) return image;
  const { width, height } = image;
  const source = new Uint32Array(image.data.buffer, image.data.byteOffset, width * height);
  const swap = turns % 2 === 1;
  const outWidth = swap ? height : width;
  const outHeight = swap ? width : height;
  const target = new Uint32Array(width * height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let tx = width - 1 - x;
      let ty = height - 1 - y;
      if (turns === 1) {
        tx = height - 1 - y;
        ty = x;
      } else if (turns === 3) {
        tx = y;
        ty = width - 1 - x;
      }
      target[ty * outWidth + tx] = source[y * width + x];
    }
  }
  return { width: outWidth, height: outHeight, data: new Uint8ClampedArray(target.buffer) };
}
