/*
 * Uygulamanın durumu.
 *
 * Ekranlar veriyi `read('overview')` gibi okur. İlk anda telefondaki son hâl
 * gösterilir, arkadan sunucudan yenisi gelir. İnternet yoksa son hâl kalır ve
 * yeni harcamalar gönderilmek üzere telefonda bekletilir.
 */
import { ApiError, OfflineError, get, request } from './api.js';
import { disk } from './disk.js';

export const state = {
  session: null, // null: bilinmiyor, false: giriş yapılmamış
  route: { name: 'ozet', params: [] },
  offline: false,
  outbox: [],
  toast: null,
  setupError: '',
};

const entries = new Map();
let listener = () => {};
let scheduled = false;

/** Ekranı bir sonraki uygun anda yeniden çizer. */
export function update() {
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => {
    scheduled = false;
    listener();
  });
}

export const onUpdate = (callback) => {
  listener = callback;
};

function setOffline(value) {
  if (state.offline !== value) {
    state.offline = value;
    update();
  }
}

// ---------------------------------------------------------------------------
// Okuma
// ---------------------------------------------------------------------------
async function load(path, entry) {
  entry.loading = true;
  if (!entry.data) {
    disk.get('views', path).then((saved) => {
      if (saved && !entry.data) {
        entry.data = saved;
        update();
      }
    });
  }
  try {
    const data = await get(path);
    if (entries.get(path) !== entry) return;
    Object.assign(entry, { data, error: null, fresh: true });
    setOffline(false);
    disk.put('views', path, data);
  } catch (error) {
    if (entries.get(path) !== entry) return;
    entry.error = error;
    if (error instanceof OfflineError) setOffline(true);
    if (error.status === 401) await forgetSession();
  } finally {
    entry.loading = false;
    update();
  }
}

/** Ekranın verisi: { data, error, loading }. Eskiyse arkadan yenilenir. */
export function read(path) {
  let entry = entries.get(path);
  if (!entry) {
    entry = { data: null, error: null, loading: false, fresh: false };
    entries.set(path, entry);
  }
  if (!entry.fresh && !entry.loading && !entry.error) load(path, entry);
  return entry;
}

/** Bir kayıt değişince bütün ekranların verisi eskir; görünen ekran hemen yenilenir. */
export function invalidate() {
  for (const entry of entries.values()) {
    entry.fresh = false;
    entry.error = null;
  }
  update();
}

/** Sunucunun yanıtı bir ekranın yeni hâliyse yeniden istemeden yerine koyar. */
export function replace(path, data) {
  entries.set(path, { data, error: null, loading: false, fresh: true });
  disk.put('views', path, data);
  update();
}

/** Değişiklik yapar ve ekranları tazeler. */
export async function change(method, path, body, headers) {
  try {
    const result = await request(method, path, body, headers);
    setOffline(false);
    invalidate();
    return result;
  } catch (error) {
    if (error instanceof OfflineError) setOffline(true);
    if (error.status === 401) await forgetSession();
    throw error;
  }
}

// ---------------------------------------------------------------------------
// Kategoriler
// ---------------------------------------------------------------------------
const UNKNOWN = { id: '', name: 'Kategori', color: '#8E8A82', icon: '📁', kind: 'expense' };

export const categories = () => read('categories').data?.items ?? [];
export const category = (id) => categories().find((item) => item.id === id) ?? { ...UNKNOWN, id };

// ---------------------------------------------------------------------------
// Bekleyen kayıtlar
// ---------------------------------------------------------------------------
export function newId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  // Yalnızca http ile açılan yerel denemede randomUUID yoktur.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('');
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-');
}

/**
 * Harcamayı önce telefona yazar, sonra göndermeyi dener. Uygulama tam o anda
 * kapansa bile kayıt kaybolmaz; kimliği telefon verdiği için iki kez de eklenmez.
 * @returns { notices, waiting } - waiting: internet olmadığı için bekliyor
 */
export async function saveEntry(entry) {
  const item = { ...entry, id: entry.id ?? newId() };
  await disk.put('outbox', item.id, item);
  try {
    const result = await change('POST', 'transactions', item);
    await disk.remove('outbox', item.id);
    return { notices: result.notices, waiting: false };
  } catch (error) {
    if (error instanceof OfflineError || error.status === 401 || error.status >= 500) {
      state.outbox = [...state.outbox.filter((waiting) => waiting.id !== item.id), item];
      update();
      return { notices: [], waiting: true };
    }
    await disk.remove('outbox', item.id);
    throw error;
  }
}

let flushing = false;

/** Bekleyen kayıtları sırayla gönderir. */
export async function flushOutbox() {
  if (flushing || !state.session) return [];
  flushing = true;
  const notices = [];
  let sent = 0;
  try {
    for (const item of [...state.outbox]) {
      if (item.problem) continue;
      try {
        const { problem, ...body } = item;
        const result = await request('POST', 'transactions', body);
        notices.push(...result.notices);
        await dropWaiting(item.id);
        sent += 1;
      } catch (error) {
        if (!(error instanceof ApiError) || error.status === 401 || error.status >= 500) break;
        const failed = { ...item, problem: error.message };
        await disk.put('outbox', item.id, failed);
        state.outbox = state.outbox.map((waiting) => (waiting.id === item.id ? failed : waiting));
      }
    }
  } finally {
    flushing = false;
  }
  if (sent) invalidate();
  return notices;
}

export async function dropWaiting(id) {
  await disk.remove('outbox', id);
  state.outbox = state.outbox.filter((item) => item.id !== id);
  update();
}

// ---------------------------------------------------------------------------
// Oturum
// ---------------------------------------------------------------------------
export function setSession(session) {
  state.session = session;
  update();
}

/** Açılışta oturumu öğrenir. İnternet yoksa son oturumla devam eder. */
export async function restoreSession() {
  state.outbox = await disk.all('outbox');
  const saved = await disk.get('views', 'session');
  if (saved) setSession(saved);
  try {
    const session = await get('session');
    await disk.put('views', 'session', session);
    setSession(session);
  } catch (error) {
    if (error.status === 401) {
      await forgetSession();
    } else if (error.status === 503) {
      state.setupError = error.message;
      update();
    } else {
      setOffline(true);
      if (!saved) setSession(false);
    }
  }
}

export async function startSession(session) {
  await clearDevice();
  const { recovery_code: _code, ...profile } = session;
  await disk.put('views', 'session', profile);
  setSession(profile);
}

async function clearDevice() {
  entries.clear();
  state.outbox = [];
  await disk.clear();
}

/** Oturum kapanınca telefonda kişisel hiçbir şey kalmaz. */
export async function forgetSession() {
  await clearDevice();
  setSession(false);
}

// ---------------------------------------------------------------------------
// Kısa bilgi
// ---------------------------------------------------------------------------
let toastTimer = 0;

/** Altta birkaç saniye görünen bilgi. action: { label, run } */
export function toast(text, { action = null, tone = 'plain', seconds = 4 } = {}) {
  clearTimeout(toastTimer);
  state.toast = { text, action, tone };
  toastTimer = setTimeout(() => {
    state.toast = null;
    update();
  }, (action ? 7 : seconds) * 1000);
  update();
}

export function closeToast() {
  clearTimeout(toastTimer);
  state.toast = null;
  update();
}
