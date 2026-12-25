/* Adres çubuğundaki "#/plan/limitler" gibi yollar. */
import { state, update } from './store.js';

function parse() {
  const [name, ...params] = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  return { name: name || 'ozet', params: params.map(decodeURIComponent) };
}

export function go(path, { replace = false } = {}) {
  const target = `#/${path}`;
  if (location.hash === target) return;
  if (replace) {
    history.replaceState(null, '', target);
    follow();
  } else {
    location.hash = target;
  }
}

/** Defteri belirli bir ayda açar. */
export function showMonth(month) {
  go(`islemler/${month}`);
}

function follow() {
  const before = `${state.route.name}/${state.route.params}`;
  state.route = parse();
  if (`${state.route.name}/${state.route.params}` !== before) scrollTo(0, 0);
  update();
}

export function startRouter() {
  addEventListener('hashchange', follow);
  follow();
}
