/* Bildirim izni ve telefonun sunucuya kaydı. */
import { ApiError, OfflineError, request } from './api.js';
import { isInstalled, isIos } from './device.js';
import { state } from './store.js';

/**
 * Bildirimlerin durumu:
 * 'install'  iPhone'da önce ana ekrana eklenmeli
 * 'missing'  tarayıcı desteklemiyor
 * 'denied'   telefon ayarlarından kapatılmış
 * 'off'      izin verilmemiş ya da kapatılmış
 * 'on'       açık
 */
export async function pushStatus() {
  if (isIos && !isInstalled()) return 'install';
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
    return 'missing';
  }
  if (Notification.permission === 'denied') return 'denied';
  if (Notification.permission !== 'granted') return 'off';
  const registration = await navigator.serviceWorker.getRegistration();
  return (await registration?.pushManager.getSubscription()) ? 'on' : 'off';
}

function decodeKey(text) {
  const padded = text.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(text.length / 4) * 4, '=');
  return Uint8Array.from(atob(padded), (char) => char.charCodeAt(0));
}

const encode = (buffer) =>
  btoa(String.fromCharCode(...new Uint8Array(buffer))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

function deviceName() {
  if (/iPad/.test(navigator.userAgent)) return 'iPad';
  if (isIos) return 'iPhone';
  return /Android/.test(navigator.userAgent) ? 'Android telefon' : 'Bilgisayar';
}

async function register(subscription) {
  await request('POST', 'devices', {
    endpoint: subscription.endpoint,
    keys: { p256dh: encode(subscription.getKey('p256dh')), auth: encode(subscription.getKey('auth')) },
    label: deviceName(),
  });
}

const sameKey = (subscription, key) =>
  !subscription.options.applicationServerKey ||
  encode(subscription.options.applicationServerKey) === encode(key.buffer);

/** İzin ister ve telefonu kaydeder. Düğmeye dokunulunca çağrılmalıdır (Apple'ın şartı). */
export async function enablePush() {
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') return permission === 'denied' ? 'denied' : 'off';
  const registration = await navigator.serviceWorker.ready;
  const key = decodeKey(state.session.push_key);
  let subscription = await registration.pushManager.getSubscription();
  // Sunucu değiştiyse eski kayıt işe yaramaz.
  if (subscription && !sameKey(subscription, key)) {
    await subscription.unsubscribe();
    subscription = null;
  }
  subscription ??= await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: key,
  });
  await register(subscription);
  return 'on';
}

export async function disablePush() {
  const registration = await navigator.serviceWorker?.getRegistration();
  const subscription = await registration?.pushManager?.getSubscription();
  if (!subscription) return;
  try {
    await request('POST', 'devices/remove', { endpoint: subscription.endpoint });
  } catch (error) {
    if (!(error instanceof ApiError || error instanceof OfflineError)) throw error;
  }
  await subscription.unsubscribe();
}

/** Açılışta kaydı tazeler: tarayıcı adresi sessizce değiştirmiş olabilir. */
export async function refreshPush() {
  try {
    if ((await pushStatus()) !== 'on') return;
    const registration = await navigator.serviceWorker.ready;
    await register(await registration.pushManager.getSubscription());
  } catch {
    // Bir sonraki açılışta yeniden denenir.
  }
}

export async function setBadge(count) {
  try {
    if (count) await navigator.setAppBadge?.(count);
    else await navigator.clearAppBadge?.();
  } catch {
    // İzin verilmemişse simgede sayı görünmez.
  }
}
