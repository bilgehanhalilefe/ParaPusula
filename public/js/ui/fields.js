/* Form parçaları. */
import { html, live, nothing } from '../core/html.js';
import { update } from '../core/store.js';
import { categoryIcon, icon } from './parts.js';

/** Etiketli kutu. */
export const field = (label, control, hint = nothing) =>
  html`<div class="field">
    <label><span class="field-label">${label}</span>${control}</label>
    ${hint === nothing ? nothing : html`<span class="field-hint">${hint}</span>`}
  </div>`;

export const textInput = (value, onInput, options = {}) =>
  html`<input
    class="input"
    type=${options.type ?? 'text'}
    .value=${live(value)}
    maxlength=${options.max ?? 200}
    placeholder=${options.placeholder ?? ''}
    autocomplete=${options.autocomplete ?? 'off'}
    autocapitalize=${options.capitalize ?? 'sentences'}
    enterkeyhint=${options.enter ?? 'done'}
    spellcheck="false"
    @input=${(event) => onInput(event.target.value)}
    @change=${options.onChange ?? nothing}
  />`;

export const dateInput = (value, onInput, { min = nothing, max = nothing } = {}) =>
  html`<input
    class="input"
    type="date"
    .value=${live(value)}
    min=${min}
    max=${max}
    @change=${(event) => {
      if (event.target.value) onInput(event.target.value);
      update();
    }}
  />`;

export const amountField = (value, onInput, { label = 'Tutar', autofocus = false } = {}) =>
  html`<div class="amount-field">
    <input
      type="text"
      inputmode="decimal"
      autocomplete="off"
      enterkeyhint="done"
      maxlength="13"
      placeholder="0,00"
      aria-label=${label}
      ?autofocus=${autofocus}
      .value=${live(value)}
      @input=${(event) => onInput(event.target.value)}
    /><span aria-hidden="true">₺</span>
  </div>`;

/** Yan yana seçenekler: options = [[değer, ad], ...] */
export function segments(name, options, value, onChange) {
  return html`<div class="segments ${options.length > 3 ? 'is-four' : ''}" role="radiogroup" aria-label=${name}>
    ${options.map(
      ([key, label]) => html`<label class="segment ${key === value ? 'is-on' : ''}">
        <input
          type="radio"
          name=${name}
          .checked=${live(key === value)}
          @change=${() => {
            onChange(key);
            update();
          }}
        />${label}
      </label>`,
    )}
  </div>`;
}

export function categoryChoices(items, value, onChange) {
  return html`<div class="field" role="radiogroup" aria-label="Kategori">
    <span class="field-label">Kategori</span>
    <div class="choices">
      ${items.map(
        (item) => html`<label class="choice ${item.id === value ? 'is-on' : ''}">
          <input
            type="radio"
            name="kategori"
            .checked=${live(item.id === value)}
            @change=${() => {
              onChange(item.id);
              update();
            }}
          />${categoryIcon(item.id, { colored: item.id !== value })}${item.name}
        </label>`,
      )}
    </div>
  </div>`;
}

/** Parola kutusu; yanındaki göz düğmesi yazılanı gösterir. */
export function passwordField(label, form, key, { autocomplete, hint = '' }) {
  const shown = form.shown === key;
  const id = `parola-${key}`;
  return html`<div class="field">
    <label class="field-label" for=${id}>${label}</label>
    <span class="password">
    <input
      id=${id}
      class="input"
      type=${shown ? 'text' : 'password'}
      .value=${live(form[key])}
      maxlength="200"
      autocomplete=${autocomplete}
      autocapitalize="none"
      spellcheck="false"
      @input=${(event) => {
        form[key] = event.target.value;
      }}
    />
    <button
      type="button"
      aria-label=${shown ? 'Parolayı gizle' : 'Parolayı göster'}
      @click=${() => {
        form.shown = shown ? '' : key;
        update();
      }}
    >
      ${icon(shown ? 'eye-off' : 'eye')}
    </button>
    </span>
    ${hint ? html`<span class="field-hint">${hint}</span>` : nothing}
  </div>`;
}

export const switchRow = (title, text, checked, onChange) =>
  html`<label class="row">
    <span class="row-text"><b>${title}</b><span>${text}</span></span>
    <input class="switch" type="checkbox" role="switch" .checked=${live(checked)} @change=${(event) => onChange(event.target.checked)} />
  </label>`;
