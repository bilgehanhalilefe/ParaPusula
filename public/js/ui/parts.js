/* Ekranların ortak parçaları. */
import { OfflineError } from '../core/api.js';
import { amount, money, percent, weekdayShort } from '../core/format.js';
import { html, nothing, svg, vars } from '../core/html.js';
import { category, invalidate, state } from '../core/store.js';

const CATEGORY_ICONS = new Set([
  'market', 'yemek_kafe', 'ulasim', 'kira_yurt', 'faturalar', 'abonelikler', 'egitim', 'saglik',
  'giyim', 'eglence', 'teknoloji', 'kisisel_bakim', 'diger', 'burs_kyk', 'harclik', 'maas',
  'serbest_is', 'diger_gelir',
]);

export const icon = (name, extra = '') =>
  html`<svg class="icon ${extra}" aria-hidden="true"><use href="/img/icons.svg#${name}"></use></svg>`;

/** Kategorinin simgesi; kullanıcının kendi eklediği kategoride etiket simgesi kullanılır. */
export function categoryIcon(id, { colored = true } = {}) {
  const name = `cat-${CATEGORY_ICONS.has(id) ? id : 'ozel'}`;
  return colored
    ? html`<svg class="icon" aria-hidden="true" ${vars({ color: category(id).color })}>
        <use href="/img/icons.svg#${name}"></use>
      </svg>`
    : icon(name);
}

// ---------------------------------------------------------------------------
// Üst çubuk
// ---------------------------------------------------------------------------
export function bar(title, { back = null, actions = nothing } = {}) {
  return html`<header class="bar on-cover ${back ? 'has-back' : ''}">
    ${back
      ? html`<a class="bar-button" href="#/${back}" aria-label="Geri">${icon('left')}</a>`
      : nothing}
    <h1>${title}</h1>
    ${actions}
  </header>`;
}

export const barButton = (name, label, onClick, disabled = false) =>
  html`<button class="bar-button" type="button" aria-label=${label} ?disabled=${disabled} @click=${onClick}>
    ${icon(name)}
  </button>`;

export function bellLink(unread) {
  const label = unread ? `Bildirimler, ${unread} yeni` : 'Bildirimler';
  return html`<a class="bar-button" href="#/bildirimler" aria-label=${label}>
    ${icon('bell')}${unread ? html`<span class="badge" aria-hidden="true">${Math.min(unread, 99)}</span>` : nothing}
  </a>`;
}

// ---------------------------------------------------------------------------
// Defter satırı
// ---------------------------------------------------------------------------
const NOTES = { receipt: 'fiş', recurring: 'düzenli', import: 'ekstre' };

/** Gelir "+", gider "−" ile yazılır; gider kırmızı değil, yalnızca açık kırmızıdır. */
export const signed = (item) =>
  html`<span class="figure">${item.kind === 'income' ? '+' : '−'}${amount(item.amount)}</span>`;

export function entryRow(item, { showDate = true, onClick, isNew = false } = {}) {
  const { name } = category(item.category_id);
  const title = item.description || name;
  const notes = item.problem
    ? `kaydedilemedi: ${item.problem}`
    : item.waiting
      ? 'gönderilmeyi bekliyor'
      : [title === name ? '' : name, NOTES[item.source]].filter(Boolean).join(', ');
  return html`<li>
    <button type="button" class="entry ${isNew ? 'is-new' : ''}" @click=${onClick}>
      <span class="entry-date">
        ${showDate
          ? html`<b>${Number(item.date.slice(8))}</b><span>${weekdayShort(item.date)}</span>`
          : html`<span class="hidden-label">${Number(item.date.slice(8))}</span>`}
      </span>
      <span class="entry-body">
        <span class="entry-title">${title}</span>
        <span class="entry-note">
          ${item.waiting ? icon('clock') : categoryIcon(item.category_id)}<span>${notes}</span>
        </span>
      </span>
      <span class="entry-amount">${signed(item)}</span>
    </button>
  </li>`;
}

// ---------------------------------------------------------------------------
// Limit çubuğu
// ---------------------------------------------------------------------------
export function limitState(status) {
  if (status.level === 'over') {
    return html`<span class="limit-state is-over">
      ${icon('warning')}Limitin ${money(status.spent - status.limit)} üstünde
    </span>`;
  }
  if (status.level === 'warning') {
    return html`<span class="limit-state is-warning">
      ${icon('warning')}${percent(status.ratio)} doldu, ${money(status.limit - status.spent)} kaldı
    </span>`;
  }
  return nothing;
}

export function meter(status) {
  const isOver = status.level === 'over';
  const fill = isOver ? 100 : Math.min(100, status.ratio * 100);
  return html`<div class="meter ${isOver ? 'is-over' : status.level === 'warning' ? 'is-warning' : ''}">
    <div class="meter-fill" ${vars({ '--fill': `${fill}%` })}></div>
    ${isOver
      ? html`<span class="meter-mark" ${vars({ '--at': `${(status.limit / status.spent) * 100}%` })}></span>`
      : nothing}
  </div>`;
}

export function limitRow(status, onClick) {
  return html`<button type="button" class="limit" @click=${onClick}>
    <span class="limit-head">
      <span class="limit-name">${categoryIcon(status.category_id)}${category(status.category_id).name}</span>
      <span class="limit-sum figure"><b>${amount(status.spent)}</b> / ${amount(status.limit)}</span>
    </span>
    ${meter(status)}${limitState(status)}
  </button>`;
}

// ---------------------------------------------------------------------------
// Öneri
// ---------------------------------------------------------------------------
const NOTE_ICONS = { critical: 'warning', warning: 'warning', info: 'bulb', positive: 'thumbs' };

export const insightNote = (insight) => html`<li class="note is-${insight.severity}">
  ${icon(NOTE_ICONS[insight.severity])}
  <div>
    <h3>${insight.title}</h3>
    <p>${insight.message}</p>
  </div>
</li>`;

// ---------------------------------------------------------------------------
// Boş, yüklenen ve hatalı ekran
// ---------------------------------------------------------------------------
export const empty = (title, text, action = nothing) =>
  html`<div class="empty">
    <h2>${title}</h2>
    <p class="lead">${text}</p>
    ${action}
  </div>`;

/** Veri yoksa nedenini söyler; varsa ekranı çizer. */
export function withData(entry, draw) {
  if (entry.data) return draw(entry.data);
  if (!entry.error) return html`<p class="section muted" role="status">Yükleniyor…</p>`;
  const isOffline = entry.error instanceof OfflineError;
  return html`<div class="section">
    ${empty(
      isOffline ? 'İnternet yok' : 'Açılamadı',
      isOffline
        ? 'Bu ekran daha önce açılmadığı için telefonda kayıtlı değil. Bağlanınca kendiliğinden gelir.'
        : entry.error.message,
      html`<button class="button is-quiet" type="button" @click=${invalidate}>Yeniden dene</button>`,
    )}
  </div>`;
}

export const offlineStrip = () =>
  state.offline && state.session
    ? html`<div class="strip" role="status">
        ${icon('offline')}<span>${navigator.onLine ? 'Sunucuya ulaşılamıyor.' : 'İnternet yok.'} Son görülen kayıtlar gösteriliyor.</span>
      </div>`
    : nothing;

// ---------------------------------------------------------------------------
// Pusula
// ---------------------------------------------------------------------------
/** İbre: plandan sapma 0 ise yukarıyı gösterir; hızlı harcadıkça sağa yatar. */
export function dial(deviation) {
  // 32 dereceden sonra ibrenin ucu ekranın kenarına değer.
  const turn = Math.max(-32, Math.min(32, (deviation ?? 0) * 150));
  return html`<div class="dial" aria-hidden="true">
    <img class="dial-rose" src="/img/rosette.svg" alt="" width="304" height="304" />
    <svg class="dial-needle" viewBox="-160 -160 320 320" ${vars({ '--turn': `${turn}deg` })}>
      ${svg`<path d="M0 -104 15 0H-15Z" fill="#fff"/><path d="M0 78 15 0H-15Z" fill="#93a8e8"/>
        <circle r="6.5" fill="#1f3a93"/>`}
    </svg>
    <svg class="dial-needle is-fixed" viewBox="-160 -160 320 320">
      ${svg`<path d="M0 -136 9 -157H-9Z" fill="#ff8c9b"/>`}
    </svg>
  </div>`;
}
