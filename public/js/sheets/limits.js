/* Limit koyma ve geçmişe göre limit önerisi. */
import { amountInput, lira, money, parseAmount } from '../core/format.js';
import { html, nothing } from '../core/html.js';
import { categories, category, change, read, replace, toast, update } from '../core/store.js';
import { get } from '../core/api.js';
import { amountField } from '../ui/fields.js';
import { categoryIcon } from '../ui/parts.js';
import { closeSheet, errorBox, openSheet } from '../ui/sheet.js';

async function storeLimits(limits) {
  const plan = await change('PUT', 'plan/limits', { limits });
  replace('plan', plan);
}

/** Tek kategorinin limiti. */
export function openLimit(categoryId) {
  const form = { amount: null, error: '', isSaving: false };
  const save = async (value) => {
    form.isSaving = true;
    form.error = '';
    update();
    try {
      const plan = read('plan').data ?? (await get('plan'));
      await storeLimits({ ...plan.limits, [categoryId]: value });
      await closeSheet();
      toast(value ? `${category(categoryId).name} limiti ${lira(value)} oldu.` : 'Limit kaldırıldı.');
    } catch (error) {
      Object.assign(form, { error: error.message, isSaving: false });
      update();
    }
  };
  const submit = () => {
    const value = parseAmount(form.amount ?? '');
    if (value) save(value);
    else {
      form.error = 'Aylık limiti yaz, örneğin 1.500.';
      update();
    }
  };
  openSheet(() => {
    const plan = read('plan').data;
    const current = plan?.limits[categoryId];
    form.amount ??= plan ? amountInput(current) : null;
    const spent = plan?.spent[categoryId] ?? 0;
    return {
      title: category(categoryId).name,
      action: { label: 'Kaydet', run: submit, disabled: form.isSaving },
      body: () => html`
        ${amountField(form.amount ?? '', (value) => {
          form.amount = value;
          form.error = '';
          update();
        }, { label: 'Aylık limit' })}
        <p class="field-hint">Aylık limit. Bu ay şimdiye kadar ${money(spent)} harcadın.</p>
        ${errorBox(form.error)}
        <div class="actions">
          <button class="button is-wide" type="submit" ?disabled=${form.isSaving}>Kaydet</button>
          ${current
            ? html`<button class="button is-quiet is-wide" type="button" @click=${() => save(null)}>Limiti kaldır</button>`
            : nothing}
        </div>
      `,
    };
  });
}

/** Son üç aydan önerilen limitler; istenirse biraz kısılmış hâliyle. */
export function openSuggestion() {
  const form = { cut: 0, limits: null, error: '', isSaving: false };
  let asked = 0;
  const load = async () => {
    asked += 1;
    const mine = asked;
    try {
      const { limits } = await get(`plan/suggestion?cut=${form.cut}`);
      if (mine === asked) Object.assign(form, { limits, error: '' });
    } catch (error) {
      form.error = error.message;
    }
    update();
  };
  const apply = async () => {
    form.isSaving = true;
    update();
    try {
      await storeLimits(form.limits);
      await closeSheet();
      toast('Önerilen limitler uygulandı.');
    } catch (error) {
      Object.assign(form, { error: error.message, isSaving: false });
      update();
    }
  };
  load();
  openSheet(() => {
    const rows = Object.entries(form.limits ?? {}).sort((a, b) => b[1] - a[1]);
    const total = rows.reduce((sum, [, value]) => sum + value, 0);
    return {
      title: 'Limit önerisi',
      isTall: true,
      action: rows.length ? { label: 'Uygula', run: apply, disabled: form.isSaving } : null,
      body: () => html`
        <p class="lead">Son üç ayda her kategoride olağan harcamana göre. İstersen biraz kıs.</p>
        <label class="field">
          <span class="field-label">Kısma: %${form.cut}</span>
          <input class="range" type="range" min="0" max="30" step="5" .value=${String(form.cut)} @input=${(event) => {
            form.cut = Number(event.target.value);
            load();
          }} />
          <span class="field-hint">Kira gibi düzenli ödemeler kısılmaz.</span>
        </label>
        ${errorBox(form.error)}
        ${form.limits && !rows.length
          ? html`<p class="field-hint">Öneri için en az iki aylık kayıt gerekiyor. Şimdilik limitleri kendin koyabilirsin.</p>`
          : nothing}
        ${rows.length
          ? html`<dl class="statement field">
              ${rows.map(([id, value]) => html`<div>
                <dt class="limit-name">${categoryIcon(id)}${categories().length ? category(id).name : ''}</dt>
                <dd class="figure">${money(value)}</dd>
              </div>`)}
              <div class="result"><dt>Toplam</dt><dd class="figure">${money(total)}</dd></div>
            </dl>
            <div class="actions">
              <button class="button is-wide" type="submit" ?disabled=${form.isSaving}>Bu limitleri uygula</button>
            </div>`
          : nothing}
      `,
    };
  });
}
