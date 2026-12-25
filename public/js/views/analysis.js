/* Analiz: para nereye gitti, geçen aya göre ne değişti. */
import { addMonths, amount, lira, money, monthName, percent, percentOf, today } from '../core/format.js';
import { saveFile } from '../core/files.js';
import { html, nothing, vars } from '../core/html.js';
import { category, read, update } from '../core/store.js';
import { openEntry } from '../sheets/entry.js';
import { monthsChart, weekdayChart } from '../ui/charts.js';
import { bar, barButton, categoryIcon, empty, entryRow, icon, offlineStrip, withData } from '../ui/parts.js';

const view = { month: today().slice(0, 7) };

function setMonth(month) {
  view.month = month;
  scrollTo(0, 0);
  update();
}

function comparison(data) {
  const { previous, summary, is_current: isCurrent } = data;
  if (!previous.expense) return nothing;
  const gap = summary.expense - previous.expense;
  const when = isCurrent
    ? `${monthName(previous.month, { withYear: false })} ayının aynı gününe göre`
    : `${monthName(previous.month, { withYear: false })} ayına göre`;
  if (Math.abs(gap) < 100) return html`<p class="field-hint">${when} harcaman aynı.</p>`;
  return html`<p class="field-hint">${when} <b>${lira(Math.abs(gap))} ${gap > 0 ? 'fazla' : 'az'}</b> harcadın.</p>`;
}

function changeText(item) {
  const share = `Harcamanın ${percentOf(item.share)}`;
  if (item.is_new) return `${share}, geçen ay yoktu`;
  if (item.change === null || Math.abs(item.change) < 0.03) return share;
  return `${share}, geçen aydan ${percent(Math.abs(item.change))} ${item.change > 0 ? 'fazla' : 'az'}`;
}

function shares(data) {
  const largest = data.categories[0]?.amount ?? 1;
  return html`<section class="section">
    <h2>Para nereye gitti</h2>
    <ul class="ledger">
      ${data.categories.map((item) => html`<li class="share">
        <span class="share-head">
          <span class="limit-name">${categoryIcon(item.category_id)}${category(item.category_id).name}</span>
          <b class="figure">${amount(item.amount)}</b>
        </span>
        <div class="share-bar" ${vars({ '--fill': `${(item.amount / largest) * 100}%` })}></div>
        <span class="share-note">${changeText(item)}</span>
      </li>`)}
    </ul>
  </section>`;
}

function body(data) {
  if (!data.summary.expense && !data.summary.income) {
    return html`<div class="section">${empty(`${monthName(data.month)} boş`, 'Bu ay için incelenecek kayıt yok.')}</div>`;
  }
  const unusual = new Map(data.unusual.map((item) => [item.transaction_id, item.median]));
  return html`
    <section class="section">
      <dl class="statement">
        <div><dt>Gelir</dt><dd class="figure">${amount(data.summary.income)}</dd></div>
        <div><dt>Harcama</dt><dd class="figure">${amount(-data.summary.expense)}</dd></div>
        <div class="result">
          <dt>${data.summary.net < 0 ? 'Açık' : 'Kalan'}</dt>
          <dd class="figure ${data.summary.net < 0 ? 'minus' : ''}">${money(data.summary.net)}</dd>
        </div>
      </dl>
      ${comparison(data)}
    </section>
    ${data.categories.length ? shares(data) : nothing}
    <section class="section">
      <h2>Son altı ay</h2>
      ${monthsChart(data.series)}
    </section>
    <section class="section">
      <h2>Haftanın günleri</h2>
      ${weekdayChart(data.weekdays)}
      <p class="field-hint">Son üç ayın ortalaması. Düzenli ödemeler ve tek seferlik büyük harcamalar katılmadı.</p>
    </section>
    ${data.top.length
      ? html`<section class="section">
          <h2>En büyük harcamalar</h2>
          <ol class="ledger">
            ${data.top.map((item, index) => entryRow(item, {
              showDate: data.top[index - 1]?.date !== item.date,
              onClick: () => openEntry(item),
            }))}
          </ol>
          ${data.top.filter((item) => unusual.has(item.id)).map((item) => html`<p class="limit-state is-warning">
            ${icon('warning')}${item.description || category(item.category_id).name}: bu kategoride olağan harcaman ${lira(unusual.get(item.id))}
          </p>`)}
        </section>`
      : nothing}
    ${data.is_current && data.next_month.has_enough_data
      ? html`<section class="section">
          <h2>${monthName(data.next_month.month)} tahmini</h2>
          <p class="lead">Son aylardaki gidişine göre yaklaşık <b>${lira(data.next_month.total)}</b> harcarsın.</p>
        </section>`
      : nothing}
    <div class="section pair">
      <a class="button is-quiet" href="#/oneriler">${icon('bulb')}Öneriler</a>
      <a class="button is-quiet" href="/api/report?month=${data.month}" target="_blank" rel="noopener" @click=${saveFile}>${icon('pdf')}PDF rapor</a>
    </div>
  `;
}

export function analysisView() {
  const current = today().slice(0, 7);
  return html`${bar('Analiz', { back: 'menu' })}${offlineStrip()}
    <div class="month-row">
      ${barButton('left', 'Önceki ay', () => setMonth(addMonths(view.month, -1)))}
      <h2 aria-live="polite">${monthName(view.month)}</h2>
      ${barButton('right', 'Sonraki ay', () => setMonth(addMonths(view.month, 1)), view.month >= current)}
    </div>
    ${withData(read(`analysis?month=${view.month}`), body)}`;
}
