/*
 * Harcama ve gelir formu. Üç işi görür: yeni kayıt, kayıt düzenleme ve okunan
 * fişin onaylanması. Fiş hiçbir zaman onaysız kaydedilmez.
 */
import { get, OfflineError } from '../core/api.js';
import { recall, remember } from '../core/device.js';
import { addDays, amountInput, longDate, money, monthName, parseAmount, today } from '../core/format.js';
import { html, mounted, nothing, vars } from '../core/html.js';
import {
  categories, category, change, dropWaiting, newId, saveEntry, toast, update,
} from '../core/store.js';
import { showMonth } from '../core/router.js';
import { cancelReading, openPhoto, prefetchEngine, readCanvas, releaseEngine } from '../ocr/engine.js';
import { drawPhoto, drawProof, outlines, turned } from '../ocr/drawing.js';
import { amountField, categoryChoices, dateInput, field, segments, textInput } from '../ui/fields.js';
import { icon } from '../ui/parts.js';
import { closeSheet, errorBox, openSheet } from '../ui/sheet.js';
import { showStamp } from '../ui/stamp.js';

const PAYMENTS = [
  ['debit_card', 'Banka kartı'],
  ['credit_card', 'Kredi kartı'],
  ['cash', 'Nakit'],
  ['transfer', 'Havale'],
];
const OTHER = { expense: 'diger', income: 'diger_gelir' };

let form = null;
export const lastSaved = { id: '' };

function blank(kind) {
  return {
    mode: 'new',
    kind,
    amount: '',
    category_id: '',
    description: '',
    date: today(),
    payment_method: recall('odeme') ?? 'debit_card',
    isCategoryChosen: false,
    error: '',
    isSaving: false,
    receipt: null,
    shouldRemember: true,
  };
}

/** Yeni kayıt formunu açar. */
export function openNewEntry(kind = 'expense') {
  form = blank(kind);
  prefetchSoon();
  openSheet(view);
}

/** Var olan kaydı düzenler. */
export function openEntry(item) {
  form = {
    ...blank(item.kind),
    ...item,
    mode: item.waiting ? 'waiting' : 'edit',
    amount: amountInput(item.amount),
    isCategoryChosen: true,
    error: item.problem ?? '',
  };
  openSheet(view);
}

let isPrefetched = false;

function prefetchSoon() {
  if (isPrefetched) return;
  isPrefetched = true;
  setTimeout(prefetchEngine, 600);
}

// ---------------------------------------------------------------------------
// Fiş
// ---------------------------------------------------------------------------
async function takePhoto(event) {
  const [file] = event.target.files;
  event.target.value = '';
  if (!file) return;
  const receipt = { status: 'opening', photo: null, boxes: [], done: 0, download: null, result: null };
  form.receipt = receipt;
  form.error = '';
  update();
  const isCurrent = () => form?.receipt === receipt;
  try {
    receipt.photo = await openPhoto(file);
  } catch {
    if (isCurrent()) giveUp('Bu dosya bir fotoğraf olarak açılamadı.');
    return;
  }
  if (!isCurrent()) return;
  receipt.status = 'reading';
  update();
  try {
    const read = await readCanvas(receipt.photo, (progress) => {
      if (!isCurrent()) return;
      if (progress.step === 'download') receipt.download = progress;
      if (progress.step === 'found') {
        receipt.download = null;
        receipt.boxes = progress.boxes;
        if (progress.turns) {
          receipt.photo = turned(receipt.photo, progress.turns);
          receipt.redraw?.();
        }
      }
      if (progress.step === 'reading') receipt.done = progress.done;
      update();
    });
    if (!isCurrent()) return;
    receipt.status = 'solving';
    receipt.lines = read.lines;
    update();
    const lines = read.lines.map(({ text, score, box }) => ({
      text: text.slice(0, 200),
      score: Math.max(0, Math.min(1, score)),
      cx: box.cx,
      cy: box.cy,
      width: box.width,
      height: box.height,
      angle: box.angle,
    }));
    const result = await change('POST', 'receipts/read', { lines, codes: read.codes });
    if (isCurrent()) fill(receipt, result);
  } catch (error) {
    if (!isCurrent()) return;
    giveUp(
      error instanceof OfflineError
        ? 'Fişi çözmek için internet gerekiyor. Fotoğrafa bakıp tutarı elle yazabilirsin.'
        : 'Fiş okunamadı. Fotoğrafa bakıp tutarı elle yazabilirsin.',
    );
  }
}

/** Okuma başarısızsa form açık kalır, fotoğraf da görünür. */
function giveUp(message) {
  form.receipt = { ...form.receipt, status: 'failed' };
  form.error = message;
  update();
}

function fill(receipt, result) {
  Object.assign(receipt, { status: 'done', result, suggested: result.category_id });
  form.kind = 'expense';
  form.amount = amountInput(result.total);
  form.description = result.merchant || form.description;
  form.date = result.date ?? today();
  form.category_id = result.is_category_matched ? result.category_id : '';
  form.isCategoryChosen = result.is_category_matched;
  if (result.payment_method) form.payment_method = result.payment_method;
  if (!result.total) {
    receipt.result = null;
    giveUp('Fişte tutar bulunamadı. Fişi düz bir yere koyup yeniden çek ya da tutarı elle yaz.');
  }
  update();
}

function photoButton(label, iconName, { camera, quiet = false }) {
  return html`<label class="button is-wide ${quiet ? 'is-quiet' : ''}">
    ${icon(iconName)}${label}
    <input
      class="hidden-label"
      type="file"
      accept="image/*"
      capture=${camera ? 'environment' : nothing}
      @click=${camera ? releaseEngine : nothing}
      @change=${takePhoto}
    />
  </label>`;
}

/**
 * Bulunan satırlar fotoğrafın üstünde ayrı bir çizim katmanıdır; fotoğraf bir kez çizilir.
 * Her satırda fotoğrafı yeniden çizmek telefonun belleğini dolduruyordu.
 */
function scanMarks({ photo, boxes, done }) {
  const read = outlines(boxes.slice(0, done));
  return html`<svg class="scan-marks" viewBox="0 0 ${photo.width} ${photo.height}" aria-hidden="true">
    <mask id="okunmayan">
      <rect width="100%" height="100%" fill="#fff"></rect>
      <path d=${read} fill="#000"></path>
    </mask>
    <rect class="scan-shade" width="100%" height="100%" mask="url(#okunmayan)"></rect>
    <path class="scan-waiting" d=${outlines(boxes.slice(done))}></path>
    <path class="scan-read" d=${read}></path>
  </svg>`;
}

function readingView(receipt) {
  const { download } = receipt;
  let text = 'Fotoğraf açılıyor';
  let share = 4;
  if (download) {
    text = 'Fiş okuyucu iniyor. Yalnızca ilk seferde olur.';
    share = (download.done / download.total) * 100;
  } else if (receipt.status === 'solving') {
    text = 'Tutar ve tarih bulunuyor';
    share = 100;
  } else if (receipt.boxes.length) {
    text = `${receipt.boxes.length} satırın ${receipt.done} tanesi okundu`;
    share = (receipt.done / receipt.boxes.length) * 100;
  } else if (receipt.status === 'reading') {
    text = 'Satırlar aranıyor';
    share = 8;
  }
  return html`
    ${receipt.photo
      ? html`<div class="scan">
          <canvas
            aria-label="Çektiğin fişin fotoğrafı"
            role="img"
            ${mounted((canvas) => {
              receipt.redraw = () => drawPhoto(canvas, receipt.photo);
              receipt.redraw();
            })}
          ></canvas>
          ${receipt.boxes.length ? scanMarks(receipt) : nothing}
        </div>`
      : nothing}
    <div class="scan-status" role="status">
      <p>${text}</p>
      <div class="progress"><i ${vars({ '--fill': `${share}%` })}></i></div>
      <p class="field-hint">Fotoğraf telefonundan çıkmıyor; okuma burada yapılıyor.</p>
    </div>
  `;
}

function proof(receipt) {
  const { result } = receipt;
  const boxes = result.total_boxes.map((index) => receipt.lines[index]?.box).filter(Boolean);
  const isUnchanged = parseAmount(form.amount) === result.total;
  if (!result.total) return nothing;
  let line = html`<figcaption class="is-sure">
    ${icon('check')}<span>Tutar fişte birden fazla yerde aynı yazıyor.</span>
  </figcaption>`;
  if (result.from_code) {
    line = html`<figcaption class="is-sure">
      ${icon('code')}<span>Tutar faturanın karekodundan alındı.</span>
    </figcaption>`;
  } else if (!result.is_total_certain) {
    line = html`<figcaption class="is-unsure">
      ${icon('warning')}<span>Tutardan emin değilim, fişle karşılaştır.</span>
    </figcaption>`;
  }
  return html`<figure class="proof">
      ${boxes.length && !result.from_code
        ? html`<canvas
            role="img"
            aria-label="Fişteki tutar satırı"
            ${mounted((canvas) => drawProof(canvas, receipt.photo, boxes))}
          ></canvas>`
        : nothing}
      ${isUnchanged ? line : nothing}
    </figure>
    ${!result.is_total_certain && result.other_totals.length
      ? html`<div class="other-totals">
          <span class="muted">Şu da olabilir:</span>
          ${result.other_totals.map(
            (value) => html`<button
              type="button"
              class="figure"
              @click=${() => {
                form.amount = amountInput(value);
                update();
              }}
            >
              ${money(value)}
            </button>`,
          )}
        </div>`
      : nothing}`;
}

function similarNotice(similar) {
  if (!similar) return nothing;
  return html`<div class="callout" role="status">
    <b>Bu harcama zaten kayıtlı olabilir</b>
    ${longDate(similar.date)}, ${similar.description || category(similar.category_id).name},
    ${money(similar.amount)}. Aynı alışverişse yeniden kaydetme.
  </div>`;
}

function itemList(items) {
  if (!items.length) return nothing;
  return html`<details class="items">
    <summary>Fişteki ürünler (${items.length})${icon('down')}</summary>
    <ul>
      ${items.map((item) => html`<li><span>${item.name}</span><span class="figure">${money(item.amount)}</span></li>`)}
    </ul>
  </details>`;
}

/** Çok eski tarih çoğunlukla yanlış okunmuş bir rakamdır. */
function oldDateNotice(result) {
  if (!result) return nothing;
  if (!result.date) return html`<p class="field-hint">Fişte tarih okunamadı, bugün yazıldı.</p>`;
  if (form.date !== result.date || result.date > addDays(today(), -45)) return nothing;
  return html`<p class="limit-state is-warning">${icon('warning')}Fişte ${longDate(result.date)} okundu. Eski bir tarih, kontrol et.</p>`;
}

function photoDetails(receipt) {
  return html`<details class="items" @toggle=${(event) => {
    const canvas = event.target.querySelector('canvas');
    if (event.target.open && canvas) drawPhoto(canvas, receipt.photo);
  }}>
    <summary>Fişin fotoğrafı${icon('down')}</summary>
    <canvas class="photo" role="img" aria-label="Fişin fotoğrafı"></canvas>
  </details>`;
}

/** Fişteki mağaza için seçilen kategori önerilenden farklıysa öğrenmeyi önerir. */
function canRemember() {
  const result = form.receipt?.result;
  return (
    result?.merchant &&
    form.category_id &&
    form.category_id !== OTHER.expense &&
    form.category_id !== (result.is_category_matched ? form.receipt.suggested : '') &&
    form.description.trim().length >= 3
  );
}

// ---------------------------------------------------------------------------
// Kaydetme
// ---------------------------------------------------------------------------
async function save() {
  const amount = parseAmount(form.amount);
  if (!amount) {
    form.error = form.amount.trim() ? 'Tutarı 118,40 gibi yaz.' : 'Önce tutarı yaz.';
    update();
    document.querySelector('.sheet .amount-field input')?.focus();
    return;
  }
  const body = {
    kind: form.kind,
    amount,
    date: form.date,
    category_id: form.category_id || OTHER[form.kind],
    description: form.description.trim(),
    payment_method: form.payment_method,
  };
  const saved = form;
  form.error = '';
  form.isSaving = true;
  update();
  remember('odeme', form.payment_method);
  try {
    if (form.mode === 'edit') {
      await change('PUT', `transactions/${form.id}`, body);
      await closeSheet();
      toast('Kayıt güncellendi.');
      return;
    }
    const isReceipt = Boolean(form.receipt?.result?.total);
    const id = form.mode === 'waiting' ? form.id : newId();
    const { notices, waiting } = await saveEntry({
      ...body,
      id,
      source: form.source === 'receipt' || isReceipt ? 'receipt' : 'manual',
      ...(canRemember() && form.shouldRemember ? { remember_shop: form.description.trim().slice(0, 60) } : {}),
    });
    lastSaved.id = id;
    await closeSheet();
    announce(body, notices, waiting, isReceipt);
  } catch (error) {
    if (form !== saved) {
      // Form, kayıt sürerken kapatılmış; sorun yine de söylenir.
      toast(error.message);
      return;
    }
    form.error = error.message;
    form.isSaving = false;
    update();
  }
}

function announce(body, notices, waiting, isReceipt) {
  if (isReceipt && !waiting) showStamp();
  const month = body.date.slice(0, 7);
  if (waiting) {
    const reason = navigator.onLine ? 'Sunucuya ulaşılamıyor.' : 'İnternet yok.';
    toast(`${reason} Kayıt telefonda duruyor, bağlanınca gönderilecek.`, { seconds: 6 });
  } else if (notices.length) {
    toast(`${notices[0].title}. ${notices[0].body}`, { seconds: 8 });
  } else if (month !== today().slice(0, 7)) {
    toast(`${monthName(month)} defterine yazıldı.`, { action: { label: 'Göster', run: () => showMonth(month) } });
  } else if (!isReceipt) {
    toast(`${body.kind === 'income' ? 'Gelir' : 'Harcama'} kaydedildi: ${money(body.amount)}`);
  }
}

function removeEntry() {
  const { id, mode } = form;
  closeSheet().then(async () => {
    if (mode === 'waiting') {
      await dropWaiting(id);
      toast('Bekleyen kayıt silindi.');
      return;
    }
    try {
      const { deleted } = await change('DELETE', `transactions/${id}`);
      toast('Kayıt silindi.', {
        action: {
          label: 'Geri al',
          run: () =>
            change('POST', 'transactions/restore', deleted).catch((error) => toast(error.message)),
        },
      });
    } catch (error) {
      toast(error.message);
    }
  });
}

// ---------------------------------------------------------------------------
// Kategori önerisi
// ---------------------------------------------------------------------------
let guessTimer = 0;

function guessCategory() {
  clearTimeout(guessTimer);
  const text = form.description.trim();
  if (form.isCategoryChosen || form.kind !== 'expense' || text.length < 3) return;
  const asked = form;
  guessTimer = setTimeout(async () => {
    try {
      const { category_id: id } = await get(`categories/guess?q=${encodeURIComponent(text.slice(0, 80))}`);
      if (asked !== form || form.isCategoryChosen || !id) return;
      form.category_id = id;
      update();
    } catch {
      // Öneri gelmezse kullanıcı kendisi seçer.
    }
  }, 350);
}

// ---------------------------------------------------------------------------
// Görünüm
// ---------------------------------------------------------------------------
function daySegments() {
  const now = today();
  const yesterday = addDays(now, -1);
  const value = form.date === now ? now : form.date === yesterday ? yesterday : 'other';
  return html`<div class="field">
    <span class="field-label">Tarih</span>
    ${segments('Tarih', [[now, 'Bugün'], [yesterday, 'Dün'], ['other', 'Başka gün']], form.isOtherDay ? 'other' : value, (key) => {
      form.isOtherDay = key === 'other';
      if (key !== 'other') form.date = key;
    })}
    ${form.isOtherDay || value === 'other'
      ? html`<div class="field">${dateInput(form.date, (day) => {
          form.date = day;
        }, { max: now })}</div>`
      : nothing}
  </div>`;
}

function formBody() {
  const isNew = form.mode === 'new';
  const { receipt } = form;
  const result = receipt?.result;
  const choices = categories().filter(
    (item) => item.kind === form.kind && (!item.archived || item.id === form.category_id),
  );
  return html`
    ${isNew && !receipt
      ? html`${segments('Tür', [['expense', 'Harcama'], ['income', 'Gelir']], form.kind, (kind) => {
            form.kind = kind;
            form.category_id = '';
            form.isCategoryChosen = false;
          })}
          ${form.kind === 'expense'
            ? html`<div class="actions">
                ${photoButton('Fişi çek', 'camera', { camera: true })}
                ${photoButton('Galeriden fiş seç', 'image', { camera: false, quiet: true })}
              </div>`
            : nothing}`
      : nothing}
    ${receipt?.status === 'failed' && receipt.photo
      ? html`<div class="scan">
          <canvas role="img" aria-label="Çektiğin fişin fotoğrafı"
            ${mounted((canvas) => drawPhoto(canvas, receipt.photo))}></canvas>
        </div>`
      : nothing}
    ${amountField(form.amount, (value) => {
      form.amount = value;
      form.error = '';
      update();
    })}
    ${result ? proof(receipt) : nothing} ${errorBox(form.error)}
    ${receipt?.status === 'failed'
      ? html`<div class="actions">${photoButton('Yeniden çek', 'camera', { camera: true, quiet: true })}</div>`
      : nothing}
    ${similarNotice(result?.similar)}
    ${field(
      form.kind === 'income' ? 'Nereden geldi' : 'Nerede harcadın',
      textInput(
        form.description,
        (value) => {
          form.description = value;
          guessCategory();
        },
        { placeholder: form.kind === 'income' ? 'Burs, harçlık…' : 'Migros, kahve, otobüs…', max: 200 },
      ),
    )}
    ${categoryChoices(choices, form.category_id, (id) => {
      form.category_id = id;
      form.isCategoryChosen = true;
    })}
    ${canRemember()
      ? html`<label class="check">
          <input
            type="checkbox"
            .checked=${form.shouldRemember}
            @change=${(event) => {
              form.shouldRemember = event.target.checked;
            }}
          /><span>Bundan sonra ${form.description.trim()} fişlerini hep ${category(form.category_id).name} say</span>
        </label>`
      : nothing}
    ${daySegments()} ${oldDateNotice(result)}
    <div class="field">
      <span class="field-label">${form.kind === 'income' ? 'Nasıl geldi' : 'Nasıl ödedin'}</span>
      ${segments('Ödeme', PAYMENTS, form.payment_method, (value) => {
        form.payment_method = value;
      })}
    </div>
    ${result ? html`${itemList(result.items)}${photoDetails(receipt)}` : nothing}
    <div class="actions">
      <button class="button is-wide" type="submit" ?disabled=${form.isSaving}>
        ${form.isSaving ? 'Kaydediliyor' : 'Kaydet'}
      </button>
      ${isNew
        ? nothing
        : html`<button class="button is-danger is-wide" type="button" @click=${removeEntry}>
            ${icon('trash')}Kaydı sil
          </button>`}
    </div>
  `;
}

const isReading = () => ['opening', 'reading', 'solving'].includes(form.receipt?.status);

function view() {
  const reading = isReading();
  const titles = { new: 'Yeni kayıt', edit: 'Kaydı düzenle', waiting: 'Bekleyen kayıt' };
  return {
    title: reading ? 'Fiş okunuyor' : form.receipt?.result ? 'Fişi onayla' : titles[form.mode],
    isTall: true,
    action: reading ? null : { label: 'Kaydet', run: save, disabled: form.isSaving },
    body: () => (reading ? readingView(form.receipt) : formBody()),
    onClose: () => {
      if (isReading()) cancelReading();
      form = null;
    },
  };
}

