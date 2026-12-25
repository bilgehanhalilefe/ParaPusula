/*
 * Servis çalışanı: uygulama kapalıyken de çalışan küçük parça.
 * 1. Uygulama dosyalarını telefonda saklar; internetsiz açılmayı sağlar.
 * 2. Fiş okuyucunun büyük dosyalarını ilk kullanımda saklar.
 * 3. Gelen bildirimi gösterir ve dokununca ilgili ekranı açar.
 */
/* global PRECACHE */
importScripts('/precache.js');

const SHELL = `kabuk-${PRECACHE.version}`;
const ENGINE = 'fis-okuyucu-1';
const isEngineFile = (path) => path.startsWith('/models/') || path.endsWith('.wasm');

async function storeShellFile(cache, url) {
  const response = await fetch(url, { cache: 'reload' });
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  // Yönlendirilmiş bir yanıtla sayfa açılamaz; içeriği yeni bir yanıta aktarılır.
  const { body, headers, redirected } = response;
  await cache.put(url, redirected ? new Response(body, { headers }) : response);
}

addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL).then((cache) => Promise.all(PRECACHE.files.map((url) => storeShellFile(cache, url)))),
  );
});

addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys();
      await Promise.all(names.filter((name) => name !== SHELL && name !== ENGINE).map((name) => caches.delete(name)));
      await clients.claim();
    })(),
  );
});

async function engineFile(request) {
  const cache = await caches.open(ENGINE);
  const saved = await cache.match(request.url);
  if (saved) return saved;
  const response = await fetch(request);
  if (response.status === 200) await cache.put(request.url, response.clone());
  return response;
}

async function shellFile(request, path) {
  const cache = await caches.open(SHELL);
  return (await cache.match(path)) ?? fetch(request);
}

addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  // Kişisel veri önbelleğe alınmaz; /api/ istekleri hep sunucuya gider.
  if (request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  if (isEngineFile(url.pathname)) event.respondWith(engineFile(request));
  else event.respondWith(shellFile(request, request.mode === 'navigate' ? '/' : url.pathname));
});

addEventListener('message', (event) => {
  if (event.data === 'hemen-gec') skipWaiting();
});

// ---------------------------------------------------------------------------
// Bildirimler
// ---------------------------------------------------------------------------
addEventListener('push', (event) => {
  let notification = {};
  try {
    notification = event.data?.json().notification ?? {};
  } catch {
    // İçerik okunamazsa yine de bir bildirim gösterilir; iPhone bunu şart koşar.
  }
  const { title = 'ParaPusula', body = 'Yeni bir bildirimin var.', tag, navigate, app_badge: badge } = notification;
  event.waitUntil(
    Promise.all([
      registration.showNotification(title, {
        body,
        tag,
        lang: 'tr',
        icon: '/img/icon-192.png',
        badge: '/img/badge.png',
        data: { url: navigate ?? '/#/bildirimler' },
      }),
      badge ? navigator.setAppBadge?.(Number(badge)).catch(() => {}) : undefined,
      clients
        .matchAll({ type: 'window' })
        .then((windows) => windows.forEach((page) => page.postMessage({ type: 'notice' }))),
    ]),
  );
});

addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url ?? '/', location.origin);
  const hash = url.hash || '#/bildirimler';
  event.waitUntil(
    (async () => {
      const [page] = await clients.matchAll({ type: 'window', includeUncontrolled: true });
      if (!page) {
        await clients.openWindow(`/${hash}`);
        return;
      }
      page.postMessage({ type: 'open', hash });
      await page.focus().catch(() => {});
    })(),
  );
});

// Tarayıcı bildirim adresini kendiliğinden yenilerse sunucuya yeni adres bildirilir.
addEventListener('pushsubscriptionchange', (event) => {
  const key = event.oldSubscription?.options.applicationServerKey;
  if (!key) return;
  event.waitUntil(
    (async () => {
      const fresh =
        event.newSubscription ??
        (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }));
      const { endpoint, keys } = fresh.toJSON();
      await fetch('/api/devices', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-ParaPusula': '1' },
        body: JSON.stringify({ endpoint, keys }),
      });
    })(),
  );
});
