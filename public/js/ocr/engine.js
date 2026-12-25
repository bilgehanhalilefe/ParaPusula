/* Fiş okuyucunun sayfa tarafı: işçiyi başlatır, fotoğrafı verir, sonucu bekler. */
import { recall, remember } from '../core/device.js';
import { ENGINE_FILES } from './files.js';

const IDLE_MS = 90000; // Okuyucu bellekte yer kaplar; bir süre kullanılmazsa kapatılır.
const MAX_SIDE = 2000;

// Okumanın telefondaki izi: 'suruyor' ya da 'hafif'. Bellek yetmezse iPhone uygulamayı haber
// vermeden yeniden başlatır; açılışta 'suruyor' yazıyorsa okuma yarıda kesilmiş demektir.
const STATE = 'fis-okuma';

let worker = null;
let idleTimer = 0;
let isReading = false;
let isLight = false;

function leaveTrace() {
  // Arka plandayken kapanmak olağandır; bellek yetmediği anlamına gelmez.
  const isAtWork = isReading && !document.hidden;
  if (isAtWork) remember(STATE, 'suruyor');
  else remember(STATE, isLight ? 'hafif' : null);
}

document.addEventListener('visibilitychange', () => {
  if (isReading) leaveTrace();
  else if (document.hidden) stop();
});

/** Önceki okuma yarıda kesildiyse doğru verir ve bundan sonra hafif okumaya geçer. */
export function wasInterrupted() {
  if (recall(STATE) !== 'suruyor') return false;
  remember(STATE, 'hafif');
  return true;
}

function finish() {
  if (!isReading) return;
  isReading = false;
  leaveTrace();
}

function stop() {
  finish();
  worker?.terminate();
  worker = null;
}

/** Okuyucuyu bellekten çıkarır. Kamera açılırken telefonun bütün belleği kameraya kalmalı. */
export function releaseEngine() {
  if (!isReading) stop();
}

/**
 * Büyük dosyaları şimdiden indirir ama belleğe açmaz. Kamera açılmadan önce çağrılır;
 * iPhone belleği dolu uygulamayı arkada kapatabildiği için modeller burada yüklenmez.
 */
export function prefetchEngine() {
  for (const file of ENGINE_FILES) fetch(file.url).then((response) => response.arrayBuffer()).catch(() => {});
}

/** Fotoğrafı açar, yönünü düzeltir ve okumaya yetecek boyuta indirir. */
export async function openPhoto(file) {
  const url = URL.createObjectURL(file);
  try {
    const picture = new Image();
    picture.src = url;
    await picture.decode();
    const { naturalWidth: width, naturalHeight: height } = picture;
    const scale = Math.min(1, MAX_SIDE / Math.max(width, height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.imageSmoothingQuality = 'high';
    context.drawImage(picture, 0, 0, canvas.width, canvas.height);
    return canvas;
  } finally {
    URL.revokeObjectURL(url);
  }
}

/**
 * Fotoğrafı okur.
 * @param canvas openPhoto'nun verdiği görüntü
 * @param onProgress ({ step, ... }) → 'download' | 'finding' | 'found' | 'reading'
 */
export function readCanvas(canvas, onProgress) {
  clearTimeout(idleTimer);
  worker ??= new Worker('/js/ocr/worker.js', { type: 'module' });
  const { data, width, height } = canvas
    .getContext('2d', { willReadFrequently: true })
    .getImageData(0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => {
    const fail = (message, isMemory = false) => {
      isLight ||= isMemory;
      stop();
      reject(new Error(message));
    };
    worker.onerror = (event) => fail(event.message || 'Okuyucu başlatılamadı.');
    worker.onmessage = ({ data: message }) => {
      if (message.type === 'download') onProgress({ step: 'download', ...message });
      else if (message.type === 'progress') onProgress(message);
      else if (message.type === 'error') fail(message.message, message.isMemory);
      else if (message.type === 'result') {
        finish();
        idleTimer = setTimeout(stop, IDLE_MS);
        resolve(message);
      }
    };
    isLight = recall(STATE) !== null;
    isReading = true;
    leaveTrace();
    worker.postMessage({ type: 'read', width, height, isLight, pixels: data.buffer }, [data.buffer]);
  });
}

export function cancelReading() {
  stop();
}
