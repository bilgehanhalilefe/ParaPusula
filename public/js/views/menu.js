/* Menü: sık kullanılmayan her şey. */
import { isInstalled } from '../core/device.js';
import { saveFile } from '../core/files.js';
import { html, nothing } from '../core/html.js';
import { state } from '../core/store.js';
import { bar, icon, offlineStrip } from '../ui/parts.js';

const link = (path, iconName, title, text = '') => html`<a class="row" href="#/${path}">
  ${icon(iconName)}
  <span class="row-text"><b>${title}</b>${text ? html`<span>${text}</span>` : nothing}</span>${icon('right', 'chevron')}
</a>`;

const file = (path, iconName, title, text) => html`<a class="row" href="/api/${path}" download @click=${saveFile}>
  ${icon(iconName)}<span class="row-text"><b>${title}</b><span>${text}</span></span>
</a>`;

export function menuView() {
  const { username, is_demo: isDemo } = state.session;
  return html`${bar('Menü')}${offlineStrip()}
    <section class="section">
      <h2>İncele</h2>
      <div class="rows">
        ${link('analiz', 'chart', 'Analiz', 'Para nereye gitti, ne değişti')}
        ${link('oneriler', 'bulb', 'Öneriler', 'Kayıtlarında fark ettiklerim')}
        ${link('bildirimler', 'bell', 'Bildirimler', 'Hangileri gelsin, hangileri gelmesin')}
      </div>
    </section>
    <section class="section">
      <h2>Defter</h2>
      <div class="rows">
        ${link('ekstre', 'bank', 'Banka ekstresi yükle', 'CSV ya da Excel dosyası')}
        ${link('kategoriler', 'tag', 'Kategoriler')}
        ${file('transactions.csv', 'file', "Excel'e aktar", 'Bütün kayıtlar, CSV dosyası')}
        ${file('backup', 'download', 'Yedek indir', 'Bilgisayar sürümünde de açılır')}
        ${link('yedek', 'upload', 'Yedek yükle', 'Bilgisayardaki verini telefona taşı')}
      </div>
    </section>
    <section class="section">
      <h2>Uygulama</h2>
      <div class="rows">
        ${isInstalled() ? nothing : link('kur', 'phone', 'Telefona kur', 'Ana ekrana ekle')}
        ${link('gorunum', 'theme', 'Görünüm', 'Açık, koyu ya da telefona göre')}
        ${link('hesap', 'user', isDemo ? 'Örnek hesap' : username, isDemo ? 'Bir gün sonra silinir' : 'Parola, kurtarma kodu, çıkış')}
        ${link('hakkinda', 'info', 'Hakkında', 'Verin nerede, fiş nasıl okunuyor')}
      </div>
    </section>`;
}
