/* Grafikler (SVG). Sütuna dokununca değeri grafiğin üstündeki satırda yazar. */
import { lira, monthName, monthShort, WEEKDAYS } from '../core/format.js';
import { html, svg } from '../core/html.js';
import { update } from '../core/store.js';

const WIDTH = 350;

/** Üst sınırı yuvarlak bir sayıya çıkarır: 7340 → 8000. */
function niceMax(value) {
  if (value <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  return [1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((step) => step * power >= value) * power;
}

const short = (lirasi) => (lirasi >= 10000 ? `${String(Math.round(lirasi / 100) / 10).replace('.', ',')} bin` : String(Math.round(lirasi)));

/** Ucu yuvarlak, tabanı düz sütun. */
function column(x, y, width, height, className) {
  if (height <= 0) return svg``;
  const radius = Math.min(4, width / 2, height);
  return svg`<path class=${className} d="M${x} ${y + height}V${y + radius}q0 ${-radius} ${radius} ${-radius}h${width - 2 * radius}q${radius} 0 ${radius} ${radius}V${y + height}Z"/>`;
}

const chosen = { month: null, weekday: null };

/** Altı ayın geliri ve harcaması. */
export function monthsChart(series) {
  const height = 168;
  const plot = { left: 44, right: WIDTH, top: 10, bottom: height - 24 };
  const top = niceMax(Math.max(...series.flatMap((item) => [item.income, item.expense])) / 100);
  const scale = (kurus) => ((kurus / 100 / top) * (plot.bottom - plot.top)) || 0;
  const slot = (plot.right - plot.left) / series.length;
  const width = Math.min(18, slot / 2 - 5);
  const picked = series.find((item) => item.month === chosen.month) ?? series.at(-1);
  return html`
    <p class="readout" aria-live="polite">
      <b>${monthName(picked.month)}</b>: gelir <b class="figure">${lira(picked.income)}</b>, harcama
      <b class="figure">${lira(picked.expense)}</b>
    </p>
    <svg class="chart" viewBox="0 0 ${WIDTH} ${height}" role="group" aria-label="Son altı ayın geliri ve harcaması">
      ${[0.5, 1].map((part) => {
        const y = plot.bottom - part * (plot.bottom - plot.top);
        return svg`<line class="grid" x1=${plot.left} x2=${plot.right} y1=${y} y2=${y}/>
          <text x=${plot.left - 8} y=${y + 4} text-anchor="end">${short(top * part)}</text>`;
      })}
      <line class="base" x1=${plot.left} x2=${plot.right} y1=${plot.bottom} y2=${plot.bottom} />
      ${series.map((item, index) => {
        const middle = plot.left + slot * (index + 0.5);
        const isPicked = item.month === picked.month;
        const tone = isPicked ? '' : ' faded';
        const income = scale(item.income);
        const expense = scale(item.expense);
        return svg`<g>
          ${column(middle - width - 1, plot.bottom - income, width, income, `b${tone}`)}
          ${column(middle + 1, plot.bottom - expense, width, expense, `a${tone}`)}
          <text class=${isPicked ? 'value' : ''} x=${middle} y=${height - 6} text-anchor="middle">${monthShort(item.month)}</text>
          <rect class="hit" x=${middle - slot / 2} y="0" width=${slot} height=${height} role="button" tabindex="0"
            aria-label="${monthName(item.month)}: gelir ${lira(item.income)}, harcama ${lira(item.expense)}"
            @click=${() => { chosen.month = item.month; update(); }}
            @keydown=${(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); chosen.month = item.month; update(); } }}/>
        </g>`;
      })}
    </svg>
    <p class="legend"><span class="b">Gelir</span><span class="a">Harcama</span></p>
  `;
}

/** Haftanın günlerine göre ortalama harcama. */
export function weekdayChart(days) {
  const height = 132;
  const bottom = height - 24;
  const top = Math.max(...days.map((day) => day.average), 1);
  const slot = WIDTH / 7;
  const highest = days.reduce((best, day) => (day.average > best.average ? day : best), days[0]);
  const picked = days.find((day) => day.weekday === chosen.weekday) ?? highest;
  const names = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'];
  return html`
    <p class="readout" aria-live="polite">
      <b>${names[picked.weekday]}</b> günleri ortalama <b class="figure">${lira(picked.average)}</b>${picked === highest ? ', en pahalı günün' : ''}
    </p>
    <svg class="chart" viewBox="0 0 ${WIDTH} ${height}" role="group" aria-label="Haftanın günlerine göre ortalama harcama">
      <line class="base" x1="0" x2=${WIDTH} y1=${bottom} y2=${bottom} />
      ${days.map((day, index) => {
        const tall = (day.average / top) * (bottom - 8);
        const middle = slot * (index + 0.5);
        const isPicked = day === picked;
        return svg`<g>
          ${column(middle - 12, bottom - tall, 24, tall, `a${isPicked ? '' : ' faded'}`)}
          <text class=${isPicked ? 'value' : ''} x=${middle} y=${height - 6} text-anchor="middle">${WEEKDAYS[day.weekday]}</text>
          <rect class="hit" x=${middle - slot / 2} y="0" width=${slot} height=${height} role="button" tabindex="0"
            aria-label="${names[day.weekday]}: ortalama ${lira(day.average)}"
            @click=${() => { chosen.weekday = day.weekday; update(); }}
            @keydown=${(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); chosen.weekday = day.weekday; update(); } }}/>
        </g>`;
      })}
    </svg>
  `;
}
