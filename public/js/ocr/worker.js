/*
 * Fiş okuma ayrı bir iş parçacığında çalışır; böylece okuma sürerken ekran donmaz.
 * Fotoğraf telefondan çıkmaz: modeller tarayıcının içinde çalışır.
 */
import * as ort from '../../vendor/ort/ort.mjs';
import { prepareZXingModule, readBarcodes } from '../../vendor/zxing/reader/index.js';
import { ENGINE_FILES } from './files.js';
import { readPhoto } from './pipeline.js';

let engine = null;

limitMemory();
ort.env.wasm.wasmPaths = new URL('../../vendor/ort/', import.meta.url).href;
ort.env.wasm.numThreads = 1;
ort.env.logLevel = 'error';
prepareZXingModule({
  overrides: {
    locateFile: (name) => new URL(`../../vendor/zxing/${name}`, import.meta.url).href,
  },
});

/**
 * Motor 4 GB'a kadar büyüyebilen bir bellek ister. iPhone bu kadar yeri ayıramayıp
 * "Out of memory" diyebiliyor (WebKit 255103). Okuma 300 MB'ı geçmediği için üst sınır düşürülür.
 */
function limitMemory() {
  const { Memory } = WebAssembly;
  const pagesPerMegabyte = 16;
  function LimitedMemory(options) {
    for (const megabytes of [1024, 512]) {
      const maximum = Math.min(options.maximum ?? Infinity, megabytes * pagesPerMegabyte);
      try {
        return new Memory({ ...options, maximum });
      } catch {
        // Bu kadar yer de yoksa daha azı denenir.
      }
    }
    return new Memory(options);
  }
  LimitedMemory.prototype = Memory.prototype;
  WebAssembly.Memory = LimitedMemory;
}

/** Dosyaları sırayla indirir ve toplam ilerlemeyi bildirir. */
async function download() {
  const total = ENGINE_FILES.reduce((sum, file) => sum + file.size, 0);
  let done = 0;
  const contents = {};
  for (const file of ENGINE_FILES) {
    const response = await fetch(file.url);
    if (!response.ok) throw new Error(`indirilemedi: ${file.url}`);
    const reader = response.body?.getReader();
    const chunks = [];
    let received = 0;
    while (reader) {
      const { value, done: finished } = await reader.read();
      if (finished) break;
      chunks.push(value);
      received += value.length;
      postMessage({ type: 'download', done: done + Math.min(received, file.size), total });
    }
    done += file.size;
    contents[file.name] = reader ? new Blob(chunks) : await response.blob();
  }
  return contents;
}

async function start() {
  if (engine) return engine;
  const files = await download();
  const bytes = async (name) => new Uint8Array(await files[name].arrayBuffer());
  ort.env.wasm.wasmBinary = await bytes('runtime');
  const options = { executionProviders: ['wasm'], graphOptimizationLevel: 'all' };
  const detector = await ort.InferenceSession.create(await bytes('detector'), options);
  const recognizer = await ort.InferenceSession.create(await bytes('recognizer'), options);
  const dictionary = { text: await files.dictionary.text() };
  engine = { ort, detector, recognizer, dictionary };
  return engine;
}

/** Fotoğraftaki karekodların metinleri (e-Arşiv faturada tutar karekodda yazar). */
async function readCodes(image) {
  try {
    const data = new ImageData(image.data, image.width, image.height);
    const found = await readBarcodes(data, { formats: ['QRCode'], maxNumberOfSymbols: 3 });
    return found.filter((code) => code.isValid && code.text).map((code) => code.text);
  } catch {
    return []; // Karekod bulunamasa da yazılar okunur.
  }
}

addEventListener('message', async ({ data }) => {
  try {
    if (data.type === 'prepare') {
      await start();
      postMessage({ type: 'ready' });
      return;
    }
    const image = { width: data.width, height: data.height, data: new Uint8ClampedArray(data.pixels) };
    const ready = await start();
    postMessage({ type: 'ready' });
    const codes = await readCodes(image);
    const report = (progress) => postMessage({ type: 'progress', ...progress });
    const result = await readPhoto(ready, image, report, { isLight: data.isLight });
    postMessage({ type: 'result', codes, ...result });
  } catch (error) {
    const message = String(error?.message ?? error);
    const isMemory = error instanceof RangeError || /memory|alloc/i.test(message);
    postMessage({ type: 'error', message, isMemory });
  }
});
