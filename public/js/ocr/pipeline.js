/* Fotoğraftan metne: satırları bul, düzleştir, oku. */
import { detectLines } from './detect.js';
import { rotate } from './image.js';
import { recognizeLine } from './recognize.js';

const LONG_SIDE = 1280;
const LIGHT_LONG_SIDE = 960; // Belleği yetmeyen telefonlar için.
const MIN_TEXT_SCORE = 0.45;
const ENOUGH_LINES = 4;

/** Fotoğraf yan çekildiyse kutuların çoğu dikey olur. */
function isSideways(boxes) {
  const wide = boxes.filter((box) => box.width > box.height * 1.6).length;
  const tall = boxes.filter((box) => box.height > box.width * 1.6).length;
  return tall > wide && tall >= ENOUGH_LINES;
}

function averageScore(lines) {
  return lines.length ? lines.reduce((sum, line) => sum + line.score, 0) / lines.length : 0;
}

/**
 * Fişi okur.
 * @param engine { ort, detector, recognizer, dictionary }
 * @param image { width, height, data } (RGBA)
 * @param onProgress ({ step, done, total, box }) → her adımda çağrılır
 * @param options { isLight } → doğruysa fotoğraf daha küçük boyda, az bellekle okunur
 * @returns { lines, turns, width, height } - turns: fotoğrafın kaç kez 90° döndürüldüğü
 */
export async function readPhoto(engine, image, onProgress = () => {}, { isLight = false } = {}) {
  const { ort, detector, recognizer, dictionary } = engine;
  const longSide = isLight ? LIGHT_LONG_SIDE : LONG_SIDE;
  const attempt = async (turns, limit = Infinity) => {
    const turned = rotate(image, turns);
    const boxes = await detectLines(ort, detector, turned, longSide);
    return { turned, turns, boxes: boxes.slice(0, limit) };
  };
  const recognizeAll = async ({ turned, boxes }, report) => {
    const lines = [];
    for (const [index, box] of boxes.entries()) {
      // Dikey kutu fişin kenarı ya da arka plandaki bir yazıdır.
      if (box.height <= box.width * 1.4) {
        const { text, score } = await recognizeLine(ort, recognizer, dictionary, turned, box);
        if (text && score >= MIN_TEXT_SCORE) lines.push({ text, score, box });
      }
      if (report) onProgress({ step: 'reading', done: index + 1, total: boxes.length });
    }
    return lines;
  };

  onProgress({ step: 'finding' });
  let found = await attempt(0);
  if (isSideways(found.boxes)) found = await attempt(1);
  const byHeight = (a, b) => a.cy - b.cy;
  found.boxes.sort(byHeight);

  // Baş aşağı fişte harfler anlamsız çıkar. Uzun birkaç satırla iki yön karşılaştırılır.
  const probe = [...found.boxes].sort((a, b) => b.width - a.width).slice(0, 5);
  const upright = averageScore(await recognizeAll({ ...found, boxes: probe }, false));
  if (probe.length >= 3 && upright < 0.8) {
    const flipped = await attempt((found.turns + 2) % 4);
    const flippedProbe = [...flipped.boxes].sort((a, b) => b.width - a.width).slice(0, 5);
    const score = averageScore(await recognizeAll({ ...flipped, boxes: flippedProbe }, false));
    if (score > upright + 0.05) {
      found = flipped;
      found.boxes.sort(byHeight);
    }
  }

  const { turned, turns, boxes } = found;
  onProgress({ step: 'found', boxes, turns, width: turned.width, height: turned.height });
  const lines = await recognizeAll(found, true);
  return { lines, turns, width: turned.width, height: turned.height };
}
