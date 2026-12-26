/* Özet: bugün ne kadar harcanabilir, rota nasıl, neye dikkat etmeli. */
import { isInstalled, isIos, recall, remember } from '../core/device.js';
import { amount, lira, money, monthName, wholeLira } from '../core/format.js';
import { html, nothing } from '../core/html.js';
import { read, state, update } from '../core/store.js';
import { openEntry, openNewEntry } from '../sheets/entry.js';
import { openLimit } from '../sheets/limits.js';
import {
  bellLink, dial, entryRow, icon, insightNote, limitRow, offlineStrip, withData,
} from '../ui/parts.js';

/** Beş haneli tutar pusulaya değmesin diye biraz küçük yazılır. */
const figure = (text) => html`<strong class="today-figure ${text.length > 7 ? 'is-long' : ''}">${text}</strong>`;

function headline(data) {
  const { allowance } = data;
  if (!data.forecast.income) {
    return html`<p class="today"><span class="today-text">Günlük payını hesaplamam için bu ayki gelirini yaz.</span></p>
      <button class="button on-blue" type="button" @click=${() => openNewEntry('income')}>
        ${icon('plus')}Gelir ekle
      </button>`;
  }
  if (allowance.is_exhausted) {
    return html`<p class="today">
      <span class="today-text">Bu ay için harcanacak para kalmadı.</span>
    </p>`;
  }
  if (allowance.left_today < 0) {
    return html`<p class="today is-over">
      Bugünkü payından
      ${figure(lira(-allowance.left_today))}
      <span class="today-text">${icon('warning')}fazla harcadın</span>
    </p>`;
  }
  return html`<p class="today">
    Bugün
    ${figure(wholeLira(allowance.left_today))}
    <span class="today-text">daha harcayabilirsin</span>
  </p>`;
}

function course({ forecast, pace }) {
  if (!forecast.income) return nothing;
  const end = forecast.net < 0
    ? html`Bu gidişle ay sonunda <strong>${lira(-forecast.net)} açık</strong> çıkıyor.`
    : html`Bu gidişle ay sonunda <strong>${lira(forecast.net)}</strong> kalıyor.`;
  return html`<p class="course"><strong>${pace.verdict}.</strong> ${end}</p>`;
}

function monthStatement({ summary }) {
  return html`<section class="section">
    <div class="section-head">
      <h2>Bu ay</h2>
      <a class="more" href="#/analiz">Analiz</a>
    </div>
    <dl class="statement">
      <div><dt>Gelir</dt><dd class="figure">${amount(summary.income)}</dd></div>
      <div><dt>Harcama</dt><dd class="figure">${amount(-summary.expense)}</dd></div>
      <div class="result">
        <dt>${summary.net < 0 ? 'Açık' : 'Kalan'}</dt>
        <dd class="figure ${summary.net < 0 ? 'minus' : ''}">${money(summary.net)}</dd>
      </div>
    </dl>
  </section>`;
}

function limits({ budgets }) {
  if (!budgets.length) return nothing;
  return html`<section class="section">
    <div class="section-head">
      <h2>Limitler</h2>
      <a class="more" href="#/plan/limitler">Hepsi</a>
    </div>
    <div class="ledger">${budgets.slice(0, 3).map((status) => limitRow(status, () => openLimit(status.category_id)))}</div>
  </section>`;
}

function upcoming({ upcoming: items }) {
  if (!items.length) return nothing;
  return html`<section class="section">
    <div class="section-head">
      <h2>İki hafta içinde</h2>
      <a class="more" href="#/plan/duzenli">Düzenli ödemeler</a>
    </div>
    <ol class="ledger">
      ${items.slice(0, 4).map((item, index, shown) =>
        entryRow(
          { ...item, description: item.name, source: '' },
          { showDate: shown[index - 1]?.date !== item.date, onClick: () => { location.hash = '#/plan/duzenli'; } },
        ),
      )}
    </ol>
  </section>`;
}

function insights({ insights: items, insight_count: count }) {
  if (!items.length) return nothing;
  return html`<section class="section">
    <div class="section-head">
      <h2>Dikkatini çekerim</h2>
      ${count > items.length ? html`<a class="more" href="#/oneriler">${count} önerinin hepsi</a>` : nothing}
    </div>
    <ul class="ledger">${items.map(insightNote)}</ul>
  </section>`;
}

function recent({ recent: items }) {
  const all = [...state.outbox.map((item) => ({ ...item, waiting: true })), ...items].slice(0, 6);
  if (!all.length) return nothing;
  return html`<section class="section">
    <div class="section-head">
      <h2>Son kayıtlar</h2>
      <a class="more" href="#/islemler">Defterin tamamı</a>
    </div>
    <ol class="ledger">
      ${all.map((item, index) =>
        entryRow(item, { showDate: all[index - 1]?.date !== item.date, onClick: () => openEntry(item) }),
      )}
    </ol>
  </section>`;
}

/** Yeni hesapta ne yapılacağını gösteren kısa liste; biten adımlar işaretlenir. */
function firstSteps(data) {
  if (state.session.is_demo || recall('adimlar') === 'bitti') return nothing;
  const steps = [
    { done: data.forecast.income > 0, icon: 'cash', title: 'Bu ayki gelirini yaz', text: 'Burs, harçlık, maaş', run: () => openNewEntry('income') },
    { done: data.has_transactions && data.summary.expense > 0, icon: 'camera', title: 'İlk fişini çek', text: 'Tutarı ve tarihi kendisi bulur', run: () => openNewEntry() },
    { done: data.budgets.length > 0, icon: 'target', title: 'Bir limit koy', text: 'Yaklaşınca haber vereyim', run: () => { location.hash = '#/plan/limitler'; } },
    { done: isInstalled(), icon: 'phone', title: 'Telefonuna kur', text: isIos ? 'Bildirimler ancak böyle gelir' : 'Ana ekrandan tek dokunuşla açılır', run: () => { location.hash = '#/kur'; } },
  ];
  const left = steps.filter((step) => !step.done);
  if (!left.length) {
    remember('adimlar', 'bitti');
    return nothing;
  }
  return html`<section class="section">
    <div class="section-head">
      <h2>Başlarken</h2>
      <button class="more" type="button" @click=${() => { remember('adimlar', 'bitti'); update(); }}>Gizle</button>
    </div>
    <div class="rows">
      ${left.map((step) => html`<button class="row" type="button" @click=${step.run}>
        ${icon(step.icon)}<span class="row-text"><b>${step.title}</b><span>${step.text}</span></span>${icon('right', 'chevron')}
      </button>`)}
    </div>
  </section>`;
}

export function overviewView() {
  const entry = read('overview');
  const { data } = entry;
  return html`
    <section class="cover on-cover">
      ${dial(data?.pace.deviation ?? null)}
      <div class="cover-top">
        <h1>${data ? monthName(data.month) : 'ParaPusula'}</h1>
        ${bellLink(data?.unread ?? state.session.unread)}
      </div>
      ${data ? html`${headline(data)} ${course(data)}` : html`<p class="today"><span class="today-text">Defterin açılıyor</span></p>`}
    </section>
    ${offlineStrip()}
    ${withData(entry, (ready) => html`
      ${firstSteps(ready)} ${monthStatement(ready)} ${limits(ready)} ${insights(ready)}
      ${upcoming(ready)} ${recent(ready)}
    `)}
  `;
}

