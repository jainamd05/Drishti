// Component registry for the adaptive home screen. The server stores a validated JSON
// layout ({type, size, emphasis, props}); this file maps each type to a renderer. The AI
// can only choose and configure these components; it never ships code to the browser.
import { lang, t } from './i18n.js';
import { addDays, cardHead, describeRec, empty, esc, fmtDateLong, fmtWhen, localNow, money, todayISO } from './ui.js';

export function row({ ref, icon = '•', title, sub = '', pills = '', buttons = '', cls = '' }) {
  return `<div class="list-row ${cls}" data-ref="${esc(ref)}" data-title="${esc(title)}" tabindex="0">
    <span class="row-icon" aria-hidden="true">${icon}</span>
    <div class="row-main"><b>${esc(title)}</b>${sub ? `<small>${sub}</small>` : ''}</div>${pills}<div class="row-actions">${buttons}</div></div>`;
}
export const btn = (act, id, label, icon, extra = '') =>
  `<button class="mini-button" data-act="${act}" data-id="${esc(id)}" aria-label="${esc(label)}" title="${esc(label)}" ${extra}>${icon}</button>`;

export const openTasks = d => d.tasks.filter(x => x.status === 'open');
export const activeReminders = d => d.reminders.filter(r => r.status === 'active');
export const unread = d => d.notifications.filter(n => n.status === 'unread');

export function taskRow(x) {
  const late = x.due_at && x.due_at.slice(0, 10) < todayISO();
  return row({
    ref: `task:${x.id}`, icon: x.status === 'done' ? '✓' : '○', title: x.title, cls: x.status === 'done' ? 'is-done' : '',
    sub: [fmtWhen(x.due_at), x.recurrence ? describeRec(x.recurrence) : '', x.depends_on?.length ? '⛓' : ''].filter(Boolean).map(esc).join(' · '),
    pills: (x.priority === 'high' ? `<span class="pill amber">${esc(t('important'))}</span>` : '') + (late && x.status === 'open' ? `<span class="pill red">${esc(t('overdue'))}</span>` : ''),
    buttons: btn('complete-task', x.id, t('done'), x.status === 'done' ? '↺' : '✓'),
  });
}
export function reminderRow(r, withActions = true) {
  const when = r.snoozed_until || r.due_at;
  return row({
    ref: `reminder:${r.id}`, icon: '⏰', title: r.title,
    sub: [fmtWhen(when), r.recurrence ? describeRec(r.recurrence) : ''].filter(Boolean).map(esc).join(' · '),
    pills: r.importance === 'high' ? `<span class="pill amber">${esc(t('important'))}</span>` : '',
    buttons: withActions ? btn('complete-reminder', r.id, t('done'), '✓') + btn('snooze-reminder', r.id, t('snooze'), 'z') : '',
  });
}
export function contactTile(c) {
  const rel = c.relationship ? esc(c.relationship) : '';
  return `<div class="contact-tile" data-ref="contact:${esc(c.id)}" data-title="${esc(c.name)}" tabindex="0">
    <span class="avatar big">${esc((c.name_local || c.name).slice(0, 1).toUpperCase())}</span>
    <b>${esc(c.name)}</b><small>${rel || '&nbsp;'}</small>
    <div class="tile-actions">${c.phone ? btn('call', c.id, `${t('call')} ${c.name}`, '📞', 'data-big') + btn('whatsapp', c.id, `WhatsApp ${c.name}`, '💬', 'data-big') : ''}</div></div>`;
}

function applyFilter(items, filter, dateField) {
  const today = todayISO(), week = addDays(today, 7);
  const f = {
    today: x => (x[dateField] || '').slice(0, 10) === today,
    overdue: x => x[dateField] && x[dateField].slice(0, 10) < today,
    important: x => x.priority === 'high' || x.importance === 'high',
    pinned: x => x.pinned, open: x => x.status !== 'done',
    this_week: x => x[dateField] && x[dateField].slice(0, 10) <= week,
  }[filter];
  return f ? items.filter(f) : items;
}
function applySort(items, sort, dateField) {
  const by = {
    due: (a, b) => (a[dateField] || '9999').localeCompare(b[dateField] || '9999'),
    priority: (a, b) => (b.priority === 'high') - (a.priority === 'high'),
    name: (a, b) => (a.name || a.title || '').localeCompare(b.name || b.title || ''),
    recent: (a, b) => (b.updated_at || '').localeCompare(a.updated_at || ''),
  }[sort];
  return by ? [...items].sort(by) : items;
}

function hourGreeting() {
  const h = new Date().getHours();
  return h < 12 ? t('good_morning') : h < 17 ? t('good_afternoon') : t('good_evening');
}

export const COMPONENTS = {
  greeting(c, s) {
    const d = s.data, today = todayISO();
    const n = openTasks(d).filter(x => (x.due_at || '').slice(0, 10) <= today && x.due_at).length + activeReminders(d).filter(r => r.due_at.slice(0, 10) === today).length;
    return `<article class="card greeting" data-c="greeting"><span class="eyebrow">${esc(fmtDateLong().toUpperCase())}</span>
      <h2>${esc(hourGreeting())}${s.user.name ? ', ' + esc(s.user.name) : ''}</h2>
      <p>${esc(n ? t('greeting_open', { n }) : t('greeting_clear'))}</p>
      <div class="greeting-actions"><button class="primary" data-voice>${esc(t('v_talk'))} 🎙</button>
      <button class="secondary" data-screen="calendar">${esc(t('c_today_schedule'))}</button></div></article>`;
  },
  stats(c, s) {
    const d = s.data, today = todayISO();
    const due = openTasks(d).filter(x => (x.due_at || '').slice(0, 10) === today).length + activeReminders(d).filter(r => r.due_at.slice(0, 10) === today).length;
    const stat = (n, label, screen) => `<button class="stat" data-screen="${screen}"><strong>${n}</strong><span>${esc(label)}</span></button>`;
    return `<div class="stats" data-c="stats">${stat(due, t('stat_today'), 'calendar')}${stat(d.contacts.length, t('stat_people'), 'contacts')}${stat(unread(d).length, t('stat_unread'), 'notifications')}</div>`;
  },
  today_schedule(c, s) {
    const d = s.data, today = todayISO();
    const items = [
      ...d.events.filter(e => e.starts_at.slice(0, 10) === today).map(e => ({ at: e.starts_at, html: row({ ref: `event:${e.id}`, icon: '📅', title: e.title, sub: esc([fmtWhen(e.starts_at), e.location].filter(Boolean).join(' · ')) }) })),
      ...activeReminders(d).filter(r => (r.snoozed_until || r.due_at).slice(0, 10) === today).map(r => ({ at: r.snoozed_until || r.due_at, html: reminderRow(r) })),
      ...openTasks(d).filter(x => (x.due_at || '').slice(0, 10) === today).map(x => ({ at: x.due_at, html: taskRow(x) })),
    ].sort((a, b) => a.at.localeCompare(b.at)).slice(0, c.props.limit || 8);
    return section(c, t('c_today_schedule'), items.length ? `<div class="list">${items.map(i => i.html).join('')}</div>` : empty(t('greeting_clear')), 'calendar');
  },
  reminders(c, s) {
    let items = applyFilter(activeReminders(s.data), c.props.filter, 'due_at');
    items = applySort(items, c.props.sort || 'due', 'due_at').slice(0, c.props.limit || 5);
    return section(c, t('c_reminders'), items.length ? `<div class="list">${items.map(r => reminderRow(r)).join('')}</div>` : empty(), 'reminders');
  },
  tasks(c, s) {
    let items = applyFilter(openTasks(s.data), c.props.filter === 'open' ? null : c.props.filter, 'due_at');
    items = applySort(items, c.props.sort || 'due', 'due_at').slice(0, c.props.limit || 5);
    return section(c, t('c_tasks'), items.length ? `<div class="list">${items.map(taskRow).join('')}</div>` : empty(), 'tasks');
  },
  contacts(c, s) {
    let items = s.data.contacts;
    const f = c.props.filter || 'pinned';
    if (f === 'pinned' || f === 'important') items = items.filter(x => x.pinned);
    items = applySort(items, c.props.sort, 'name').slice(0, c.props.limit || 6);
    return section(c, t('c_contacts'), items.length ? `<div class="tiles">${items.map(contactTile).join('')}</div>` : empty(t('empty_contacts')), 'contacts');
  },
  quick_actions(c) {
    const acts = c.props.actions || ['add_task', 'add_reminder', 'add_contact', 'add_note'];
    return section(c, t('c_quick_actions'), `<div class="quick-grid">${acts.map(a => `<button class="quick" data-qa="${a}"><span>${QA_ICONS[a] || '＋'}</span>${esc(t('qa_' + a))}</button>`).join('')}</div>`);
  },
  notifications(c, s) {
    const items = unread(s.data).slice(0, c.props.limit || 4);
    return section(c, t('c_notifications'), items.length ? `<div class="list">${items.map(notificationRow).join('')}</div>` : empty(), 'notifications');
  },
  notes(c, s) {
    const items = s.data.notes.slice(0, c.props.limit || 3);
    return section(c, t('c_notes'), items.length ? `<div class="list">${items.map(n => row({ ref: `note:${n.id}`, icon: '📝', title: n.title, sub: esc(n.body.slice(0, 80)) })).join('')}</div>` : empty(), 'notes');
  },
  shopping_list(c, s) {
    const name = (c.props.list_name || 'Shopping').toLowerCase();
    const list = s.data.lists.find(l => l.name.toLowerCase() === name) || s.data.lists[0];
    const items = list ? s.data.list_items.filter(i => i.list_id === list.id).slice(0, c.props.limit || 8) : [];
    return section(c, list ? list.name : t('c_shopping_list'), items.length ? `<div class="list">${items.map(listItemRow).join('')}</div>` : empty(), 'lists');
  },
  expenses(c, s) {
    const month = localNow().slice(0, 7);
    const rows = s.data.expenses.filter(e => e.spent_on.startsWith(month));
    const by = {}; rows.forEach(e => { by[e.category] = (by[e.category] || 0) + e.amount; });
    const total = rows.reduce((a, e) => a + e.amount, 0);
    return section(c, t('c_expenses'), rows.length ? `<p class="big-number">${money(total)}</p>${barChart(by)}` : empty(), 'expenses');
  },
  calendar_week(c, s) {
    const today = todayISO();
    const days = [...Array(7)].map((_, i) => addDays(today, i));
    const cells = days.map(day => {
      const ev = s.data.events.filter(e => e.starts_at.startsWith(day)).length;
      const rem = activeReminders(s.data).filter(r => r.due_at.startsWith(day)).length;
      const tk = openTasks(s.data).filter(x => (x.due_at || '').startsWith(day)).length;
      const label = new Intl.DateTimeFormat(document.documentElement.lang || 'en', { weekday: 'short', day: 'numeric' }).format(new Date(day + 'T12:00:00'));
      return `<button class="day-cell ${day === today ? 'today' : ''}" data-screen="calendar"><b>${esc(label)}</b><span>${ev ? '📅' + ev : ''} ${rem ? '⏰' + rem : ''} ${tk ? '✓' + tk : ''}</span></button>`;
    }).join('');
    return section(c, t('c_calendar_week'), `<div class="week">${cells}</div>`, 'calendar');
  },
  memory(c, s) {
    const items = s.data.memories.slice(0, c.props.limit || 4);
    return section(c, t('c_memory'), items.length ? `<div class="list">${items.map(m => row({ ref: `memory:${m.id}`, icon: '✧', title: m.content, sub: esc(m.kind) })).join('')}</div>` : empty(), 'memory');
  },
  weather(c, s) {
    return section(c, t('c_weather'), `<div class="weather" data-weather><span class="muted-p">${esc(s.user.prefs.city || '—')}</span></div>`);
  },
};

const QA_ICONS = { add_task: '✓', add_reminder: '⏰', add_contact: '👤', add_note: '📝', add_expense: '₹', call_pinned: '📞', open_calendar: '📅', open_lists: '🛒', talk: '🎙' };

function section(c, fallbackTitle, body, screen) {
  const title = c.title || fallbackTitle;
  return `<article class="card ${c.size === 'half' ? 'half' : 'full'} ${c.emphasis === 'high' ? 'emphasis' : ''}" data-c="${c.type}">
    ${cardHead(title, '', screen ? `<button class="text-link" data-screen="${screen}">${esc(t('view_all'))} →</button>` : '')}${body}</article>`;
}

export function notificationRow(n) {
  const buttons = n.ref_type === 'reminder' || n.ref_type === 'task'
    ? btn('notif-done', n.id, t('done'), '✓') + (n.ref_type === 'reminder' ? btn('notif-snooze', n.id, t('snooze'), 'z') : '')
    : btn('notif-read', n.id, t('done'), '✓');
  return row({ ref: `notification:${n.id}`, icon: n.kind === 'reminder' ? '⏰' : n.kind === 'briefing' ? '☀' : '🔔', title: n.title,
    sub: esc([n.body, fmtWhen(n.created_at)].filter(Boolean).join(' · ')), cls: n.status === 'unread' ? 'unread' : '',
    pills: n.importance === 'high' ? `<span class="pill amber">${esc(t('important'))}</span>` : '', buttons });
}
export function listItemRow(i) {
  return row({ ref: `list_item:${i.id}`, icon: i.done ? '☑' : '☐', title: (i.quantity ? i.quantity + ' ' : '') + i.text, cls: i.done ? 'is-done' : '',
    buttons: btn('toggle-item', i.id, t('done'), i.done ? '↺' : '✓') + btn('remove-item', i.id, t('delete'), '×') });
}
export function barChart(by) {
  const entries = Object.entries(by).sort((a, b) => b[1] - a[1]);
  const max = Math.max(...entries.map(e => e[1]), 1);
  return `<div class="bars" role="img" aria-label="${esc(entries.map(([k, v]) => `${k} ${money(v)}`).join(', '))}">${entries.map(([k, v]) =>
    `<div class="bar-row"><span>${esc(k)}</span><div class="bar"><i style="width:${Math.max(4, (v / max) * 100)}%"></i></div><b>${money(v)}</b></div>`).join('')}</div>`;
}

export function renderHome(state) {
  const comps = state.ui.config.home;
  return `<div class="dashboard">${comps.map(c => (COMPONENTS[c.type] || (() => ''))(c, state)).join('')}</div>`;
}
void lang;
