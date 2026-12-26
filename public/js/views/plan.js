/* Plan: limitler, düzenli ödemeler ve hedefler. */
import { amount, dayMonth, frequencyText, lira, money, monthName, percentOf } from '../core/format.js';
import { html, nothing } from '../core/html.js';
import { categories, category, read, state } from '../core/store.js';
import { goalAdvice, goalMeter, openGoal, openGoalForm } from '../sheets/goals.js';
import { openLimit, openSuggestion } from '../sheets/limits.js';
import { openRule } from '../sheets/recurring.js';
import { bar, barButton, categoryIcon, empty, icon, limitRow, offlineStrip, withData } from '../ui/parts.js';

const TABS = [['limitler', 'Limitler'], ['duzenli', 'Düzenli'], ['hedefler', 'Hedefler']];

function limitsTab(plan) {
  const limited = new Set(Object.keys(plan.limits));
  const rest = categories().filter((item) => item.kind === 'expense' && !item.archived && !limited.has(item.id));
  const total = Object.values(plan.limits).reduce((sum, value) => sum + value, 0);
  const spent = plan.budgets.reduce((sum, status) => sum + status.spent, 0);
  return html`<section class="section">
    ${plan.budgets.length
      ? html`<div class="section-head">
            <h2>${monthName(plan.month)}</h2>
            <span class="figure muted">${lira(spent)} / ${lira(total)}</span>
          </div>
          <div class="ledger">${plan.budgets.map((status) => limitRow(status, () => openLimit(status.category_id)))}</div>
          ${plan.inherited_from
            ? html`<p class="field-hint">Limitler ${monthName(plan.inherited_from)} ayından devam ediyor.</p>`
            : nothing}`
      : empty('Henüz limit yok', 'Aşağıdan bir kategoriye dokun, aylık limitini yaz. Yaklaşınca ve aşınca haber veririm.')}
    ${plan.can_suggest === false
      ? nothing
      : html`<div class="actions">
          <button class="button ${plan.budgets.length ? 'is-quiet' : ''} is-wide" type="button" @click=${openSuggestion}>
            ${icon('bulb')}Geçmişime göre öner
          </button>
        </div>`}
  </section>
  ${rest.length
    ? html`<section class="section">
        <h2>${plan.budgets.length ? 'Limiti olmayanlar' : 'Kategoriler'}</h2>
        <div class="rows">
          ${rest.map((item) => html`<button class="row" type="button" @click=${() => openLimit(item.id)}>
            ${categoryIcon(item.id)}
            <span class="row-text"><b>${item.name}</b></span>
            <span class="row-end figure">${plan.spent[item.id] ? money(plan.spent[item.id]) : ''}</span>${icon('plus', 'chevron')}
          </button>`)}
        </div>
      </section>`
    : nothing}`;
}

function ruleRow(rule) {
  const when = rule.active
    ? `${frequencyText(rule)}${rule.next_date ? `, sıradaki ${dayMonth(rule.next_date)}` : ''}`
    : 'Durduruldu';
  return html`<button class="row" type="button" @click=${() => openRule(rule)}>
    ${categoryIcon(rule.category_id)}
    <span class="row-text"><b>${rule.name}</b><span>${when}</span></span>
    <span class="figure ${rule.active ? '' : 'muted'}">${rule.kind === 'income' ? '+' : '−'}${amount(rule.amount)}</span>
  </button>`;
}

function recurringTab(plan) {
  const { fixed_cost: load } = plan;
  const groups = [['expense', 'Ödemeler'], ['income', 'Gelirler']];
  if (!plan.recurring.length) {
    return html`<section class="section">
      ${empty(
        'Düzenli ödeme yok',
        'Yurt, telefon, Spotify gibi her ay ödediklerini bir kez yaz. Günü gelince deftere kendisi yazılır, bir gün önce haber gelir.',
        html`<button class="button" type="button" @click=${() => openRule()}>${icon('plus')}Düzenli ödeme ekle</button>`,
      )}
    </section>`;
  }
  return html`${load.monthly_total
      ? html`<p class="section lead">
          Her ay ${money(load.monthly_total)} düzenli ödemeye gidiyor${load.ratio
            ? `. Bu, ortalama gelirinin ${percentOf(load.ratio)}`
            : ''}.
        </p>`
      : nothing}
    ${groups.map(([kind, title]) => {
      const rules = plan.recurring.filter((rule) => rule.kind === kind);
      return rules.length
        ? html`<section class="section"><h2>${title}</h2><div class="rows">${rules.map(ruleRow)}</div></section>`
        : nothing;
    })}
    <div class="section">
      <button class="button is-quiet is-wide" type="button" @click=${() => openRule()}>${icon('plus')}Düzenli ödeme ekle</button>
    </div>`;
}

function goalsTab(plan) {
  if (!plan.goals.length) {
    return html`<section class="section">
      ${empty(
        'Bir hedef koy',
        'Tatil, bilgisayar, erasmus… Tutarı ve tarihi yaz, ayda ne kadar ayırman gerektiğini söyleyeyim.',
        html`<button class="button" type="button" @click=${() => openGoalForm()}>${icon('plus')}Hedef ekle</button>`,
      )}
    </section>`;
  }
  return html`<section class="section">
    <div class="ledger">
      ${plan.goals.map((goal) => html`<button class="limit" type="button" @click=${() => openGoal(goal.id)}>
        <span class="limit-head">
          <span class="limit-name">${icon('goal')}${goal.name}</span>
          <span class="limit-sum figure"><b>${amount(goal.saved)}</b> / ${amount(goal.target_amount)}</span>
        </span>
        ${goalMeter(goal)}
        <span class="limit-state ${goal.is_overdue && goal.remaining ? 'is-over' : 'muted'}">${goalAdvice(goal)}</span>
      </button>`)}
    </div>
    <div class="actions">
      <button class="button is-quiet is-wide" type="button" @click=${() => openGoalForm()}>${icon('plus')}Hedef ekle</button>
    </div>
  </section>`;
}

const DRAW = { limitler: limitsTab, duzenli: recurringTab, hedefler: goalsTab };
const ADD = { limitler: openSuggestion, duzenli: () => openRule(), hedefler: () => openGoalForm() };

export function planView() {
  const tab = DRAW[state.route.params[0]] ? state.route.params[0] : 'limitler';
  const add = tab === 'limitler'
    ? nothing
    : barButton('plus', tab === 'duzenli' ? 'Düzenli ödeme ekle' : 'Hedef ekle', ADD[tab]);
  return html`${bar('Plan', { actions: add })}${offlineStrip()}
    <nav class="section" aria-label="Plan bölümleri">
      <div class="segments">
        ${TABS.map(([key, label]) => html`<a class="segment" href="#/plan/${key}" aria-current=${key === tab ? 'page' : nothing}>${label}</a>`)}
      </div>
    </nav>
    ${withData(read('plan'), DRAW[tab])}`;
}
