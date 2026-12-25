/* Şablon yardımcıları. lit-html, metinleri güvenle sayfaya yazar ve yalnızca değişen yeri çizer. */
import { directive, Directive } from '../../vendor/lit/directive.js';

export { html, svg, nothing, render } from '../../vendor/lit/lit-html.js';
export { repeat } from '../../vendor/lit/directives/repeat.js';
export { live } from '../../vendor/lit/directives/live.js';

/**
 * Öğeye CSS değişkeni verir: `<div ${vars({ '--pay': '40%' })}>`.
 * Güvenlik kuralımız satır içi stile izin vermediği için değer CSSOM ile atanır.
 */
export const vars = directive(
  class extends Directive {
    render() {}

    update(part, [values]) {
      for (const [name, value] of Object.entries(values)) part.element.style.setProperty(name, value);
    }
  },
);

/** Öğe sayfaya eklendiğinde bir kez çalışır. */
export const mounted = directive(
  class extends Directive {
    render() {}

    update(part, [callback]) {
      if (this.element !== part.element) {
        this.element = part.element;
        queueMicrotask(() => callback(part.element));
      }
    }
  },
);
