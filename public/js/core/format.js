/* Türkçe para, tarih ve yüzde yazımı. Tutarlar her yerde kuruş cinsinden tam sayıdır. */

const MONTHS = [
  'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran',
  'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık',
];
const DAYS = ['Pazar', 'Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi'];
const DAYS_SHORT = ['Paz', 'Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt'];
export const WEEKDAYS = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'];

const group = (digits) => digits.replace(/\B(?=(\d{3})+$)/g, '.');

/** 123456 → "1.234,56"; eksi tutarda uzun eksi işareti kullanılır. */
export function amount(kurus) {
  const absolute = Math.abs(kurus);
  const text = `${group(String(Math.floor(absolute / 100)))},${String(absolute % 100).padStart(2, '0')}`;
  return kurus < 0 ? `−${text}` : text;
}

/** 123456 → "1.234,56 ₺". */
export const money = (kurus) => `${amount(kurus)} ₺`;

/** Kuruşsuz kısa yazım: 123456 → "1.235 ₺". */
export function lira(kurus) {
  const rounded = Math.round(Math.abs(kurus) / 100);
  return `${kurus < 0 && rounded ? '−' : ''}${group(String(rounded))} ₺`;
}

/** Harcanabilecek tutar aşağı yuvarlanır: 21090 → "210 ₺". */
export const wholeLira = (kurus) => `${group(String(Math.floor(Math.max(0, kurus) / 100)))} ₺`;

/** 0,35 → "%35". */
export const percent = (ratio) => `${ratio < 0 ? '−' : ''}%${Math.round(Math.abs(ratio) * 100)}`;

/**
 * Kullanıcının yazdığı tutarı kuruşa çevirir; geçersizse null.
 * "1.234,5", "1234.50", "1 234" ve "1.234" (bin iki yüz otuz dört) kabul edilir.
 */
export function parseAmount(text) {
  let value = String(text).replace(/₺|TL/gi, '').replace(/\s/g, '');
  if (!/^[\d.,]+$/.test(value)) return null;
  const lastComma = value.lastIndexOf(',');
  const lastDot = value.lastIndexOf('.');
  const isThousands = lastComma < 0 && /^\d{1,3}(\.\d{3})+$/.test(value);
  const at = isThousands ? -1 : Math.max(lastComma, lastDot);
  const whole = (at < 0 ? value : value.slice(0, at)).replace(/[.,]/g, '') || '0';
  const fraction = at < 0 ? '' : value.slice(at + 1);
  if (fraction.length > 2 || whole.length > 8) return null;
  value = Number(whole) * 100 + Number(fraction.padEnd(2, '0') || 0);
  return value > 0 ? value : null;
}

/** Tutar kutusunun ilk değeri: 11840 → "118,40"; 50000 → "500". */
export function amountInput(kurus) {
  if (!kurus) return '';
  return kurus % 100 ? amount(kurus) : group(String(kurus / 100));
}

/** "2026-12-24" metnini yerel tarihe çevirir (saat dilimi kaymasın diye elle). */
export function toDate(iso) {
  const [year, month, day] = iso.slice(0, 10).split('-').map(Number);
  return new Date(year, month - 1, day);
}

export function toIso(date) {
  const two = (number) => String(number).padStart(2, '0');
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

export function addDays(iso, count) {
  const date = toDate(iso);
  date.setDate(date.getDate() + count);
  return toIso(date);
}

/** Türkiye saatine göre bugün; telefon başka bir saat diliminde olsa da sunucuyla aynıdır. */
export function today() {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' }).format(new Date());
}

/** "2026-12" → "Aralık 2026"; bu yılın ayında yıl yazılmaz. */
export function monthName(key, { withYear = true } = {}) {
  const [year, month] = key.split('-').map(Number);
  return withYear ? `${MONTHS[month - 1]} ${year}` : MONTHS[month - 1];
}

export const monthShort = (key) => MONTHS[Number(key.slice(5, 7)) - 1].slice(0, 3);

export function addMonths(key, count) {
  const [year, month] = key.split('-').map(Number);
  return toIso(new Date(year, month - 1 + count, 1)).slice(0, 7);
}

/** "24 Aralık". */
export function dayMonth(iso) {
  const date = toDate(iso);
  return `${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

/** "24 Aralık Perşembe"; başka yılsa yıl da yazılır. */
export function longDate(iso) {
  const date = toDate(iso);
  const year = iso.slice(0, 4) === today().slice(0, 4) ? '' : ` ${date.getFullYear()}`;
  return `${dayMonth(iso)}${year} ${DAYS[date.getDay()]}`;
}

export const weekdayShort = (iso) => DAYS_SHORT[toDate(iso).getDay()];

/** Bildirim zamanı: "şimdi", "12 dk önce", "dün 18.40", "3 Aralık". */
export function relativeTime(isoUtc) {
  const then = new Date(isoUtc);
  const minutes = Math.round((Date.now() - then.getTime()) / 60000);
  if (minutes < 1) return 'şimdi';
  if (minutes < 60) return `${minutes} dk önce`;
  const day = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' }).format(then);
  const clock = new Intl.DateTimeFormat('tr-TR', {
    timeZone: 'Europe/Istanbul', hour: '2-digit', minute: '2-digit',
  }).format(then).replace(':', '.');
  if (day === today()) return `bugün ${clock}`;
  if (day === addDays(today(), -1)) return `dün ${clock}`;
  return dayMonth(day);
}

const VOWEL = /[aeıioöuü]/gi;
const HARMONY = { a: 'ı', ı: 'ı', o: 'u', u: 'u', e: 'i', i: 'i', ö: 'ü', ü: 'ü' };
const LAST_DIGIT = { 0: 'sıfır', 1: 'bir', 2: 'iki', 3: 'üç', 4: 'dört', 5: 'beş', 6: 'altı', 7: 'yedi', 8: 'sekiz', 9: 'dokuz' };
const TENS = {
  1: 'on', 2: 'yirmi', 3: 'otuz', 4: 'kırk', 5: 'elli', 6: 'altmış', 7: 'yetmiş', 8: 'seksen', 9: 'doksan', 10: 'yüz',
};

/** Sayıya iyelik eki: 5 → "5'i", 6 → "6'sı", 20 → "20'si", 30 → "30'u". */
export function ordinalSuffix(number) {
  const word = number % 10 === 0 && number ? TENS[number / 10] : LAST_DIGIT[number % 10];
  const vowel = HARMONY[word.match(VOWEL).at(-1)];
  return `${number}'${/[aeıioöuü]$/.test(word) ? 's' : ''}${vowel}`;
}

/** Oranı iyelik ekiyle yazar: 0,32 → "%32'si". */
export const percentOf = (ratio) => `%${ordinalSuffix(Math.round(ratio * 100))}`;

/** Düzenli ödemenin sıklığı sözle: "Her ayın 5'i", "Her cuma", "Yılda bir". */
export function frequencyText(rule) {
  if (rule.frequency === 'monthly') return `Her ayın ${ordinalSuffix(rule.day)}`;
  if (rule.frequency === 'weekly') return `Her ${DAYS[rule.day % 7].toLocaleLowerCase('tr')}`;
  return `Her yıl ${dayMonth(rule.start_date)}`;
}
