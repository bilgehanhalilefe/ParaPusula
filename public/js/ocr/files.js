/* Fiş okuyucunun büyük dosyaları. İlk fişte bir kez iner, sonra telefonda saklanır. */

export const ENGINE_CACHE = 'fis-okuyucu-1';

// Boyutlar (bayt) ilerleme çubuğu içindir; sıkıştırılmış gelen dosyada da toplam değişmez.
export const ENGINE_FILES = [
  { name: 'runtime', url: '/vendor/ort/ort-wasm-simd-threaded.wasm', size: 14848852 },
  { name: 'detector', url: '/models/det.onnx', size: 4748769 },
  { name: 'recognizer', url: '/models/rec-latin.onnx', size: 8066518 },
  { name: 'dictionary', url: '/models/rec-latin.txt', size: 2617 },
];
