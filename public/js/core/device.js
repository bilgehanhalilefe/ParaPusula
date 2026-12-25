/* Telefonun kendisiyle ilgili bilgiler: türü, uygulama kurulu mu, görünüm tercihi. */

export const isIos =
  /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);

export const isPhone = isIos || /Android/.test(navigator.userAgent);

/** Safari'nin sürümü. Paylaş düğmesinin yeri 26 ve 27'de değişti; yönerge buna göre yazılır. */
export const safariVersion = Number(/Version\/(\d+)/.exec(navigator.userAgent)?.[1] ?? 0);

/** Ana ekrandaki simgeden mi açıldı. */
export const isInstalled = () =>
  matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;

let installPrompt = null;
let isJustInstalled = false;

/** Android'de tarayıcının kendi kurulum penceresi; iPhone'da böyle bir pencere yoktur. */
export function watchInstallPrompt(onChange) {
  addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    installPrompt = event;
    onChange();
  });
  addEventListener('appinstalled', () => {
    installPrompt = null;
    isJustInstalled = true;
    onChange();
  });
}

/** Android'de kurulum az önce bitti mi. */
export const wasJustInstalled = () => isJustInstalled;

export const canPromptInstall = () => installPrompt !== null;

export async function promptInstall() {
  const prompt = installPrompt;
  installPrompt = null;
  await prompt?.prompt();
}

// ---------------------------------------------------------------------------
// Bu telefona özel küçük tercihler
// ---------------------------------------------------------------------------
export function remember(key, value) {
  try {
    if (value === null) localStorage.removeItem(`pp-${key}`);
    else localStorage.setItem(`pp-${key}`, value);
  } catch {
    // Depolama kapalıysa tercih yalnızca hatırlanmaz.
  }
}

export function recall(key) {
  try {
    return localStorage.getItem(`pp-${key}`);
  } catch {
    return null;
  }
}

const systemDark = matchMedia('(prefers-color-scheme: dark)');

/** Görünüm: 'sistem', 'acik' ya da 'koyu'. */
export const theme = () => recall('tema') ?? 'sistem';

export function applyTheme(choice = theme()) {
  remember('tema', choice === 'sistem' ? null : choice);
  const isDark = choice === 'koyu' || (choice === 'sistem' && systemDark.matches);
  document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', isDark ? '#1b3185' : '#1f3a93');
}

systemDark.addEventListener('change', () => applyTheme());
