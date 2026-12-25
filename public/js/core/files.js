/* Dosya indirme: yedek, CSV ve PDF raporu. */
import { isInstalled, isIos } from './device.js';
import { toast } from './store.js';

const nameOf = (response) =>
  /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '')?.[1] ?? 'parapusula';

async function share(file) {
  try {
    await navigator.share({ files: [file] });
  } catch (error) {
    if (error.name === 'AbortError') return; // Kullanıcı pencereyi kapattı.
    // Dosya geç hazırlandıysa iPhone yeni bir dokunuş ister.
    toast('Dosya hazır.', { action: { label: 'Kaydet', run: () => share(file) } });
  }
}

/**
 * Bağlantıya dokununca çağrılır. Ana ekrana kurulu uygulamada iPhone'un indirme penceresi
 * ve geri düğmesi yoktur; dosya "Dosyalara Kaydet" seçeneği olan paylaşım menüsüyle verilir.
 * Diğer cihazlarda bağlantı kendi hâlinde iner.
 */
export async function saveFile(event) {
  if (!isIos || !isInstalled() || !navigator.canShare) return;
  event.preventDefault();
  try {
    const response = await fetch(event.currentTarget.href, { credentials: 'same-origin' });
    if (!response.ok) throw new Error();
    const file = new File([await response.blob()], nameOf(response), {
      type: (response.headers.get('content-type') ?? '').split(';')[0],
    });
    if (!navigator.canShare({ files: [file] })) throw new Error();
    await share(file);
  } catch {
    toast('Dosya hazırlanamadı. İnternetini kontrol edip yeniden dene.');
  }
}
