import { locale, t } from './i18n.js';

export const $ = s => document.querySelector(s);
export const $$ = s => [...document.querySelectorAll(s)];
export const esc = (v = '') => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

let toastTimer;
export function toast(message, kind = '') {
  const el = $('#toast');
  el.textContent = message; el.className = `toast show ${kind}`;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), 3200);
}

export function todayISO(now) { return (now || localNow()).slice(0, 10); }
export function localNow() {
  const d = new Date(); const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
export function addDays(iso, n) { const d = new Date(iso.slice(0, 10) + 'T12:00:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }

export function fmtWhen(value) {
  if (!value) return t('no_date');
  const hasTime = value.length > 10;
  const d = new Date(hasTime ? value : value + 'T12:00:00');
  if (isNaN(d)) return esc(value);
  const today = todayISO(), day = value.slice(0, 10);
  const time = hasTime ? new Intl.DateTimeFormat(locale(), { hour: 'numeric', minute: '2-digit' }).format(d) : '';
  let date;
  if (day === today) date = t('today');
  else if (day === addDays(today, 1)) date = t('tomorrow');
  else date = new Intl.DateTimeFormat(locale(), { weekday: 'short', day: 'numeric', month: 'short' }).format(d);
  return time ? `${date}, ${time}` : date;
}
export function fmtDateLong(d = new Date()) {
  return new Intl.DateTimeFormat(locale(), { weekday: 'long', day: 'numeric', month: 'long' }).format(d);
}
export function money(n) { return new Intl.NumberFormat(locale(), { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(n || 0); }

export function describeRec(rec) {
  if (!rec) return '';
  const map = { daily: t('r_daily'), weekly: t('r_weekly'), monthly: t('r_monthly'), yearly: '↻', hourly: '↻' };
  return `${map[rec.freq] || '↻'}${rec.interval > 1 ? ' ×' + rec.interval : ''}${rec.times ? ' · ' + rec.times.join(', ') : ''}`;
}

export function empty(text) { return `<div class="empty">${esc(text || t('empty_generic'))}</div>`; }

export function cardHead(title, sub = '', action = '') {
  return `<div class="card-head"><div><h2>${esc(title)}</h2>${sub ? `<p>${esc(sub)}</p>` : ''}</div>${action}</div>`;
}

// ---- modal forms -------------------------------------------------------------
export function openModal({ title, body, submit = t('save'), danger = false, onSubmit }) {
  const dlg = $('#modal');
  $('#modal-title').textContent = title;
  $('#modal-content').innerHTML = body;
  $('#modal-actions').innerHTML = `<button type="button" class="secondary" data-close>${esc(t('cancel'))}</button>` +
    (onSubmit ? `<button type="button" class="${danger ? 'danger' : 'primary'}" id="modal-submit">${esc(submit)}</button>` : '');
  dlg.querySelector('[data-close]').onclick = () => dlg.close();
  const btn = $('#modal-submit');
  if (btn) btn.onclick = async () => {
    btn.disabled = true;
    try { if (await onSubmit(formValues()) !== false) dlg.close(); }
    finally { btn.disabled = false; }
  };
  dlg.showModal();
  setTimeout(() => dlg.querySelector('#modal-content input:not([type=checkbox]),#modal-content textarea,#modal-content select')?.focus(), 60);
}
function formValues() {
  const out = {};
  $$('#modal-content [name]').forEach(el => { out[el.name] = el.type === 'checkbox' ? el.checked : el.value.trim(); });
  return out;
}
export function field(label, name, value = '', type = 'text', extra = '') {
  if (type === 'textarea') return `<div class="field full"><label for="f-${name}">${esc(label)}</label><textarea id="f-${name}" name="${name}" ${extra}>${esc(value)}</textarea></div>`;
  if (type === 'checkbox') return `<label class="checkbox-line full"><input type="checkbox" name="${name}" ${value ? 'checked' : ''}> ${esc(label)}</label>`;
  return `<div class="field"><label for="f-${name}">${esc(label)}</label><input id="f-${name}" name="${name}" type="${type}" value="${esc(value)}" ${extra}></div>`;
}
export function select(label, name, options, value) {
  return `<div class="field"><label for="f-${name}">${esc(label)}</label><select id="f-${name}" name="${name}">${options.map(([v, l]) => `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></div>`;
}
export function confirmDialog(message, onYes, label = t('delete')) {
  openModal({ title: t('confirm'), body: `<p class="muted-p">${esc(message)}</p>`, submit: label, danger: true, onSubmit: onYes });
}
