/* Hesap, görünüm, yedek yükleme ve hakkında ekranları. */
import { applyTheme, theme } from '../core/device.js';
import { html, nothing } from '../core/html.js';
import { disablePush } from '../core/push.js';
import { request } from '../core/api.js';
import { change, forgetSession, state, toast, update } from '../core/store.js';
import { go } from '../core/router.js';
import { passwordField } from '../ui/fields.js';
import { bar, icon } from '../ui/parts.js';
import { askConfirm, closeSheet, errorBox, openSheet } from '../ui/sheet.js';

/** Ortak küçük form: başlık, alanlar ve gönder düğmesi. */
function openForm({ title, label, fields, submit, danger = false, intro = nothing }) {
  const form = { shown: '', error: '', isSaving: false, ...Object.fromEntries(fields.map((item) => [item.key, ''])) };
  const run = async () => {
    form.isSaving = true;
    form.error = '';
    update();
    try {
      await submit(form);
    } catch (error) {
      form.error = error.message;
      form.isSaving = false;
      update();
    }
  };
  openSheet(() => ({
    title,
    action: null,
    body: () => html`${intro}
      ${fields.map((item) => passwordField(item.label, form, item.key, item))}
      ${errorBox(form.error)}
      <div class="actions">
        <button class="button is-wide ${danger ? 'is-danger' : ''}" type="button" ?disabled=${form.isSaving} @click=${run}>${label}</button>
      </div>`,
  }));
}

/** Kurtarma kodunu gösterir; kod bir daha görünmez. */
export function showRecoveryCode(code) {
  openSheet({
    title: 'Kurtarma kodun',
    cancel: 'Kapat',
    body: () => html`<p class="lead">
        Parolanı unutursan hesabına yalnızca bu kodla dönebilirsin. Ekran görüntüsünü al ya da bir yere yaz; bir daha gösterilmez.
      </p>
      <p class="code">${code}</p>
      <div class="actions">
        <button class="button is-wide" type="button" @click=${async () => {
          try {
            await navigator.clipboard.writeText(code);
            toast('Kod kopyalandı.');
          } catch {
            toast('Kopyalanamadı. Koda basılı tutup kopyalayabilirsin.');
          }
        }}>Kodu kopyala</button>
        <button class="button is-quiet is-wide" type="button" @click=${closeSheet}>Kaydettim</button>
      </div>`,
  });
}

const changePassword = () =>
  openForm({
    title: 'Parolayı değiştir',
    label: 'Parolayı değiştir',
    fields: [
      { key: 'current', label: 'Şimdiki parola', autocomplete: 'current-password' },
      { key: 'password', label: 'Yeni parola', autocomplete: 'new-password', hint: 'En az 8 karakter. Diğer cihazlardaki oturumlar kapanır.' },
    ],
    submit: async ({ current, password }) => {
      await change('PUT', 'account/password', { current, password });
      await closeSheet();
      toast('Parolan değişti.');
    },
  });

const newCode = () =>
  openForm({
    title: 'Yeni kurtarma kodu',
    label: 'Yeni kod al',
    intro: html`<p class="lead">Yeni kod alınca eskisi geçersiz olur.</p>`,
    fields: [{ key: 'password', label: 'Parolan', autocomplete: 'current-password' }],
    submit: async ({ password }) => {
      const { recovery_code: code } = await change('POST', 'account/recovery-code', { password });
      await closeSheet();
      showRecoveryCode(code);
    },
  });

async function leave() {
  await disablePush().catch(() => {});
  await request('DELETE', 'session').catch(() => {});
  await forgetSession();
  go('ozet', { replace: true });
}

function signOut() {
  const { length } = state.outbox;
  if (!length) {
    leave();
    return;
  }
  askConfirm({
    title: 'Bekleyen kayıtların var',
    text: `${length} kayıt henüz gönderilmedi. Çıkarsan silinir. Önce internete bağlanmanı öneririm.`,
    label: 'Yine de çık',
    run: leave,
  });
}

function removeAccount() {
  const isDemo = state.session.is_demo;
  openForm({
    title: 'Hesabı sil',
    label: 'Hesabımı ve bütün kayıtlarımı sil',
    danger: true,
    intro: html`<p class="lead">Bütün kayıtların, limitlerin ve hedeflerin silinir. Geri alınamaz; istersen önce Menü'den yedek indir.</p>`,
    fields: isDemo ? [] : [{ key: 'password', label: 'Parolan', autocomplete: 'current-password' }],
    submit: async ({ password = '' }) => {
      await disablePush().catch(() => {});
      await change('POST', 'account/delete', { password });
      await closeSheet();
      await forgetSession();
      go('ozet', { replace: true });
    },
  });
}

export function accountView() {
  const { username, is_demo: isDemo } = state.session;
  return html`${bar('Hesap', { back: 'menu' })}
    <section class="section">
      <h2>${isDemo ? 'Örnek hesap' : username}</h2>
      ${isDemo
        ? html`<p class="lead">Bu hesap örnek verilerle dolu ve bir gün sonra silinir. Kendi defterin için çıkış yapıp hesap aç.</p>`
        : nothing}
      <div class="rows field">
        ${isDemo
          ? nothing
          : html`<button class="row" type="button" @click=${changePassword}>${icon('lock')}<span class="row-text"><b>Parolayı değiştir</b></span>${icon('right', 'chevron')}</button>
              <button class="row" type="button" @click=${newCode}>${icon('repeat')}<span class="row-text"><b>Yeni kurtarma kodu al</b><span>Parolanı unutursan gerekir</span></span>${icon('right', 'chevron')}</button>`}
        <button class="row" type="button" @click=${signOut}>${icon('logout')}<span class="row-text"><b>Çıkış yap</b><span>Bu telefondaki kopya da silinir</span></span></button>
        <button class="row is-danger" type="button" @click=${removeAccount}>${icon('trash')}<span class="row-text"><b>Hesabı sil</b></span></button>
      </div>
    </section>`;
}

export function appearanceView() {
  const options = [['sistem', 'Telefona göre', 'Telefonun koyu temaya geçince uygulama da geçer'], ['acik', 'Açık', 'Beyaz sayfa'], ['koyu', 'Koyu', 'Gece gözü yormaz']];
  return html`${bar('Görünüm', { back: 'menu' })}
    <section class="section">
      <div class="rows" role="radiogroup" aria-label="Görünüm">
        ${options.map(([key, title, text]) => html`<label class="row">
          <span class="row-text"><b>${title}</b><span>${text}</span></span>
          <input class="radio" type="radio" name="tema" .checked=${theme() === key} @change=${() => {
            applyTheme(key);
            update();
          }} />
        </label>`)}
      </div>
    </section>`;
}

async function loadBackup(event) {
  const [file] = event.target.files;
  event.target.value = '';
  if (!file) return;
  askConfirm({
    title: 'Yedek yüklensin mi?',
    text: `${file.name} şimdiki defterinin yerini alacak. Şimdiki kayıtlarını kaybetmek istemiyorsan önce Menü'den yedek indir.`,
    label: 'Yedeği yükle',
    run: async () => {
      try {
        const { transactions } = await change('PUT', 'backup', file);
        toast(`Yedek yüklendi: ${transactions} kayıt.`);
        go('ozet');
      } catch (error) {
        toast(error.message, { seconds: 7 });
      }
    },
  });
}

export function backupView() {
  return html`${bar('Yedek yükle', { back: 'menu' })}
    <section class="section">
      <p class="lead">Bilgisayardaki ParaPusula'da Ayarlar sayfasından indirdiğin yedek burada açılır. Kayıtların, limitlerin ve hedeflerin olduğu gibi gelir.</p>
      <div class="actions">
        <label class="button is-wide">${icon('upload')}Yedek dosyası seç
          <input class="hidden-label" type="file" accept=".json,application/json" @change=${loadBackup} />
        </label>
      </div>
    </section>`;
}

export function aboutView() {
  return html`${bar('Hakkında', { back: 'menu' })}
    <section class="section">
      <h2>Fiş nasıl okunuyor</h2>
      <p class="lead">Fotoğraf telefonundan çıkmaz. Yazı tanıma modeli uygulamanın içinde çalışır; sunucuya yalnızca okunan metin gider, tutar ve tarih orada bulunur. Metin de saklanmaz.</p>
    </section>
    <section class="section">
      <h2>Verin nerede</h2>
      <p class="lead">Kayıtların, uygulamanın çalıştığı sunucudaki veritabanında hesabına ayrılmış bölümde durur. Parolan saklanmaz, yalnızca özeti tutulur. İstediğin zaman yedeğini indirebilir ya da hesabını bütün verisiyle silebilirsin.</p>
    </section>
    <section class="section">
      <h2>Kullanılan açık kaynaklar</h2>
      <p class="lead">Yazı tanıma: PaddleOCR (Apache 2.0) ve ONNX Runtime Web (MIT). Karekod: ZXing-C++ (Apache 2.0). Arayüz: lit-html (BSD 3). Simgeler: Phosphor (MIT). Yazı tipi: Archivo (OFL).</p>
    </section>`;
}
