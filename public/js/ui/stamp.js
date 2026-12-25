/* Fiş kaydedilince basılan kaşe. */
import { html, nothing } from '../core/html.js';
import { dayMonth, today } from '../core/format.js';
import { update } from '../core/store.js';

let isShown = false;

export function showStamp() {
  isShown = true;
  update();
  setTimeout(() => {
    isShown = false;
    update();
  }, 1300);
}

export const stamp = () =>
  isShown
    ? html`<div class="stamp" role="status">
        <div>İŞLENDİ<small>${dayMonth(today())}</small></div>
      </div>`
    : nothing;
