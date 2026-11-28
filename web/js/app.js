import * as api from './api.js';
import { lang, setLang, t } from './i18n.js';
import { renderHome } from './components.js';
import { SCREENS } from './screens.js';
import { startOnboarding } from './onboarding.js';
import { initVoice, renderLabels as voiceLabels, showPending, speakNotification } from './voice.js';
import { $, $$, confirmDialog, describeRec, esc, field, fmtWhen, localNow, openModal, select, toast } from './ui.js';

const ALL_SCREENS = ['home', 'tasks', 'reminders', 'calendar', 'contacts', 'notes', 'lists', 'expenses', 'notifications', 'memory', 'automations', 'activity', 'settings', 'services'];
const ICONS = { home: '⌂', tasks: '✓', reminders: '⏰', calendar: '📅', contacts: '👤', notes: '📝', lists: '🛒', expenses: '₹', notifications: '🔔', memory: '✧', automations: '⟳', activity: '◴', settings: '⚙', services: '🔌' };
const GROUPS = [['nav_today', ['home', 'tasks', 'reminders', 'calendar', 'notifications']], ['nav_space', ['contacts', 'notes', 'lists', 'expenses', 'memory', 'automations']], ['nav_prefs', ['activity', 'services', 'settings']]];
const SIMPLE_NAV = ['home', 'contacts', 'reminders', 'tasks', 'settings'];

let screen = 'home';
const selected = new Set();
let pendingRender = false;
const S = () => api.store.state;

// ---- appearance ---------------------------------------------------------------
function applyAppearance() {
  const ap = S().ui.config.appearance, root = document.documentElement;
  root.style.setProperty('--text-scale', ap.text_scale);
  root.style.setProperty('--button-scale', ap.button_scale);
  root.classList.toggle('dark', ap.theme === 'dark');
  root.classList.toggle('high-contrast', !!ap.high_contrast);
  root.classList.toggle('simple-nav', S().ui.config.navigation.mode === 'simple');
  root.dataset.accent = ap.accent;
  setLang(S().user.language);
}

// ---- navigation -----------------------------------------------------------------
function navItems() {
  const items = S().ui.config.navigation.items.filter(s => ALL_SCREENS.includes(s));
  return items.length ? items : ALL_SCREENS;
}
function renderNav() {
  const items = navItems(), simple = S().ui.config.navigation.mode === 'simple';
  const unread = S().data.notifications.filter(n => n.status === 'unread').length;
  const btn = id => `<button class="nav-item ${screen === id ? 'active' : ''}" data-screen="${id}" ${screen === id ? 'aria-current="page"' : ''}>
    <span class="nav-icon" aria-hidden="true">${ICONS[id]}</span><span>${esc(t(id))}</span>${id === 'notifications' && unread ? `<span class="badge">${unread}</span>` : ''}</button>`;
  $('#nav').innerHTML = simple ? items.map(btn).join('') : GROUPS.map(([label, ids]) => {
    const shown = ids.filter(i => items.includes(i));
    return shown.length ? `<div class="nav-label">${esc(t(label))}</div>${shown.map(btn).join('')}` : '';
  }).join('') + items.filter(i => !GROUPS.some(g => g[1].includes(i))).map(btn).join('');
  $('#bottom-nav').innerHTML = (simple ? items : ['home', 'tasks', 'reminders', 'contacts', 'settings'].filter(i => items.includes(i))).slice(0, 5).map(id =>
    `<button class="${screen === id ? 'active' : ''}" data-screen="${id}"><span aria-hidden="true">${ICONS[id]}</span>${esc(t(id))}</button>`).join('');
  $('#profile-name').textContent = S().user.name || '—';
  $('#avatar').textContent = (S().user.name || 'द').slice(0, 1).toUpperCase();
  $('#tagline').textContent = t('tagline');
}

export function go(id, selectId) {
  if (!ALL_SCREENS.includes(id)) return;
  screen = id; selected.clear();
  if (selectId) selected.add(selectId);
  history.replaceState(null, '', '#' + id);
  $('.sidebar').classList.remove('open');
  render();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ---- rendering ----------------------------------------------------------------------
function render() {
  const s = S(); if (!s) return;
  if (!$('#onboarding').hidden) return; // onboarding owns the screen (and the chosen language) until it finishes
  if (document.activeElement?.closest('#view input, #view textarea, #view select') && document.activeElement.type !== 'checkbox' && document.activeElement.type !== 'range') {
    pendingRender = true; return; // don't wipe what the user is typing
  }
  pendingRender = false;
  applyAppearance(); renderNav(); voiceLabels();
  $('#page-title').textContent = screen === 'home' ? 'Drishti' : t(screen);
  $('#today-label').textContent = new Intl.DateTimeFormat(document.documentElement.lang, { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date()).toUpperCase();
  const search = $('#view [data-search]')?.value || '';
  $('#view').innerHTML = screen === 'home' ? renderHome(s) : (SCREENS[screen] || (() => ''))(s);
  $('#offline-banner').hidden = !api.store.fromCache;
  $('#offline-banner').textContent = t('v_offline');
  $('#ai-banner').hidden = s.ai.available && s.ai.provider !== 'local';
  $('#ai-banner').textContent = t(s.ai.provider === 'local' ? 'v_local' : 'v_ai_off');
  if (search && $('#view [data-search]')) { $('#view [data-search]').value = search; filterRows(search); }
  $$('#view [data-ref]').forEach(el => el.classList.toggle('selected', selected.has(el.dataset.ref.split(':')[1])));
  if (selected.size) $('#view .selected')?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  afterRender();
}

function afterRender() {
  if (screen === 'activity') loadHistory();
  if (screen === 'services') loadServices();
  if (screen === 'settings') { loadVersions(); $('#notif-state').textContent = 'Notification' in window ? Notification.permission : 'unsupported'; }
  if ($('#view [data-weather]')) loadWeather();
}

function filterRows(q) {
  q = q.toLocaleLowerCase();
  $$('#view .list-row, #view .note-card, #view .contact-tile').forEach(r => { r.hidden = q && !r.textContent.toLocaleLowerCase().includes(q); });
}

// ---- context for the assistant ------------------------------------------------------
export function getContext() {
  const visible = $$('#view [data-ref]').filter(el => !el.hidden).slice(0, 30).map((el, i) => {
    const [type, id] = el.dataset.ref.split(':');
    return { n: i + 1, type, id, title: el.dataset.title };
  });
  const dlg = $('#modal').open ? $('#modal-title').textContent : null;
  return { screen, selected_ids: [...selected], visible_items: visible, dialog: dlg, local_time: localNow() };
}

// ---- touch actions --------------------------------------------------------------------
async function run(tool, args, { confirmed = false, quiet = false } = {}) {
  const res = await api.action(tool, args, { confirmed });
  // Server summaries are English; other interface languages get a localized confirmation.
  if (res.status === 'succeeded' || res.status === 'duplicate') { if (!quiet) toast('✓ ' + (lang() === 'en' ? res.summary : t('saved'))); }
  else if (res.status === 'queued') toast(t('queued'));
  else if (res.status === 'needs_confirmation') showPending([{ operation_id: res.operation_id, summary: res.summary, risk: res.risk }]);
  else toast('⚠ ' + (res.error || res.status), 'warn');
  return res;
}
const ok = res => ['succeeded', 'duplicate', 'queued'].includes(res.status);
const find = (table, id) => S().data[table].find(x => x.id === id);
const splitDT = v => v ? [v.slice(0, 10), v.length > 10 ? v.slice(11, 16) : ''] : ['', ''];
const joinDT = (d, tm) => d ? (tm ? `${d}T${tm}` : d) : null;

const FORMS = {
  contact(id) {
    const c = id ? find('contacts', id) : {};
    openModal({ title: id ? t('edit') : t('new_contact'), body: `<div class="form-grid">${field(t('f_name'), 'name', c.name)}${field(t('f_name_local'), 'name_local', c.name_local)}
      ${field(t('f_phone'), 'phone', c.phone, 'tel')}${field(t('f_relationship'), 'relationship', c.relationship)}${field(t('f_nicknames'), 'nicknames', (c.nicknames || []).join(', '))}
      ${field(t('f_pin'), 'pinned', c.pinned, 'checkbox')}</div>`,
      onSubmit: async v => {
        if (!v.name) { toast(t('required_title'), 'warn'); return false; }
        const args = { ...v, nicknames: v.nicknames ? v.nicknames.split(',').map(x => x.trim()).filter(Boolean) : [] };
        return ok(await run(id ? 'update_contact' : 'create_contact', id ? { contact_id: id, ...args } : args));
      } });
  },
  task(id) {
    const x = id ? find('tasks', id) : {}; const [d, tm] = splitDT(x.due_at);
    openModal({ title: id ? t('edit') : t('new_task'), body: `<div class="form-grid">${field(t('f_title'), 'title', x.title)}${select(t('f_priority'), 'priority', [['normal', t('p_normal')], ['high', t('p_high')], ['low', t('p_low')]], x.priority || 'normal')}
      ${field(t('f_date'), 'date', d, 'date')}${field(t('f_time'), 'time', tm, 'time')}${field(t('f_notes'), 'notes', x.notes, 'textarea')}</div>`,
      onSubmit: async v => {
        if (!v.title) { toast(t('required_title'), 'warn'); return false; }
        const args = { title: v.title, priority: v.priority, notes: v.notes };
        if (v.date) args.due_at = joinDT(v.date, v.time);
        if (id && !v.date) args.clear_due = !!x.due_at;
        return ok(await run(id ? 'update_task' : 'create_task', id ? { task_id: id, ...args } : args));
      } });
  },
  reminder(id) {
    const r = id ? find('reminders', id) : {}; const [d, tm] = splitDT(r.due_at || '');
    openModal({ title: id ? t('edit') : t('new_reminder'), body: `<p class="hint">${esc(t('app_reminder_note'))}</p><div class="form-grid">${field(t('f_title'), 'title', r.title)}
      ${select(t('f_importance'), 'importance', [['normal', t('p_normal')], ['high', t('p_high')], ['low', t('p_low')]], r.importance || 'normal')}
      ${field(t('f_date'), 'date', d || localNow().slice(0, 10), 'date')}${field(t('f_time'), 'time', tm, 'time')}
      ${select(t('f_repeat'), 'repeat', [['', t('r_never')], ['daily', t('r_daily')], ['weekly', t('r_weekly')], ['monthly', t('r_monthly')]], r.recurrence?.freq || '')}
      ${field(t('f_notes'), 'notes', r.notes, 'textarea')}</div>`,
      onSubmit: async v => {
        if (!v.title) { toast(t('required_title'), 'warn'); return false; }
        if (!v.date || !v.time) { toast(t('required_time'), 'warn'); return false; }
        const args = { title: v.title, due_at: `${v.date}T${v.time}`, importance: v.importance, notes: v.notes };
        if (v.repeat) args.recurrence = { freq: v.repeat, ...(v.repeat === 'daily' || v.repeat === 'weekly' ? { times: [v.time] } : {}) };
        else if (id) args.remove_recurrence = true;
        return ok(await run(id ? 'update_reminder' : 'create_reminder', id ? { reminder_id: id, ...args } : args));
      } });
  },
  event(id) {
    const e = id ? find('events', id) : {}; const [d, tm] = splitDT(e.starts_at || '');
    openModal({ title: id ? t('edit') : t('new_event'), body: `<div class="form-grid">${field(t('f_title'), 'title', e.title)}${field(t('f_place'), 'location', e.location)}
      ${field(t('f_date'), 'date', d, 'date')}${field(t('f_time'), 'time', tm, 'time')}
      ${id ? '' : select('⏰', 'remind', [['', '—'], ['30', '30 min'], ['60', '1 h'], ['1440', '1 day']], '60')}${field(t('f_notes'), 'notes', e.notes, 'textarea')}</div>`,
      onSubmit: async v => {
        if (!v.title) { toast(t('required_title'), 'warn'); return false; }
        if (!v.date || !v.time) { toast(t('required_time'), 'warn'); return false; }
        const args = { title: v.title, starts_at: `${v.date}T${v.time}`, location: v.location, notes: v.notes };
        if (!id && v.remind) args.remind_minutes_before = +v.remind;
        return ok(await run(id ? 'update_event' : 'create_event', id ? { event_id: id, ...args } : args));
      } });
  },
  note(id) {
    const n = id ? find('notes', id) : {};
    openModal({ title: id ? t('edit') : t('new_note'), body: `${field(t('f_title'), 'title', n.title)}${field(t('f_body'), 'body', n.body, 'textarea')}`,
      onSubmit: async v => {
        if (!v.body && !v.title) { toast(t('required_title'), 'warn'); return false; }
        return ok(await run(id ? 'update_note' : 'create_note', id ? { note_id: id, ...v } : { title: v.title, body: v.body || v.title }));
      } });
  },
  memory(id) {
    const m = id ? find('memories', id) : {};
    const kinds = ['fact', 'relationship', 'preference', 'important_date', 'routine', 'responsibility', 'vocabulary'];
    openModal({ title: id ? t('edit') : t('new_memory'), body: `${field(t('f_remember'), 'content', m.content)}${select(t('f_kind'), 'kind', kinds.map(k => [k, k.replace('_', ' ')]), m.kind || 'fact')}`,
      onSubmit: async v => {
        if (!v.content) { toast(t('required_title'), 'warn'); return false; }
        return ok(await run(id ? 'update_memory' : 'remember', id ? { memory_id: id, ...v } : v));
      } });
  },
  expense() {
    openModal({ title: t('new_expense'), body: `<div class="form-grid">${field(t('f_amount'), 'amount', '', 'number', 'min="1" step="any" inputmode="decimal"')}
      ${select(t('f_category'), 'category', ['groceries', 'medicine', 'bills', 'travel', 'household', 'other'].map(c => [c, c]), 'groceries')}
      ${field(t('f_date'), 'spent_on', localNow().slice(0, 10), 'date')}${field(t('f_notes'), 'note')}</div>`,
      onSubmit: async v => {
        if (!(+v.amount > 0)) { toast(t('required_title'), 'warn'); return false; }
        return ok(await run('add_expense', { amount: +v.amount, category: v.category, note: v.note, spent_on: v.spent_on }));
      } });
  },
  listItem() {
    const names = S().data.lists.map(l => l.name);
    openModal({ title: t('add_item'), body: `${field(t('f_item'), 'item')}${field(t('f_list'), 'list', names[0] || 'Shopping', 'text', 'list="list-names"')}<datalist id="list-names">${names.map(n => `<option value="${esc(n)}">`).join('')}</datalist>`,
      onSubmit: async v => {
        if (!v.item) { toast(t('required_title'), 'warn'); return false; }
        return ok(await run('add_list_items', { list_name: v.list || 'Shopping', items: v.item.split(',').map(s => s.trim()).filter(Boolean) }));
      } });
  },
  rule() {
    openModal({ title: t('new_rule'), body: `${field(t('f_name'), 'name', t('ob_followup'))}
      ${select(t('f_kind'), 'kind', [['reminder_unacknowledged', t('ob_followup')], ['task_overdue', t('overdue') + ' → 🔔'], ['event_upcoming', t('appointments') + ' → 🔔'], ['briefing', t('ob_briefing')]], 'reminder_unacknowledged')}
      <div class="form-grid">${field('min', 'minutes', '30', 'number', 'min="1"')}${field(t('f_time'), 'time', '08:00', 'time')}</div>`,
      onSubmit: async v => {
        const trigger = v.kind === 'briefing' ? { type: 'schedule', time: v.time } : { type: v.kind, minutes: +v.minutes || 30 };
        return ok(await run('create_automation', { name: v.name || t('new_rule'), trigger, action: { type: v.kind === 'briefing' ? 'daily_briefing' : 'notify' } }));
      } });
  },
  alarm() {
    openModal({ title: t('set_system_alarm'), body: `<p class="hint">${esc(t('app_reminder_note'))}</p>${field(t('f_time'), 'time', '07:00', 'time')}${field(t('f_title'), 'label')}`,
      submit: t('set_system_alarm'), onSubmit: async v => {
        const res = await run('prepare_system_alarm', { time: v.time, label: v.label }, { quiet: true });
        const url = res.client_actions?.[0]?.url;
        if (url) location.href = url;
        return ok(res);
      } });
  },
};

function openContactApp(id, channel) {
  const c = find('contacts', id);
  if (!c?.phone) { toast(t('f_phone') + '?', 'warn'); return; }
  const num = c.phone.replace(/[^\d+]/g, '');
  const wa = num.replace(/^\+/, '').length === 10 ? '91' + num.replace(/^\+/, '') : num.replace(/^\+/, '');
  const url = channel === 'call' ? `tel:${num}` : channel === 'sms' ? `sms:${num}` : `https://wa.me/${wa}`;
  api.action('contact_person', { contact_id: id, channel }, { confirmed: true }); // recorded in action history
  if (channel === 'whatsapp') window.open(url, '_blank', 'noopener'); else location.href = url;
}

const ACTS = {
  'new-task': () => FORMS.task(), 'edit-task': id => FORMS.task(id), 'new-reminder': () => FORMS.reminder(), 'edit-reminder': id => FORMS.reminder(id),
  'new-contact': () => FORMS.contact(), 'edit-contact': id => FORMS.contact(id), 'new-event': () => FORMS.event(), 'edit-event': id => FORMS.event(id),
  'new-note': () => FORMS.note(), 'edit-note': id => FORMS.note(id), 'new-memory': () => FORMS.memory(), 'edit-memory': id => FORMS.memory(id),
  'new-expense': () => FORMS.expense(), 'new-list-item': () => FORMS.listItem(), 'new-rule': () => FORMS.rule(), 'system-alarm': () => FORMS.alarm(),
  'complete-task': id => { const x = find('tasks', id); run('complete_task', { task_id: id, done: x?.status !== 'done' }); },
  'complete-reminder': id => run('complete_reminder', { id }), 'snooze-reminder': id => run('snooze_reminder', { reminder_id: id, minutes: 10 }),
  pin: id => { const c = find('contacts', id); run('update_contact', { contact_id: id, pinned: !c.pinned }); },
  call: id => openContactApp(id, 'call'), sms: id => openContactApp(id, 'sms'), whatsapp: id => openContactApp(id, 'whatsapp'),
  'toggle-item': id => run('update_list_item', { item_id: id }, { quiet: true }), 'remove-item': id => run('update_list_item', { item_id: id, remove: true }),
  'clear-list': name => run('clear_list', { list_name: name, only_done: true }, { confirmed: true }),
  'toggle-rule': id => { const r = find('automation_rules', id); run('update_automation', { rule_id: id, active: !r.active }); },
  'notif-done': id => api.actNotification(id, 'done').then(r => { toast(r.status === 'succeeded' ? '✓ ' + r.summary : '⚠ ' + (r.error || r.status)); api.scheduleReload(); }),
  'notif-snooze': id => api.actNotification(id, 'snooze').then(r => { toast('✓ ' + r.summary); api.scheduleReload(); }),
  'notif-read': id => api.actNotification(id, 'read').then(() => api.scheduleReload()),
  'read-all': () => run('mark_notifications_read', {}),
  'ui-undo': () => run('restore_interface', { action: 'undo' }), 'ui-reset': () => run('restore_interface', { action: 'reset' }),
  'ui-restore': v => run('restore_interface', { action: 'restore', version: +v }),
  undo: op => run('undo_last_action', { operation_id: op }).then(() => loadHistory()),
  'enable-notifications': async () => { if ('Notification' in window) { const p = await Notification.requestPermission(); toast(p); render(); } },
  wipe: () => confirmDialog(t('s_wipe') + '?', async () => { await api.wipe(); localStorage.clear(); location.reload(); }),
};
for (const [kind, tool, table, key] of [['task', 'delete_task', 'tasks', 'title'], ['reminder', 'cancel_reminder', 'reminders', 'title'], ['contact', 'delete_contact', 'contacts', 'name'],
  ['event', 'delete_event', 'events', 'title'], ['note', 'delete_note', 'notes', 'title'], ['memory', 'forget_memory', 'memories', 'content'],
  ['expense', 'delete_expense', 'expenses', 'category'], ['rule', 'delete_automation', 'automation_rules', 'name']]) {
  ACTS[`delete-${kind}`] = id => confirmDialog(t('confirm_delete', { x: find(table, id)?.[key] || '' }), async () => ok(await run(tool, { id }, { confirmed: true })));
}

const QUICK = {
  add_task: () => FORMS.task(), add_reminder: () => FORMS.reminder(), add_contact: () => FORMS.contact(), add_note: () => FORMS.note(),
  add_expense: () => FORMS.expense(), open_calendar: () => go('calendar'), open_lists: () => go('lists'), talk: () => document.querySelector('#voice-fab').click(),
  call_pinned: () => go('contacts'),
};

// ---- settings ------------------------------------------------------------------------
async function onSetting(el) {
  const [kind, key] = el.dataset.setting.split(':');
  const v = el.type === 'checkbox' ? el.checked : el.value;
  if (kind === 'ui') {
    const args = { theme: { theme: v ? 'dark' : 'light' }, high_contrast: { high_contrast: v }, text_scale: { text_scale: +v }, button_scale: { button_scale: +v },
      nav_mode: { nav_mode: v ? 'simple' : 'full', nav_items: v ? SIMPLE_NAV : ALL_SCREENS } }[key];
    return run('update_interface', { ...args, reason: `settings: ${key}` }, { quiet: true });
  }
  if (key.startsWith('perm_')) return run('update_permissions', { [key.slice(5)]: v }, { confirmed: true });
  const map = { name: 'name', city: 'city', quiet_start: 'quiet_start', quiet_end: 'quiet_end', quiet_hours_enabled: 'quiet_hours_enabled', proactive: 'proactive',
    speak_notifications: 'speak_notifications', memory_consent: 'memory_consent' };
  if (map[key]) return run('update_preferences', { [map[key]]: v });
}

// ---- async panels --------------------------------------------------------------------------
async function loadHistory() {
  const box = $('#history-list'); if (!box) return;
  try {
    const rows = await api.getHistory();
    box.innerHTML = rows.length ? rows.map(r => `<div class="list-row"><span class="row-icon">${r.source === 'voice' ? '🎙' : r.source === 'system' ? '⚙' : '👆'}</span>
      <div class="row-main"><b>${esc(r.summary || r.tool)}</b><small>${esc([r.status, r.error, fmtWhen(r.created_at)].filter(Boolean).join(' · '))}</small></div>
      ${r.undoable && r.status === 'succeeded' ? `<button class="secondary" data-act="undo" data-id="${esc(r.operation_id)}">↶ ${esc(t('undo'))}</button>` : ''}</div>`).join('') : `<div class="empty">${esc(t('empty_generic'))}</div>`;
  } catch { box.innerHTML = `<div class="empty">${esc(t('v_offline'))}</div>`; }
}
async function loadServices() {
  const box = $('#services-list'); if (!box) return;
  try {
    const rows = await api.getServices();
    const speech = !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    rows.push({ name: 'Speech recognition (this browser)', status: speech ? (window.isSecureContext ? 'available' : 'needs https') : 'not supported', detail: 'Web Speech API' });
    rows.push({ name: 'Phone notifications (this browser)', status: 'Notification' in window ? Notification.permission : 'not supported', detail: 'Shown while Drishti is open or in the background.' });
    box.innerHTML = rows.map(r => `<div class="list-row"><span class="row-icon">🔌</span><div class="row-main"><b>${esc(r.name)}</b><small>${esc(r.detail || '')}</small></div><span class="pill ${/connected|running|enabled|available|granted|via_links/.test(r.status) ? '' : 'amber'}">${esc(r.status)}</span></div>`).join('');
  } catch { box.innerHTML = `<div class="empty">${esc(t('v_offline'))}</div>`; }
}
async function loadVersions() {
  const box = $('#versions-list'); if (!box) return;
  try {
    const rows = await api.getVersions();
    box.innerHTML = rows.slice(0, 8).map(v => `<div class="list-row"><div class="row-main"><b>v${v.version} · ${esc(v.reason)}</b><small>${esc(fmtWhen(v.created_at))}</small></div>
      ${v.is_current ? '<span class="pill">✓</span>' : `<button class="secondary" data-act="ui-restore" data-id="${v.version}">${esc(t('s_restore'))}</button>`}</div>`).join('');
  } catch {}
}
let weatherCache = { at: 0, html: '' };
async function loadWeather() {
  const el = $('#view [data-weather]'); if (!el || !S().user.prefs.city) return;
  if (Date.now() - weatherCache.at < 30 * 60 * 1000) { el.innerHTML = weatherCache.html; return; }
  const res = await api.action('get_weather', {});
  const d = res.data;
  weatherCache = { at: Date.now(), html: res.status === 'succeeded' ? `<p class="big-number">${Math.round(d.temperature_c)}°C</p><p>${esc(d.condition)} · ${esc(d.place)}</p><small>↑${d.max_c}° ↓${d.min_c}° · ☔ ${d.rain_chance ?? '–'}%</small>` : `<small>${esc(res.error || '')}</small>` };
  if ($('#view [data-weather]')) $('#view [data-weather]').innerHTML = weatherCache.html;
}

// ---- events ------------------------------------------------------------------------------
function wire() {
  document.addEventListener('click', e => {
    const nav = e.target.closest('[data-screen]');
    if (nav) { e.preventDefault(); go(nav.dataset.screen); return; }
    const a = e.target.closest('[data-act]');
    if (a && ACTS[a.dataset.act]) { e.stopPropagation(); ACTS[a.dataset.act](a.dataset.id); return; }
    const q = e.target.closest('[data-qa]');
    if (q && QUICK[q.dataset.qa]) { QUICK[q.dataset.qa](); return; }
    const l = e.target.closest('[data-lang]');
    if (l) { run('update_preferences', { language: l.dataset.lang }); return; }
    const r = e.target.closest('#view [data-ref]');
    if (r && !e.target.closest('button,a,input')) {
      const id = r.dataset.ref.split(':')[1];
      selected.has(id) ? selected.delete(id) : selected.add(id);
      $$('#view [data-ref]').forEach(el => el.classList.toggle('selected', selected.has(el.dataset.ref.split(':')[1])));
    }
  });
  document.addEventListener('change', e => { const s = e.target.closest('[data-setting]'); if (s) onSetting(s); });
  document.addEventListener('input', e => { if (e.target.matches('[data-search]')) filterRows(e.target.value); });
  document.addEventListener('focusout', () => setTimeout(() => { if (pendingRender) render(); }, 50));
  $('#menu-toggle').onclick = () => $('.sidebar').classList.toggle('open');
  $('#modal').addEventListener('close', () => pendingRender && render());
  window.addEventListener('hashchange', () => { const h = location.hash.slice(1); if (h && h !== screen) go(h); });
  window.addEventListener('online', () => api.flushOutbox().then(n => n && toast('✓ ' + n)));

  api.on('state', () => render());
  api.on('flushed', n => toast(`✓ ${n}`));
  api.on('connection', okc => { $('#conn-dot').classList.toggle('off', !okc); });
  api.on('notification', ({ notification: n }) => {
    toast('🔔 ' + n.title);
    if ('Notification' in window && Notification.permission === 'granted') {
      navigator.serviceWorker?.getRegistration().then(reg => reg ? reg.showNotification(n.title, { body: n.body, tag: n.id, icon: '/icon.svg', requireInteraction: n.importance === 'high' })
        : new Notification(n.title, { body: n.body }));
    }
    if (S()?.user.prefs.speak_notifications) speakNotification(n); // speakNotification waits out an active turn
  });
}

async function boot() {
  wire();
  initVoice({ getContext, navigate: (s, id) => go(s, id) });
  const start = location.hash.slice(1);
  if (ALL_SCREENS.includes(start)) screen = start;
  try { await api.loadState(); }
  catch (e) {
    const msg = String(e.message).startsWith('401') ? 'Access key required: open this page once as …/?key=YOUR_KEY' : t('v_offline');
    $('#view').innerHTML = `<div class="card empty">${esc(msg)}</div>`;
  }
  api.connect();
  if (S() && !S().user.onboarded && !api.store.fromCache) startOnboarding(() => api.loadState().then(() => go('home')));
  if (S()?.pending?.length) showPending(S().pending);
  if ('serviceWorker' in navigator && location.protocol.startsWith('http')) navigator.serviceWorker.register('/sw.js').catch(() => {});
  setInterval(() => screen === 'home' && !document.hidden && render(), 60000); // keep "today" fresh
}

void lang; void describeRec;
boot();
