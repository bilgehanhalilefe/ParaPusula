/* Karşılama: giriş, hesap açma, parola kurtarma ve örnek hesap. */
import { request } from '../core/api.js';
import { html, nothing } from '../core/html.js';
import { go } from '../core/router.js';
import { startSession, state, toast, update } from '../core/store.js';
import { field, passwordField, textInput } from '../ui/fields.js';
import { icon } from '../ui/parts.js';
import { errorBox } from '../ui/sheet.js';
import { showRecoveryCode } from './account.js';
import { installOfferView, shouldOfferInstall } from './install.js';

const form = { mode: 'signup', username: '', password: '', code: '', shown: '', error: '', isBusy: false };

function show(mode) {
  Object.assign(form, { mode, error: '', password: '', code: '' });
  scrollTo(0, 0);
  update();
}

async function submit(path, body) {
  form.isBusy = true;
  form.error = '';
  update();
  try {
    const session = await request('POST', path, body);
    await startSession(session);
    Object.assign(form, { username: '', password: '', code: '' });
    go('ozet', { replace: true });
    if (session.recovery_code) showRecoveryCode(session.recovery_code);
    else if (session.is_demo) toast('Örnek defter açıldı. İstediğini dene, bir gün sonra silinir.');
  } catch (error) {
    form.error = error.message;
  }
  form.isBusy = false;
  update();
}

const username = () =>
  field('Kullanıcı adı', textInput(form.username, (value) => {
    form.username = value;
  }, { autocomplete: 'username', capitalize: 'none', max: 30, enter: 'next' }));

const MODES = {
  signup: {
    title: 'Hesap aç',
    button: 'Hesap aç',
    run: () => submit('accounts', { username: form.username, password: form.password }),
    fields: () => html`${username()}
      ${passwordField('Parola', form, 'password', { autocomplete: 'new-password', hint: 'En az 8 karakter.' })}`,
  },
  login: {
    title: 'Giriş yap',
    button: 'Giriş yap',
    run: () => submit('session', { username: form.username, password: form.password }),
    fields: () => html`${username()}
      ${passwordField('Parola', form, 'password', { autocomplete: 'current-password' })}`,
  },
  recover: {
    title: 'Parolanı yenile',
    button: 'Yeni parolayla gir',
    run: () => submit('accounts/recovery', { username: form.username, code: form.code, password: form.password }),
    fields: () => html`${username()}
      ${field('Kurtarma kodu', textInput(form.code, (value) => {
        form.code = value;
      }, { capitalize: 'characters', max: 40, placeholder: 'K7MD-2QXA-…' }), 'Hesabını açarken verilen 16 karakterlik kod.')}
      ${passwordField('Yeni parola', form, 'password', { autocomplete: 'new-password', hint: 'En az 8 karakter.' })}`,
  },
};

export function welcomeView() {
  if (shouldOfferInstall() && !state.setupError) return installOfferView(update);
  const mode = MODES[form.mode];
  return html`<main class="welcome">
    <div class="welcome-cover on-cover">
      <img class="rose" src="/img/rosette.svg" alt="" width="352" height="352" />
      <img class="logo" src="/img/logo.svg" alt="ParaPusula" width="217" height="32" />
      <h1>Fişini çek, gerisini defter yazsın.</h1>
      <p>Bugün ne kadar harcayabileceğini, ay sonunda ne kalacağını söyler.</p>
    </div>
    <div class="welcome-body">
      ${state.setupError
        ? html`<div class="callout"><b>Sunucu hazır değil</b>${state.setupError}</div>`
        : html`
          <form @submit=${(event) => {
            event.preventDefault();
            if (!form.isBusy) mode.run();
          }}>
            <h2>${mode.title}</h2>
            ${mode.fields()} ${errorBox(form.error)}
            ${state.offline && !form.error ? errorBox('Sunucuya ulaşılamıyor. İnternetini kontrol et.') : nothing}
            <div class="actions">
              <button class="button is-wide" type="submit" ?disabled=${form.isBusy}>${form.isBusy ? 'Bekle' : mode.button}</button>
            </div>
          </form>
          ${form.mode === 'signup'
            ? html`<button class="text-button" type="button" @click=${() => show('login')}>Hesabım var, giriş yap</button>`
            : html`<button class="text-button" type="button" @click=${() => show('signup')}>Yeni hesap aç</button>`}
          ${form.mode === 'login'
            ? html`<br /><button class="text-button" type="button" @click=${() => show('recover')}>Parolamı unuttum</button>`
            : nothing}
          <div class="or">
            <p class="lead">Önce bakmak ister misin?</p>
            <div class="actions">
              <button class="button is-quiet is-wide" type="button" ?disabled=${form.isBusy} @click=${() => submit('accounts/demo', {})}>
                ${icon('eye')}Örnek defterle gez
              </button>
            </div>
          </div>`}
    </div>
  </main>`;
}
