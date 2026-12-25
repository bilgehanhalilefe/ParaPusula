/* Bildirimler: gelenler, izin ve hangi bildirimlerin geleceği. */
import { request } from '../core/api.js';
import { relativeTime } from '../core/format.js';
import { html, nothing } from '../core/html.js';
import { disablePush, enablePush, pushStatus, setBadge } from '../core/push.js';
import { read, state, toast, update } from '../core/store.js';
import { switchRow } from '../ui/fields.js';
import { bar, empty, icon, offlineStrip, withData } from '../ui/parts.js';

const view = { status: null, isBusy: false, isMarked: false };
const ICONS = { budget: 'target', payment: 'calendar', deficit: 'warning', weekly: 'chart', daily: 'compass', inactive: 'receipt' };

export async function refreshStatus() {
  view.status = await pushStatus();
  update();
}

async function toggle(enable) {
  view.isBusy = true;
  update();
  try {
    if (enable) {
      view.status = await enablePush();
      if (view.status === 'on') {
        const { sent } = await request('POST', 'devices/test');
        toast(sent ? 'Bildirimler açıldı. Birazdan deneme bildirimi gelecek.' : 'Bildirimler açıldı.');
      }
    } else {
      await disablePush();
      view.status = 'off';
      toast('Bu telefonda bildirimler kapandı.');
    }
  } catch (error) {
    toast(error.message || 'Bildirim ayarı değiştirilemedi.');
    view.status = await pushStatus();
  }
  view.isBusy = false;
  update();
}

async function sendTest() {
  try {
    const { sent } = await request('POST', 'devices/test');
    toast(sent ? 'Deneme bildirimi gönderildi.' : 'Bildirim gönderilemedi. Kapatıp yeniden açmayı dene.');
  } catch (error) {
    toast(error.message);
  }
}

function permission() {
  const { status, isBusy } = view;
  if (status === null) return nothing;
  if (status === 'install') {
    return html`<div class="empty">
      <h2>Önce telefonuna kur</h2>
      <p class="lead">iPhone, bildirime yalnızca ana ekrana eklenmiş uygulamalarda izin veriyor.</p>
      <a class="button" href="#/kur">${icon('add-home')}Nasıl kurulur</a>
    </div>`;
  }
  if (status === 'missing') {
    return html`<div class="empty">
      <h2>Bu tarayıcıda bildirim yok</h2>
      <p class="lead">Uyarıları yine de bu ekranda görebilirsin. iPhone'da iOS 16.4 ya da üstü gerekiyor.</p>
    </div>`;
  }
  if (status === 'denied') {
    return html`<div class="empty">
      <h2>Bildirimler telefondan kapatılmış</h2>
      <p class="lead">Telefonunun Ayarlar uygulamasında Bildirimler bölümünden ParaPusula'yı bulup izin ver.</p>
    </div>`;
  }
  if (status === 'on') {
    return html`<div class="rows field">
      ${switchRow('Bu telefona gelsin', 'Uygulama kapalıyken de haber verir', true, () => toggle(false))}
      <button class="row" type="button" @click=${sendTest}>
        ${icon('bell')}<span class="row-text"><b>Deneme bildirimi gönder</b></span>${icon('right', 'chevron')}
      </button>
    </div>`;
  }
  return html`<div class="empty">
    <h2>Limitine yaklaşınca haber vereyim</h2>
    <p class="lead">Uygulama kapalıyken de limit uyarısı ve yaklaşan ödemeler telefonuna gelsin.</p>
    <button class="button" type="button" ?disabled=${isBusy} @click=${() => toggle(true)}>
      ${icon('bell')}${isBusy ? 'Açılıyor' : 'Bildirimleri aç'}
    </button>
  </div>`;
}

async function setKind(id, enabled) {
  const { kinds } = state.session;
  const next = kinds.map((kind) => (kind.id === id ? { ...kind, enabled } : kind));
  const before = state.session;
  state.session = { ...before, kinds: next };
  update();
  try {
    await request('PUT', 'notices/kinds', { kinds: next.filter((kind) => kind.enabled).map((kind) => kind.id) });
  } catch (error) {
    state.session = before;
    toast(error.message);
  }
}

/** Ekran görülünce bildirimler okunmuş sayılır. */
function markRead(items) {
  if (view.isMarked || !items.some((item) => !item.is_read)) return;
  view.isMarked = true;
  setTimeout(async () => {
    try {
      await request('POST', 'notices/read');
      state.session = { ...state.session, unread: 0 };
      const overview = read('overview');
      if (overview.data) overview.data = { ...overview.data, unread: 0 };
      setBadge(0);
      update();
    } catch {
      view.isMarked = false;
    }
  }, 800);
}

export function enterNotices() {
  view.isMarked = false;
  refreshStatus();
}

export function noticesView() {
  return html`${bar('Bildirimler', { back: 'ozet' })}${offlineStrip()}
    <section class="section">${permission()}</section>
    ${withData(read('notices'), ({ items }) => {
      markRead(items);
      return html`<section class="section">
        <h2>Gelenler</h2>
        ${items.length
          ? html`<ul class="ledger">
              ${items.map((item) => html`<li><a class="note ${item.is_read ? '' : 'is-info'}" href="#/${item.target}">
                ${icon(ICONS[item.kind] ?? 'bell')}
                <div>
                  <h3>${item.title}</h3>
                  <p>${item.body}</p>
                  <p>${relativeTime(item.created_at)}</p>
                </div>
              </a></li>`)}
            </ul>`
          : html`<p class="lead">Henüz bildirim yok.</p>`}
      </section>`;
    })}
    <section class="section">
      <h2>Hangileri gelsin</h2>
      <div class="rows">
        ${state.session.kinds.map((kind) => switchRow(kind.label, kind.explanation, kind.enabled, (enabled) => setKind(kind.id, enabled)))}
      </div>
    </section>`;
}
