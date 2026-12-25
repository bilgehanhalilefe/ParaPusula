/*
 * Alttan açılan sayfalar. Geri tuşu ve kenardan kaydırma sayfayı kapatır: her
 * açılış geçmişe bir adım ekler, kapanış o adımı geri alır.
 */
import { html, mounted, nothing } from '../core/html.js';
import { update } from '../core/store.js';
import { icon } from './parts.js';

const stack = [];
let waiting = null;

/**
 * Sayfa açar.
 * @param sheet { title, body(), action?: { label, run, disabled? }, cancel?, isTall?, onClose? }
 */
export function openSheet(sheet) {
  stack.push(sheet);
  history.pushState({ depth: stack.length }, '');
  update();
}

/** En üstteki sayfayı kapatır; kapanınca devam etmek için beklenebilir. */
export function closeSheet() {
  if (!stack.length) return Promise.resolve();
  return new Promise((resolve) => {
    waiting = resolve;
    history.back();
  });
}

export const isSheetOpen = () => stack.length > 0;

const resolve = (sheet) => (typeof sheet === 'function' ? sheet() : sheet);

addEventListener('popstate', (event) => {
  const depth = event.state?.depth ?? 0;
  while (stack.length > depth) resolve(stack.pop()).onClose?.();
  update();
  waiting?.();
  waiting = null;
});

/** Geri alınamayan işler için onay sorar. */
export function askConfirm({ title, text, label, run }) {
  openSheet({
    title,
    body: () => html`<p class="lead">${text}</p>
      <div class="actions">
        <button
          class="button is-danger is-wide"
          type="button"
          @click=${async () => {
            await closeSheet();
            run();
          }}
        >
          ${label}
        </button>
        <button class="button is-quiet is-wide" type="button" @click=${closeSheet}>Vazgeç</button>
      </div>`,
  });
}

function view(sheet) {
  const { action } = sheet;
  return html`<dialog
    class="sheet ${sheet.isTall ? 'is-tall' : ''}"
    aria-labelledby="sheet-title"
    ${mounted((element) => element.isConnected && !element.open && element.showModal())}
    @cancel=${(event) => {
      event.preventDefault();
      closeSheet();
    }}
    @click=${(event) => event.target === event.currentTarget && closeSheet()}
  >
    <form
      class="sheet-scroll"
      novalidate
      @submit=${(event) => {
        event.preventDefault();
        if (action && !action.disabled) action.run();
      }}
    >
      <div class="sheet-head">
        <button type="button" @click=${closeSheet}>${sheet.cancel ?? 'Vazgeç'}</button>
        <h2 id="sheet-title">${sheet.title}</h2>
        ${action
          ? html`<button type="submit" ?disabled=${action.disabled}>${action.label}</button>`
          : html`<span></span>`}
      </div>
      <div class="sheet-body">${sheet.body()}</div>
    </form>
  </dialog>`;
}

export const sheets = () => stack.map((sheet) => view(resolve(sheet)));

export const errorBox = (message) =>
  message ? html`<p class="form-error" role="alert">${icon('warning')}<span>${message}</span></p>` : nothing;
