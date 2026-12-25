/* Tasarruf hedefi: oluşturma, para ekleme, düzenleme. */
import { addDays, amount, amountInput, longDate, money, monthName, parseAmount, percent, today } from '../core/format.js';
import { html, nothing, vars } from '../core/html.js';
import { change, read, replace, toast, update } from '../core/store.js';
import { amountField, dateInput, field, textInput } from '../ui/fields.js';
import { icon } from '../ui/parts.js';
import { askConfirm, closeSheet, errorBox, openSheet } from '../ui/sheet.js';

/** Hedefin durumunu tek cümleyle anlatır. */
export function goalAdvice(goal) {
  if (goal.remaining === 0) return 'Hedefe ulaştın.';
  if (goal.is_overdue) return `Süre doldu, ${money(goal.remaining)} eksik kaldı.`;
  return `${monthName(goal.target_date.slice(0, 7))} için ayda ${money(goal.required_monthly)} ayırman gerekiyor.`;
}

export const goalMeter = (goal) =>
  html`<div class="meter"><div class="meter-fill" ${vars({ '--fill': `${Math.min(100, goal.ratio * 100)}%` })}></div></div>`;

async function send(form, method, path, body, message, { keepOpen = false } = {}) {
  form.isSaving = true;
  form.error = '';
  update();
  try {
    replace('plan', await change(method, path, body));
    form.isSaving = false;
    if (!keepOpen) await closeSheet();
    toast(message);
    return true;
  } catch (error) {
    Object.assign(form, { error: error.message, isSaving: false });
    update();
    return false;
  }
}

/** Yeni hedef ya da var olanı düzenleme. */
export function openGoalForm(goal = null) {
  const form = {
    name: goal?.name ?? '',
    amount: amountInput(goal?.target_amount),
    date: goal?.target_date ?? addDays(today(), 180),
    error: '',
    isSaving: false,
  };
  const save = () => {
    const target = parseAmount(form.amount);
    if (!form.name.trim() || !target) {
      form.error = form.name.trim() ? 'Hedef tutarı yaz, örneğin 10.000.' : 'Hedefine bir ad ver.';
      update();
      return;
    }
    send(
      form,
      goal ? 'PUT' : 'POST',
      goal ? `goals/${goal.id}` : 'goals',
      { name: form.name.trim(), target_amount: target, target_date: form.date },
      goal ? 'Hedef güncellendi.' : 'Hedef eklendi.',
    );
  };
  openSheet(() => ({
    title: goal ? 'Hedefi düzenle' : 'Yeni hedef',
    isTall: true,
    action: { label: 'Kaydet', run: save, disabled: form.isSaving },
    body: () => html`
      ${amountField(form.amount, (value) => {
        form.amount = value;
      }, { label: 'Hedef tutar' })}
      ${errorBox(form.error)}
      ${field('Ne için biriktiriyorsun', textInput(form.name, (value) => {
        form.name = value;
      }, { placeholder: 'Yaz tatili, bilgisayar…', max: 60 }))}
      ${field('Ne zamana kadar', dateInput(form.date, (day) => {
        form.date = day;
      }, { min: goal ? nothing : today() }))}
      <div class="actions"><button class="button is-wide" type="submit" ?disabled=${form.isSaving}>Kaydet</button></div>
    `,
  }));
}

/** Hedefin ayrıntısı: para ekleme ve geçmiş katkılar. */
export function openGoal(id) {
  const form = { amount: '', error: '', isSaving: false };
  const find = () => read('plan').data?.goals.find((item) => item.id === id);
  const add = async () => {
    const value = parseAmount(form.amount);
    if (!value) {
      form.error = 'Ayırdığın tutarı yaz.';
      update();
      return;
    }
    const isDone = await send(form, 'POST', `goals/${id}/contributions`, { amount: value, date: today() }, `${money(value)} hedefe eklendi.`, { keepOpen: true });
    if (isDone) {
      form.amount = '';
      update();
    }
  };
  const remove = async (goal) => {
    await closeSheet();
    askConfirm({
      title: 'Hedef silinsin mi?',
      text: `${goal.name} ve ona eklediğin katkılar silinir. Harcama kayıtların değişmez.`,
      label: 'Hedefi sil',
      run: async () => {
        try {
          replace('plan', await change('DELETE', `goals/${id}`));
          toast('Hedef silindi.');
        } catch (error) {
          toast(error.message);
        }
      },
    });
  };
  openSheet(() => {
    const goal = find();
    if (!goal) return { title: 'Hedef', body: () => html`<p class="muted">Hedef bulunamadı.</p>` };
    return {
      title: goal.name,
      isTall: true,
      cancel: 'Kapat',
      action: null,
      body: () => html`
        <p class="goal-sum figure"><b>${amount(goal.saved)}</b> / ${money(goal.target_amount)}</p>
        ${goalMeter(goal)}
        <p class="field-hint">${percent(goal.ratio)} tamam. ${goalAdvice(goal)}</p>
        ${goal.remaining
          ? html`<h2 class="field">Para ekle</h2>
              ${amountField(form.amount, (value) => {
                form.amount = value;
                form.error = '';
              }, { label: 'Eklenecek tutar' })}
              ${errorBox(form.error)}
              <div class="actions">
                <button class="button is-wide" type="button" ?disabled=${form.isSaving} @click=${add}>Hedefe ekle</button>
              </div>`
          : nothing}
        ${goal.contributions.length
          ? html`<h2 class="field">Katkılar</h2>
              <ul class="rows">
                ${[...goal.contributions].reverse().map((item) => html`<li class="row">
                  <span class="row-text"><b class="figure">${money(item.amount)}</b><span>${longDate(item.date)}</span></span>
                  <button class="text-button is-danger" type="button" @click=${() =>
                    send(form, 'DELETE', `goals/${id}/contributions/${item.position}`, undefined, 'Katkı silindi.', { keepOpen: true })}>Sil</button>
                </li>`)}
              </ul>`
          : nothing}
        <div class="actions pair">
          <button class="button is-quiet" type="button" @click=${async () => {
            await closeSheet();
            openGoalForm(goal);
          }}>${icon('edit')}Düzenle</button>
          <button class="button is-danger" type="button" @click=${() => remove(goal)}>${icon('trash')}Sil</button>
        </div>
      `,
    };
  });
}
