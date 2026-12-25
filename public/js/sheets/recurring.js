/* Düzenli ödeme ve gelir formu. */
import { amountInput, frequencyText, parseAmount, today, toDate } from '../core/format.js';
import { html, live, nothing } from '../core/html.js';
import { categories, change, replace, toast, update } from '../core/store.js';
import { amountField, categoryChoices, dateInput, field, segments, switchRow, textInput } from '../ui/fields.js';
import { icon } from '../ui/parts.js';
import { askConfirm, closeSheet, errorBox, openSheet } from '../ui/sheet.js';

const WEEK = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'];

export function openRule(rule = null) {
  const form = {
    name: rule?.name ?? '',
    kind: rule?.kind ?? 'expense',
    amount: amountInput(rule?.amount),
    category_id: rule?.category_id ?? '',
    frequency: rule?.frequency ?? 'monthly',
    day: rule?.day ?? toDate(today()).getDate(),
    start_date: rule?.start_date ?? today(),
    end_date: rule?.end_date ?? null,
    payment_method: rule?.payment_method ?? 'debit_card',
    active: rule?.active ?? true,
    error: '',
    isSaving: false,
  };

  const run = async (method, path, body, message) => {
    form.isSaving = true;
    update();
    try {
      replace('plan', await change(method, path, body));
      await closeSheet();
      toast(message);
    } catch (error) {
      Object.assign(form, { error: error.message, isSaving: false });
      update();
    }
  };

  const save = () => {
    const amount = parseAmount(form.amount);
    if (!form.name.trim()) form.error = 'Bir ad yaz, örneğin Yurt ücreti.';
    else if (!amount) form.error = 'Tutarı 118,40 gibi yaz.';
    else if (!form.category_id) form.error = 'Bir kategori seç.';
    else form.error = '';
    if (form.error) {
      update();
      return;
    }
    const { error: _error, isSaving: _saving, ...body } = form;
    // Yıllık ödemenin günü başlangıç tarihidir.
    if (form.frequency === 'yearly') body.day = toDate(form.start_date).getDate();
    run(
      rule ? 'PUT' : 'POST',
      rule ? `recurring/${rule.id}` : 'recurring',
      { ...body, amount, name: form.name.trim() },
      rule ? 'Düzenli ödeme güncellendi.' : `${form.name.trim()} eklendi. ${frequencyText(body)} kendiliğinden yazılacak.`,
    );
  };

  const remove = async () => {
    await closeSheet();
    askConfirm({
      title: 'Düzenli ödeme silinsin mi?',
      text: `${rule.name} artık kendiliğinden yazılmaz. Geçmişte yazılan kayıtlar defterde kalır.`,
      label: 'Sil',
      run: async () => {
        try {
          replace('plan', await change('DELETE', `recurring/${rule.id}`));
          toast('Düzenli ödeme silindi.');
        } catch (error) {
          toast(error.message);
        }
      },
    });
  };

  openSheet(() => ({
    title: rule ? 'Düzenli ödeme' : 'Yeni düzenli ödeme',
    isTall: true,
    action: { label: 'Kaydet', run: save, disabled: form.isSaving },
    body: () => html`
      ${segments('Tür', [['expense', 'Ödeme'], ['income', 'Gelir']], form.kind, (kind) => {
        form.kind = kind;
        form.category_id = '';
      })}
      ${amountField(form.amount, (value) => {
        form.amount = value;
      })}
      ${errorBox(form.error)}
      ${field('Adı', textInput(form.name, (value) => {
        form.name = value;
      }, { placeholder: form.kind === 'income' ? 'KYK bursu' : 'Yurt ücreti, Spotify…', max: 60 }))}
      ${categoryChoices(
        categories().filter((item) => item.kind === form.kind && (!item.archived || item.id === form.category_id)),
        form.category_id,
        (id) => {
          form.category_id = id;
        },
      )}
      <div class="field">
        <span class="field-label">Ne sıklıkla</span>
        ${segments('Sıklık', [['monthly', 'Her ay'], ['weekly', 'Her hafta'], ['yearly', 'Her yıl']], form.frequency, (value) => {
          form.frequency = value;
          form.day = value === 'weekly' ? 1 : toDate(form.start_date).getDate();
        })}
      </div>
      ${form.frequency === 'monthly'
        ? field('Ayın kaçında', html`<select class="input" @change=${(event) => {
            form.day = Number(event.target.value);
          }}>
            ${Array.from({ length: 31 }, (_, index) => index + 1).map((day) => html`<option value=${day} .selected=${live(day === form.day)}>${day}</option>`)}
          </select>`, form.day > 28 ? 'Kısa aylarda ayın son günü yazılır.' : nothing)
        : nothing}
      ${form.frequency === 'weekly'
        ? field('Haftanın hangi günü', html`<select class="input" @change=${(event) => {
            form.day = Number(event.target.value);
          }}>
            ${WEEK.map((name, index) => html`<option value=${index + 1} .selected=${live(index + 1 === form.day)}>${name}</option>`)}
          </select>`)
        : nothing}
      ${field(
        form.frequency === 'yearly' ? 'İlk ödeme günü' : 'Başlangıç',
        dateInput(form.start_date, (day) => {
          form.start_date = day;
        }),
        rule ? nothing : 'Geçmiş bir gün seçersen o günden bugüne kadarki ödemeler de yazılır.',
      )}
      ${rule
        ? html`<div class="field rows">
            ${switchRow('Sürüyor', 'Kapatırsan yeni kayıt yazılmaz', form.active, (value) => {
              form.active = value;
            })}
          </div>`
        : nothing}
      <div class="actions">
        <button class="button is-wide" type="submit" ?disabled=${form.isSaving}>Kaydet</button>
        ${rule ? html`<button class="button is-danger is-wide" type="button" @click=${remove}>${icon('trash')}Sil</button>` : nothing}
      </div>
    `,
  }));
}
