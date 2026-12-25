/* Kategoriler: ekleme, yeniden adlandırma, arşivleme. */
import { html, nothing, vars } from '../core/html.js';
import { categories, change, read, toast, update } from '../core/store.js';
import { field, segments, switchRow, textInput } from '../ui/fields.js';
import { bar, barButton, categoryIcon, icon, offlineStrip, withData } from '../ui/parts.js';
import { closeSheet, errorBox, openSheet } from '../ui/sheet.js';

const COLORS = ['#5B8C5A', '#C7743E', '#3B7F9E', '#7A5C7E', '#8A8F4A', '#B5534B', '#D49A3A', '#55608C', '#2F7F79', '#C27C92'];

function openCategory(item = null) {
  const form = {
    name: item?.name ?? '',
    kind: item?.kind ?? 'expense',
    color: item?.color ?? COLORS[categories().length % COLORS.length],
    icon: item?.icon ?? '📁',
    archived: item?.archived ?? false,
    error: '',
    isSaving: false,
  };
  const run = async (method, path, body, message) => {
    form.isSaving = true;
    form.error = '';
    update();
    try {
      await change(method, path, body);
      await closeSheet();
      toast(message);
    } catch (error) {
      Object.assign(form, { error: error.message, isSaving: false });
      update();
    }
  };
  const save = () => {
    const name = form.name.trim();
    if (!name) {
      form.error = 'Kategoriye bir ad ver.';
      update();
      return;
    }
    const body = { name, kind: form.kind, color: form.color, icon: form.icon };
    if (item) run('PUT', `categories/${item.id}`, { ...body, archived: form.archived }, 'Kategori güncellendi.');
    else run('POST', 'categories', body, `${name} eklendi.`);
  };
  openSheet(() => ({
    title: item ? 'Kategoriyi düzenle' : 'Yeni kategori',
    action: { label: 'Kaydet', run: save, disabled: form.isSaving },
    body: () => html`
      ${item
        ? nothing
        : segments('Tür', [['expense', 'Harcama'], ['income', 'Gelir']], form.kind, (kind) => {
            form.kind = kind;
          })}
      ${field('Adı', textInput(form.name, (value) => {
        form.name = value;
      }, { max: 60, placeholder: 'Spor salonu' }))}
      <div class="field" role="radiogroup" aria-label="Renk">
        <span class="field-label">Renk</span>
        <div class="swatches">
          ${[...new Set([form.color, ...COLORS])].map((color, index) => html`<label class="swatch ${color === form.color ? 'is-on' : ''}" ${vars({ '--swatch': color })}>
            <input type="radio" name="renk" aria-label="Renk ${index + 1}" .checked=${color === form.color} @change=${() => {
              form.color = color;
              update();
            }} />
          </label>`)}
        </div>
      </div>
      ${item
        ? html`<div class="rows field">${switchRow('Arşivde', 'Eski kayıtlarda kalır, yeni kayıtta görünmez', form.archived, (value) => {
            form.archived = value;
          })}</div>`
        : nothing}
      ${errorBox(form.error)}
      <div class="actions">
        <button class="button is-wide" type="submit" ?disabled=${form.isSaving}>Kaydet</button>
        ${item && !item.usage && !item.is_default
          ? html`<button class="button is-danger is-wide" type="button" @click=${() => run('DELETE', `categories/${item.id}`, undefined, 'Kategori silindi.')}>${icon('trash')}Sil</button>`
          : nothing}
      </div>
    `,
  }));
}

export function categoriesView() {
  const groups = [['Harcama', (item) => item.kind === 'expense' && !item.archived], ['Gelir', (item) => item.kind === 'income' && !item.archived], ['Arşiv', (item) => item.archived]];
  return html`${bar('Kategoriler', { back: 'menu', actions: barButton('plus', 'Kategori ekle', () => openCategory()) })}
    ${offlineStrip()}
    ${withData(read('categories'), ({ items }) => groups.map(([title, test]) => {
      const found = items.filter(test);
      return found.length
        ? html`<section class="section"><h2>${title}</h2><div class="rows">
            ${found.map((item) => html`<button class="row" type="button" @click=${() => openCategory(item)}>
              ${categoryIcon(item.id)}<span class="row-text"><b>${item.name}</b></span>
              <span class="row-end">${item.usage ? `${item.usage} kayıt` : ''}</span>${icon('right', 'chevron')}
            </button>`)}
          </div></section>`
        : nothing;
    }))}`;
}
