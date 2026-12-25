/* Yazı bulma: modelin olasılık haritasından eğik satır kutuları çıkarır. */
import { minAreaRect } from './geometry.js';
import { toTensor } from './image.js';

const MEAN = [0.485, 0.456, 0.406];
const STD = [0.229, 0.224, 0.225];
const PIXEL_THRESHOLD = 0.3; // Bu olasılığın üstündeki nokta yazıdır.
const BOX_THRESHOLD = 0.5; // Bölgenin ortalaması bunun altındaysa gürültüdür.
const UNCLIP_RATIO = 1.6; // Model yazının çekirdeğini işaretler; kutu bu oranla genişletilir.
const MIN_SIDE = 3;

/** Uzun kenarı `longSide` olan, kenarları 32'nin katı bir boyut seçer (modelin şartı). */
export function detectionSize(width, height, longSide) {
  const scale = Math.min(1, longSide / Math.max(width, height));
  const fit = (side) => Math.max(32, Math.round((side * scale) / 32) * 32);
  return { width: fit(width), height: fit(height) };
}

/** Olasılık haritasındaki bağlı bölgeleri eğik kutulara çevirir (harita koordinatında). */
export function boxesFromMap(map, width, height) {
  const seen = new Uint8Array(width * height);
  const stack = new Int32Array(width * height);
  const boxes = [];
  for (let start = 0; start < map.length; start += 1) {
    if (seen[start] || map[start] <= PIXEL_THRESHOLD) continue;
    let size = 0;
    let sum = 0;
    let top = 0;
    const edges = new Map(); // satır → [en sol, en sağ]
    stack[top] = start;
    top += 1;
    seen[start] = 1;
    while (top > 0) {
      top -= 1;
      const at = stack[top];
      const x = at % width;
      const y = (at - x) / width;
      size += 1;
      sum += map[at];
      const edge = edges.get(y);
      if (!edge) edges.set(y, [x, x]);
      else if (x < edge[0]) edge[0] = x;
      else if (x > edge[1]) edge[1] = x;
      for (let dy = -1; dy <= 1; dy += 1) {
        const ny = y + dy;
        if (ny < 0 || ny >= height) continue;
        for (let dx = -1; dx <= 1; dx += 1) {
          const nx = x + dx;
          const next = ny * width + nx;
          if (nx < 0 || nx >= width || seen[next] || map[next] <= PIXEL_THRESHOLD) continue;
          seen[next] = 1;
          stack[top] = next;
          top += 1;
        }
      }
    }
    if (size < 6 || sum / size < BOX_THRESHOLD) continue;
    const points = [];
    for (const [y, [left, right]] of edges) {
      points.push([left, y], [right + 1, y], [left, y + 1], [right + 1, y + 1]);
    }
    const rect = minAreaRect(points);
    if (Math.min(rect.width, rect.height) < MIN_SIDE) continue;
    const grow = (rect.width * rect.height * UNCLIP_RATIO) / (2 * (rect.width + rect.height));
    boxes.push({
      ...rect,
      width: rect.width + 2 * grow,
      height: rect.height + 2 * grow,
      score: sum / size,
    });
  }
  return boxes;
}

/** Görüntüdeki yazı satırlarını bulur; kutular özgün görüntünün koordinatındadır. */
export async function detectLines(ort, session, image, longSide) {
  const size = detectionSize(image.width, image.height, longSide);
  const tensor = toTensor(image, size.width, size.height, MEAN, STD);
  const input = new ort.Tensor('float32', tensor, [1, 3, size.height, size.width]);
  const output = (await session.run({ [session.inputNames[0]]: input }))[session.outputNames[0]];
  const scaleX = image.width / size.width;
  const scaleY = image.height / size.height;
  return boxesFromMap(output.data, size.width, size.height).map((box) => ({
    ...box,
    cx: box.cx * scaleX,
    cy: box.cy * scaleY,
    width: box.width * scaleX,
    height: box.height * scaleY,
  }));
}
