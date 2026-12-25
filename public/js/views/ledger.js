/* İşlemler: ayın defteri ve bütün aylarda arama. */
import { get, OfflineError } from '../core/api.js';
import { addMonths, lira, money, monthName, today } from '../core/format.js';
import { html, live, nothing, repeat } from '../core/html.js';
import { category, categories, read, state, toast, update } from '../core/store.js';
import { lastSaved, openEntry, openNewEntry } from '../sheets/entry.js';
import { barButton, empty, entryRow, icon, offlineStrip, withData } from '../ui/parts.js';
import { segments } from '../ui/fields.js';

const view = { month: today().slice(0, 7), kind: 'all', category: '', isSearching: false, query: '', found: null };
let searchTimer = 0;

/** Ekrana "#/islemler/2026-02" ile gelindiyse o ay açılır. */
export function enterLedger() {
  const [month] = state.route.params;
  if (/^\d{4}-\d{2}$/.test(month ?? '')) Object.assign(view, { month, isSearching: false });
}

function setMonth(month) {
  view.month = month;
  scrollTo(0, 0);
  update();
}

function search(text) {
  view.query = text;
  clearTimeout(searchTimer);
  if (text.trim().length < 2) {
    view.found = null;
    update();
    return;
  }
  searchTimer = setTimeout(async () => {
    try {
      const found = await get(`transactions/search?q=${encodeURIComponent(text.trim())}`);
      if (view.query === text) view.found = found;
    } catch (error) {
      toast(error instanceof OfflineError ? 'Arama için internet gerekiyor.' : error.message);
    }
    update();
  }, 300);
}

function toggleSearch() {
  Object.assign(view, { isSearching: !view.isSearching, query: '', found: null });
  update();
  if (view.isSearching) queueMicrotask(() => document.querySelector('#arama')?.focus());
}

function list(items) {
  return html`<ol class="ledger">
    ${repeat(items, (item) => item.id, (item, index) =>
      entryRow(item, {
        showDate: items[index - 1]?.date !== item.date,
        isNew: item.id === lastSaved.id,
        onClick: () => openEntry(item),
      }),
    )}
  </ol>`;
}

/** Arama sonuçları birkaç aya yayılır; her ayın başına adı yazılır. */
function searchResults() {
  if (!view.found) {
    return html`<p class="section muted">Mağaza, açıklama ya da kategori yaz. Bütün aylarda aranır.</p>`;
  }
  const { items, count, expense } = view.found;
  if (!count) return html`<div class="section">${empty('Sonuç yok', `“${view.query}” geçen bir kayıt bulunamadı.`)}</div>`;
  const months = [...new Set(items.map((item) => item.date.slice(0, 7)))];
  return html`<p class="section" role="status">${count} kayıt, toplam harcama <b>${money(expense)}</b></p>
    ${months.map((month) => html`<section class="section">
      <h2>${monthName(month)}</h2>
      ${list(items.filter((item) => item.date.startsWith(month)))}
    </section>`)}`;
}

function filterBar(data) {
  const used = new Set(data.items.map((item) => item.category_id));
  const options = categories().filter((item) => used.has(item.id));
  return html`<div class="filters">
    ${segments('Tür', [['all', 'Hepsi'], ['expense', 'Harcama'], ['income', 'Gelir']], view.kind, (kind) => {
      view.kind = kind;
    })}
    ${options.length > 1
      ? html`<select class="input" aria-label="Kategoriye göre süz" @change=${(event) => {
          view.category = event.target.value;
          update();
        }}>
          <option value="" .selected=${live(view.category === '')}>Bütün kategoriler</option>
          ${options.map((item) => html`<option value=${item.id} .selected=${live(view.category === item.id)}>${item.name}</option>`)}
        </select>`
      : nothing}
  </div>`;
}

function monthBody(data) {
  const waiting = state.outbox
    .filter((item) => item.date.startsWith(view.month))
    .map((item) => ({ ...item, waiting: true }));
  const items = [...waiting, ...data.items]
    .filter((item) => view.kind === 'all' || item.kind === view.kind)
    .filter((item) => !view.category || item.category_id === view.category);
  if (!data.items.length && !waiting.length) {
    return html`<div class="section">
      ${empty(
        `${monthName(view.month)} boş`,
        'Bu ay için kayıt yok. Fişini çek ya da tutarı elle yaz.',
        html`<button class="button" type="button" @click=${() => openNewEntry()}>${icon('plus')}Kayıt ekle</button>`,
      )}
    </div>`;
  }
  const { income, expense, net } = data.totals;
  return html`
    <dl class="totals">
      <div><dt>Gelir</dt><dd class="figure">${lira(income)}</dd></div>
      <div><dt>Harcama</dt><dd class="figure">${lira(expense)}</dd></div>
      <div><dt>${net < 0 ? 'Açık' : 'Kalan'}</dt><dd class="figure ${net < 0 ? 'minus' : ''}">${lira(net)}</dd></div>
    </dl>
    ${filterBar(data)}
    <div class="page-pad">
      ${items.length
        ? list(items)
        : empty('Eşleşen kayıt yok', `Bu ay ${view.category ? category(view.category).name : ''} için böyle bir kayıt bulunmuyor.`)}
    </div>
  `;
}

export function ledgerView() {
  const current = today().slice(0, 7);
  const header = view.isSearching
    ? html`<header class="bar on-cover">
        <input
          id="arama"
          class="bar-search"
          type="search"
          placeholder="Ara"
          aria-label="Kayıtlarda ara"
          enterkeyhint="search"
          autocomplete="off"
          .value=${live(view.query)}
          @input=${(event) => search(event.target.value)}
        />
        ${barButton('close', 'Aramayı kapat', toggleSearch)}
      </header>`
    : html`<header class="bar on-cover">
        <div class="month-bar">
          ${barButton('left', 'Önceki ay', () => setMonth(addMonths(view.month, -1)))}
          <h1 aria-live="polite">${monthName(view.month)}</h1>
          ${barButton('right', 'Sonraki ay', () => setMonth(addMonths(view.month, 1)), view.month >= current)}
        </div>
        ${barButton('search', 'Ara', toggleSearch)}
      </header>`;
  return html`${header}${offlineStrip()}
    ${view.isSearching ? searchResults() : withData(read(`transactions?month=${view.month}`), monthBody)}`;
}
