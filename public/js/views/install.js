/* Telefona kurma adımları. */
import {
  canPromptInstall, isInstalled, isIos, isPhone, promptInstall, safariVersion, wasJustInstalled,
} from '../core/device.js';
import { html, nothing, vars } from '../core/html.js';
import { update } from '../core/store.js';
import { bar, icon } from '../ui/parts.js';

const step = (text, iconName) => html`<li><span>${text}</span><span class="key">${icon(iconName)}</span></li>`;

// iPhone'da yalnızca Safari bütün sürümlerde ana ekrana ekleyebilir.
const isSafari = /Safari\//.test(navigator.userAgent) && !/CriOS|FxiOS|EdgiOS|OPiOS|GSA|Instagram|FBAN|FBAV/.test(navigator.userAgent);

/** Paylaş menüsüne giden ilk dokunuş ve düğmenin ekranın altındaki yeri. */
const SHARE_PLACES = {
  27: { text: html`Alttaki <b>üç çizgiye</b> dokun.`, iconName: 'menu', left: '29%' },
  26: { text: html`Alttaki <b>üç noktaya</b> dokun.`, iconName: 'more', left: '86%' },
  old: { text: null, iconName: 'share', left: '50%' },
};
const sharePlace = SHARE_PLACES[safariVersion >= 27 ? 27 : safariVersion] ?? SHARE_PLACES.old;

const firstSteps = () => html`<ol class="steps">
  ${sharePlace.text ? step(sharePlace.text, sharePlace.iconName) : nothing}
  ${step(html`<b>Paylaş</b>'a dokun.`, 'share')}
  ${step(html`Aşağı in, <b>Ana Ekrana Ekle</b>'yi seç, sonra <b>Ekle</b>'ye dokun.`, 'add-home')}
</ol>`;

let isSkipped = false;

/** Telefonun tarayıcısından ilk kez gelen kişi önce kurulum ekranını görür. */
export const shouldOfferInstall = () => isPhone && !isInstalled() && !isSkipped;

function offerBody() {
  if (wasJustInstalled()) {
    return html`<h2>Kuruldu</h2><p class="lead">Ana ekrandaki ParaPusula simgesinden aç.</p>`;
  }
  if (!isIos) return androidSteps();
  if (!isSafari) return iphoneSteps();
  return firstSteps();
}

/** Karekod okutulunca açılan ilk ekran. */
export function installOfferView(onSkip) {
  const hasPointer = isIos && isSafari && !/iPad|Macintosh/.test(navigator.userAgent);
  return html`<main class="welcome install-offer">
    <div class="welcome-cover on-cover">
      <img class="rose" src="/img/rosette.svg" alt="" width="352" height="352" />
      <img class="app-icon" src="/img/icon-192.png" alt="" width="72" height="72" />
      <h1>ParaPusula'yı telefonuna kur</h1>
      <p>Mağazaya girmene gerek yok. Simgesi ana ekranına gelir.</p>
    </div>
    <div class="welcome-body">
      ${offerBody()}
      <button class="text-button" type="button" @click=${() => {
        isSkipped = true;
        scrollTo(0, 0);
        onSkip();
      }}>Kurmadan devam et</button>
    </div>
    ${hasPointer
      ? html`<div class="install-pointer" aria-hidden="true" ${vars({ '--at': sharePlace.left })}>${icon('down')}</div>`
      : nothing}
  </main>`;
}

const iphoneSteps = () => html`
  ${isSafari
    ? nothing
    : html`<div class="callout"><b>Bu sayfayı Safari'de aç</b>Adresi kopyalayıp Safari'ye yapıştır; adımlar orada.</div>`}
  <ol class="steps">
    ${step(html`<b>Paylaş</b> düğmesine dokun. Göremiyorsan önce adres çubuğundaki <b>üç çizgiye</b> ya da <b>üç noktaya</b> dokun.`, 'share')}
    ${step(html`Listeyi yukarı kaydır, <b>Ana Ekrana Ekle</b>'yi seç.`, 'add-home')}
    ${step(html`<b>Web Uygulaması Olarak Aç</b> görünüyorsa açık kalsın, sağ üstten <b>Ekle</b>'ye dokun.`, 'check')}
    ${step(html`Ana ekrandaki ParaPusula simgesinden aç, giriş yap ve <b>Bildirimler</b>'i aç.`, 'bell')}
  </ol>
  <p class="field-hint">Bildirim için iOS 16.4 ya da üstü gerekir.</p>
`;

const androidSteps = () => html`
  ${canPromptInstall()
    ? html`<div class="actions"><button class="button is-wide" type="button" @click=${async () => {
        await promptInstall();
        update();
      }}>${icon('download')}Uygulamayı kur</button></div>`
    : html`<ol class="steps">
        ${step(html`Chrome'un sağ üstündeki <b>üç noktaya</b> dokun.`, 'more')}
        ${step(html`<b>Ana ekrana ekle</b> ya da <b>Uygulamayı yükle</b>'yi seç.`, 'add-home')}
        ${step(html`Ana ekrandaki simgeden aç ve <b>Bildirimler</b>'i aç.`, 'bell')}
      </ol>`}
`;

export function installView() {
  return html`${bar('Telefona kur', { back: 'menu' })}
    <section class="section">
      ${isInstalled()
        ? html`<h2>Kurulu</h2><p class="lead">ParaPusula bu telefonda uygulama olarak açık.</p>`
        : html`<p class="lead">Mağazaya gerek yok. Ana ekrana eklenince adres çubuğu olmadan açılır, internetsiz çalışır ve bildirim gönderebilir.</p>
            ${isIos ? iphoneSteps() : androidSteps()}`}
    </section>`;
}
