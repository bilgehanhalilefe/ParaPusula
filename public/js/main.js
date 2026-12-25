/* Uygulamanın başlangıcı: oturum, ekran seçimi, alt menü ve servis çalışanı. */
import { applyTheme, isInstalled, watchInstallPrompt } from './core/device.js';
import { html, nothing, render } from './core/html.js';
import { refreshPush, setBadge } from './core/push.js';
import { startRouter } from './core/router.js';
import {
  closeToast, flushOutbox, invalidate, onUpdate, read, restoreSession, state, toast, update,
} from './core/store.js';
import { wasInterrupted } from './ocr/engine.js';
import { openNewEntry } from './sheets/entry.js';
import { icon } from './ui/parts.js';
import { sheets } from './ui/sheet.js';
import { stamp } from './ui/stamp.js';
import { aboutView, accountView, appearanceView, backupView } from './views/account.js';
import { analysisView } from './views/analysis.js';
import { categoriesView } from './views/categories.js';
import { insightsView } from './views/insights.js';
import { installView } from './views/install.js';
import { enterLedger, ledgerView } from './views/ledger.js';
import { menuView } from './views/menu.js';
import { enterNotices, noticesView } from './views/notices.js';
import { overviewView } from './views/overview.js';
import { planView } from './views/plan.js';
import { resetStatement, statementView } from './views/statement.js';
import { welcomeView } from './views/welcome.js';

// yol: [ekran, alt menüde işaretlenecek sekme, sekme adı]
const SCREENS = {
  ozet: [overviewView, 'ozet', 'Özet'],
  islemler: [ledgerView, 'islemler', 'İşlemler'],
  plan: [planView, 'plan', 'Plan'],
  menu: [menuView, 'menu', 'Menü'],
  analiz: [analysisView, 'menu', 'Analiz'],
  oneriler: [insightsView, 'menu', 'Öneriler'],
  bildirimler: [noticesView, 'menu', 'Bildirimler'],
  kategoriler: [categoriesView, 'menu', 'Kategoriler'],
  ekstre: [statementView, 'menu', 'Banka ekstresi'],
  yedek: [backupView, 'menu', 'Yedek yükle'],
  kur: [installView, 'menu', 'Telefona kur'],
  gorunum: [appearanceView, 'menu', 'Görünüm'],
  hesap: [accountView, 'menu', 'Hesap'],
  hakkinda: [aboutView, 'menu', 'Hakkında'],
};
const ENTER = { islemler: enterLedger, bildirimler: enterNotices, ekstre: resetStatement };

const root = document.querySelector('#app');
let lastScreen = '';

function tab(path, name, iconName, current) {
  const isCurrent = path === current;
  return html`<a class="tab" href="#/${path}" aria-current=${isCurrent ? 'page' : nothing}>
    ${icon(isCurrent ? `${iconName}-on` : iconName)}${name}
  </a>`;
}

const tabs = (current) => html`<nav class="tabs" aria-label="Ana bölümler">
  ${tab('ozet', 'Özet', 'compass', current)} ${tab('islemler', 'İşlemler', 'list', current)}
  <button class="tab tab-add" type="button" @click=${() => openNewEntry()}>
    <span class="tab-face">${icon('camera')}</span>Ekle
  </button>
  ${tab('plan', 'Plan', 'target', current)} ${tab('menu', 'Menü', 'menu', current)}
</nav>`;

const toastView = () =>
  state.toast
    ? html`<div class="toast" role="status">
        <p>${state.toast.text}</p>
        ${state.toast.action
          ? html`<button type="button" @click=${() => {
              const { run } = state.toast.action;
              closeToast();
              run();
            }}>${state.toast.action.label}</button>`
          : html`<button type="button" aria-label="Kapat" @click=${closeToast}>${icon('close')}</button>`}
      </div>`
    : nothing;

function draw() {
  if (state.session === null) return;
  root.querySelector(':scope > .booting')?.remove();
  if (state.session === false) {
    document.title = 'ParaPusula';
    render(html`${welcomeView()}${sheets()}${toastView()}`, root);
    return;
  }
  const { name, params } = state.route;
  const address = `${name}/${params}`;
  // Bildirimden "ekle" yoluyla gelinirse özetin üstünde kayıt formu açılır.
  const [screen, current, title] = SCREENS[name] ?? SCREENS.ozet;
  if (address !== lastScreen) {
    lastScreen = address;
    ENTER[name]?.();
    if (name === 'ekle') queueMicrotask(() => openNewEntry());
  }
  document.title = `${title} - ParaPusula`;
  render(html`<main class="with-tabs">${screen()}</main>${tabs(current)}${sheets()}${toastView()}${stamp()}`, root);
}

/** Uygulama öne gelince: bekleyenleri gönder, veriyi tazele. */
async function wake() {
  if (document.visibilityState !== 'visible' || !state.session) return;
  const notices = await flushOutbox();
  if (notices.length) toast(`${notices[0].title}. ${notices[0].body}`, { seconds: 8 });
  invalidate();
}

async function startServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  const registration = await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' });
  const offer = () => {
    // İlk kurulumda "yeni sürüm" denmez; yalnızca eskisi çalışırken yenisi inince söylenir.
    if (!registration.waiting || !navigator.serviceWorker.controller) return;
    toast('Yeni sürüm hazır.', {
      action: { label: 'Yenile', run: () => registration.waiting?.postMessage('hemen-gec') },
    });
  };
  offer();
  registration.addEventListener('updatefound', () => {
    registration.installing?.addEventListener('statechange', (event) => {
      if (event.target.state === 'installed') offer();
    });
  });
  let hadController = Boolean(navigator.serviceWorker.controller);
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (hadController) location.reload();
    hadController = true;
  });
  navigator.serviceWorker.addEventListener('message', (event) => {
    if (event.data?.type === 'open') location.hash = event.data.hash;
    if (event.data?.type === 'notice') invalidate();
  });
}

async function start() {
  applyTheme();
  onUpdate(draw);
  watchInstallPrompt(update);
  startRouter();
  addEventListener('online', wake);
  document.addEventListener('visibilitychange', wake);
  startServiceWorker().catch(() => {});
  await restoreSession();
  update();
  if (!state.session) return;
  read('categories');
  if (wasInterrupted()) {
    toast('Telefonun belleği yetmediği için okuma yarıda kaldı. Fişi yeniden çek, bu kez daha hafif okurum.', {
      seconds: 10,
    });
  }
  await wake();
  setBadge(state.session.unread);
  if (isInstalled()) refreshPush();
}

start();
