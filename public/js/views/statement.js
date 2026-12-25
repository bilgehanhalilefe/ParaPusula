/* Banka ekstresi yükleme: dosya seç, satırları gözden geçir, ekle. */
import { amount, dayMonth } from '../core/format.js';
import { html, live, nothing } from '../core/html.js';
import { go } from '../core/router.js';
import { categories, change, toast, update } from '../core/store.js';
import { bar, icon } from '../ui/parts.js';
import { errorBox } from '../ui/sheet.js';

const view = { rows: null, error: '', isBusy: false, name: '' };

export function resetStatement() {
  Object.assign(view, { rows: null, error: '', isBusy: false, name: '' });
}

async function choose(event) {
  const [file] = event.target.files;
  event.target.value = '';
  if (!file) return;
  Object.assign(view, { isBusy: true, error: '', name: file.name });
  update();
  try {
    const { rows } = await change('POST', 'statements/preview', file, { 'X-File-Name': encodeURIComponent(file.name) });
    view.rows = rows;
  } catch (error) {
    view.error = error.message;
  }
  view.isBusy = false;
  update();
}

async function commit() {
  view.isBusy = true;
  update();
  const rows = view.rows
    .filter((row) => !row.error && !row.is_duplicate)
    .map(({ is_duplicate: _duplicate, error: _error, matched_name: _name, ...row }) => row);
  try {
    const { added, matched } = await change('POST', 'statements', { rows });
    resetStatement();
    toast(`${added} kayıt eklendi${matched ? `, ${matched} tanesi defterde zaten vardı` : ''}.`);
    go('islemler');
  } catch (error) {
    Object.assign(view, { error: error.message, isBusy: false });
    update();
  }
}

function rowView(row) {
  if (row.error) {
    return html`<li class="row"><span class="row-text"><b>${row.description || `${row.row_number}. satır`}</b><span class="minus">${row.error}</span></span></li>`;
  }
  const options = categories().filter((item) => item.kind === row.kind && !item.archived);
  return html`<li class="statement-row ${row.selected && !row.is_duplicate ? '' : 'is-off'}">
    <input type="checkbox" aria-label="${row.description} eklensin" .checked=${live(row.selected && !row.is_duplicate)} ?disabled=${row.is_duplicate}
      @change=${(event) => {
        row.selected = event.target.checked;
        update();
      }} />
    <div>
      <span class="limit-head"><b class="entry-title">${row.description}</b><span class="figure">${row.kind === 'income' ? '+' : '−'}${amount(row.amount)}</span></span>
      <span class="muted">${dayMonth(row.date)}${row.is_duplicate ? ', daha önce yüklendi' : row.matched_name ? `, “${row.matched_name}” olarak kayıtlı` : ''}</span>
      ${row.is_duplicate || !row.selected
        ? nothing
        : html`<select class="input" aria-label="Kategori" @change=${(event) => {
            row.category_id = event.target.value;
            update();
          }}>
            ${options.map((item) => html`<option value=${item.id} .selected=${live(item.id === row.category_id)}>${item.name}</option>`)}
          </select>`}
    </div>
  </li>`;
}

function preview() {
  const usable = view.rows.filter((row) => !row.error && !row.is_duplicate);
  const chosen = usable.filter((row) => row.selected).length;
  const known = view.rows.filter((row) => row.matched_name).length;
  return html`<section class="section">
    <h2>${view.name}</h2>
    <p class="lead">
      ${view.rows.length} satır okundu.
      ${known ? `${known} tanesi defterinde zaten var; çift yazılmasın diye işaretini kaldırdım.` : ''}
    </p>
    ${errorBox(view.error)}
    <ul class="ledger field">${view.rows.map(rowView)}</ul>
    <div class="actions">
      <button class="button is-wide" type="button" ?disabled=${view.isBusy || !usable.length} @click=${commit}>
        ${chosen ? `${chosen} kaydı ekle` : 'Eşleşenleri işaretle'}
      </button>
      <button class="button is-quiet is-wide" type="button" @click=${() => {
        resetStatement();
        update();
      }}>Başka dosya seç</button>
    </div>
  </section>`;
}

export function statementView() {
  return html`${bar('Banka ekstresi', { back: 'menu' })}
    ${view.rows
      ? preview()
      : html`<section class="section">
          <p class="lead">Bankanın uygulamasından ya da internet şubesinden hesap hareketlerini CSV veya Excel olarak indir, sonra burada seç. Fişle kaydettiğin alışverişler ikinci kez yazılmaz.</p>
          ${errorBox(view.error)}
          <div class="actions">
            <label class="button is-wide">${icon('upload')}${view.isBusy ? 'Okunuyor' : 'Ekstre dosyası seç'}
              <input class="hidden-label" type="file" accept=".csv,.xlsx,text/csv" ?disabled=${view.isBusy} @change=${choose} />
            </label>
          </div>
        </section>`}`;
}
