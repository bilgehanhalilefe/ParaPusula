/*
 * Telefondaki küçük depo (IndexedDB): son görülen ekranlar ve gönderilmeyi bekleyen kayıtlar.
 * Depo açılamazsa (gizli sekme gibi) uygulama bellekle çalışmaya devam eder.
 */

const NAME = 'parapusula';
const STORES = ['views', 'outbox'];
const memory = Object.fromEntries(STORES.map((store) => [store, new Map()]));
let opening = null;

function open() {
  opening ??= new Promise((resolve) => {
    try {
      const request = indexedDB.open(NAME, 1);
      request.onupgradeneeded = () => STORES.forEach((store) => request.result.createObjectStore(store));
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => resolve(null);
      request.onblocked = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
  return opening;
}

async function run(store, mode, work, fallback) {
  const database = await open();
  if (!database) return fallback(memory[store]);
  return new Promise((resolve) => {
    try {
      const transaction = database.transaction(store, mode);
      const request = work(transaction.objectStore(store));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => resolve(undefined);
    } catch {
      resolve(undefined);
    }
  });
}

export const disk = {
  get: (store, key) => run(store, 'readonly', (s) => s.get(key), (m) => m.get(key)),
  all: async (store) =>
    (await run(store, 'readonly', (s) => s.getAll(), (m) => [...m.values()])) ?? [],
  put: (store, key, value) =>
    run(store, 'readwrite', (s) => s.put(value, key), (m) => m.set(key, value)),
  remove: (store, key) => run(store, 'readwrite', (s) => s.delete(key), (m) => m.delete(key)),
  async clear() {
    await Promise.all(STORES.map((store) => run(store, 'readwrite', (s) => s.clear(), (m) => m.clear())));
  },
};
