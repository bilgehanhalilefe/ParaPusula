/* Yazı tanıma: düzleştirilmiş satırı harflere çevirir. */
import { cropLine } from './image.js';

const LINE_HEIGHT = 48;
const MAX_WIDTH = 1920;

// Fişte geçebilecek karakterler. Model yüzlerce dilin harfini tanır; seçimi Türkçeyle
// sınırlamak "ı" yerine "ĭ", "0" yerine "Ø" gibi hataları baştan önler.
const ALLOWED =
  ' 0123456789ABCÇDEFGĞHIİJKLMNOÖPQRSŞTUÜVWXYZabcçdefgğhıijklmnoöpqrsştuüvwxyz' +
  '.,:;-_/\\*%+=()[]#&@\'"!?<>|₺$€';

/**
 * Sözlükteki izinli karakterlerin sıra numaralarını hazırlar.
 * Sözlüğün ilk satırı "boş" sınıfıdır, son sınıf ise boşluk karakteridir.
 */
export function buildCharset(dictionaryText, classCount) {
  const symbols = dictionaryText.replace(/\r/g, '').split('\n').slice(0, classCount);
  symbols[classCount - 1] = ' ';
  const allowed = new Set(ALLOWED);
  const indexes = [0];
  symbols.forEach((symbol, index) => {
    if (index > 0 && allowed.has(symbol)) indexes.push(index);
  });
  return { symbols, indexes: Int32Array.from(indexes) };
}

/** CTC çözümü: ardışık aynı harfleri birleştirir, boşları atar. */
export function decode(data, steps, classes, charset) {
  const { symbols, indexes } = charset;
  let text = '';
  let previous = 0;
  let total = 0;
  let count = 0;
  for (let step = 0; step < steps; step += 1) {
    const offset = step * classes;
    let best = 0;
    let bestValue = -Infinity;
    for (let i = 0; i < indexes.length; i += 1) {
      const value = data[offset + indexes[i]];
      if (value > bestValue) {
        bestValue = value;
        best = indexes[i];
      }
    }
    if (best !== 0 && best !== previous) {
      text += symbols[best];
      total += bestValue;
      count += 1;
    }
    previous = best;
  }
  return { text: text.trim(), score: count ? total / count : 0 };
}

/** Tek bir satır kutusunu okur. */
export async function recognizeLine(ort, session, dictionary, image, box) {
  const line = cropLine(image, box, LINE_HEIGHT, MAX_WIDTH);
  const input = new ort.Tensor('float32', line.data, [1, 3, line.height, line.width]);
  const output = (await session.run({ [session.inputNames[0]]: input }))[session.outputNames[0]];
  const [, steps, classes] = output.dims;
  dictionary.charset ??= buildCharset(dictionary.text, classes);
  return decode(output.data, steps, classes, dictionary.charset);
}
