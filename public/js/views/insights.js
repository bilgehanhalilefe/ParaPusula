/* Öneriler: 15 kuralın bu ay için söyledikleri. */
import { monthName } from '../core/format.js';
import { html } from '../core/html.js';
import { read } from '../core/store.js';
import { bar, empty, insightNote, offlineStrip, withData } from '../ui/parts.js';

export function insightsView() {
  return html`${bar('Öneriler', { back: 'menu' })}${offlineStrip()}
    ${withData(read('insights'), (data) => html`<section class="section">
      ${data.items.length
        ? html`<h2>${monthName(data.month)}</h2>
            <ul class="ledger">${data.items.map(insightNote)}</ul>
            <p class="field-hint">Öneriler sabit kurallarla, yalnızca kendi kayıtlarına bakarak hesaplanır.</p>`
        : empty('Şimdilik önerim yok', 'Birkaç hafta kayıt girince neyi fark ettiğimi burada yazarım.')}
    </section>`)}`;
}
