// Full screens. Every list row carries data-ref="type:id" so the assistant can resolve
// "this one" / "the second item" from what is actually on screen.
import { LANGUAGE_NAMES, t } from './i18n.js';
import { activeReminders, barChart, btn, contactTile, listItemRow, notificationRow, reminderRow, row, taskRow } from './components.js';
import { cardHead, describeRec, empty, esc, fmtWhen, localNow, money, todayISO } from './ui.js';

const toolbar = (info, addAct, addLabel, search = true) => `<div class="screen-toolbar"><p>${esc(info)}</p>
  ${search ? `<input class="search" data-search placeholder="${esc(t('search'))}" aria-label="${esc(t('search'))}">` : ''}
  ${addAct ? `<button class="primary" data-act="${addAct}">＋ ${esc(addLabel)}</button>` : ''}</div>`;

export const SCREENS = {
  tasks(s) {
    const d = s.data, open = d.tasks.filter(x => x.status === 'open'), done = d.tasks.filter(x => x.status === 'done');
    const children = id => d.tasks.filter(x => x.parent_id === id);
    const top = open.filter(x => !x.parent_id || !d.tasks.some(p => p.id === x.parent_id));
    const render = x => taskRow(x).replace('<div class="row-actions">', `<div class="row-actions">${btn('edit-task', x.id, t('edit'), '✎')}${btn('delete-task', x.id, t('delete'), '×')}`)
      + (children(x.id).length ? `<div class="subtasks">${children(x.id).map(render).join('')}</div>` : '');
    return toolbar(t('open_items', { n: open.length }), 'new-task', t('new_task')) +
      `<article class="card">${top.length ? `<div class="list">${top.map(render).join('')}</div>` : empty()}</article>` +
      (done.length ? `<article class="card"><details><summary>${esc(t('done'))} (${done.length})</summary><div class="list">${done.slice(0, 30).map(render).join('')}</div></details></article>` : '');
  },
  reminders(s) {
    const items = activeReminders(s.data);
    const withEdit = r => reminderRow(r).replace('<div class="row-actions">', `<div class="row-actions">${btn('edit-reminder', r.id, t('edit'), '✎')}${btn('delete-reminder', r.id, t('delete'), '×')}`);
    return toolbar(t('open_items', { n: items.length }), 'new-reminder', t('new_reminder')) +
      `<p class="info-line">ℹ ${esc(t('app_reminder_note'))} <button class="text-link" data-act="system-alarm">${esc(t('set_system_alarm'))} →</button></p>` +
      `<article class="card">${items.length ? `<div class="list">${items.map(withEdit).join('')}</div>` : empty()}</article>`;
  },
  calendar(s) {
    const d = s.data, today = todayISO();
    const entries = [
      ...d.events.filter(e => e.starts_at.slice(0, 10) >= today).map(e => ({ at: e.starts_at, html: row({ ref: `event:${e.id}`, icon: '📅', title: e.title,
        sub: esc([fmtWhen(e.starts_at), e.location].filter(Boolean).join(' · ')), buttons: btn('edit-event', e.id, t('edit'), '✎') + btn('delete-event', e.id, t('delete'), '×') }) })),
      ...activeReminders(d).map(r => ({ at: r.snoozed_until || r.due_at, html: reminderRow(r) })),
      ...d.tasks.filter(x => x.status === 'open' && x.due_at).map(x => ({ at: x.due_at, html: taskRow(x) })),
    ].sort((a, b) => a.at.localeCompare(b.at));
    const groups = {};
    entries.forEach(e => { (groups[e.at.slice(0, 10)] ||= []).push(e.html); });
    return toolbar('', 'new-event', t('new_event'), false) + (entries.length ? Object.entries(groups).map(([day, rows]) =>
      `<article class="card">${cardHead(fmtWhen(day))}<div class="list">${rows.join('')}</div></article>`).join('') : `<article class="card">${empty()}</article>`);
  },
  contacts(s) {
    const d = s.data;
    const r = c => row({ ref: `contact:${c.id}`, icon: c.pinned ? '★' : '👤', title: c.name + (c.name_local ? ` · ${c.name_local}` : ''),
      sub: esc([c.relationship, (c.nicknames || []).join(', '), c.phone].filter(Boolean).join(' · ')),
      buttons: btn('pin', c.id, t('pinned'), c.pinned ? '★' : '☆') + (c.phone ? btn('call', c.id, t('call'), '📞') + btn('sms', c.id, t('message'), '✉') : '') + btn('edit-contact', c.id, t('edit'), '✎') + btn('delete-contact', c.id, t('delete'), '×') });
    const pinned = d.contacts.filter(c => c.pinned);
    return toolbar(`${d.contacts.length} ${t('stat_people')}`, 'new-contact', t('new_contact')) +
      (pinned.length ? `<article class="card">${cardHead(t('c_contacts'))}<div class="tiles">${pinned.map(contactTile).join('')}</div></article>` : '') +
      `<article class="card">${d.contacts.length ? `<div class="list">${d.contacts.map(r).join('')}</div>` : empty()}<p class="hint">${esc(t('select_hint'))}</p></article>`;
  },
  notes(s) {
    const notes = s.data.notes;
    return toolbar(`${notes.length}`, 'new-note', t('new_note')) + (notes.length ? `<div class="note-grid">${notes.map(n =>
      `<article class="card note-card" data-ref="note:${esc(n.id)}" data-title="${esc(n.title)}" tabindex="0"><div class="card-head"><h2>${esc(n.title)}</h2>
      <div class="row-actions">${btn('edit-note', n.id, t('edit'), '✎')}${btn('delete-note', n.id, t('delete'), '×')}</div></div><p>${esc(n.body)}</p>
      <footer>${esc(fmtWhen(n.updated_at))}</footer></article>`).join('')}</div>` : `<article class="card">${empty()}</article>`);
  },
  lists(s) {
    const d = s.data;
    const lists = d.lists.length ? d.lists : [];
    return toolbar('', 'new-list-item', t('add_item'), false) + (lists.length ? lists.map(l => {
      const items = d.list_items.filter(i => i.list_id === l.id);
      return `<article class="card">${cardHead(l.name, `${items.filter(i => !i.done).length} / ${items.length}`, items.some(i => i.done) ? `<button class="text-link" data-act="clear-list" data-id="${esc(l.name)}">${esc(t('clear_done'))}</button>` : '')}
        ${items.length ? `<div class="list">${items.map(listItemRow).join('')}</div>` : empty()}</article>`;
    }).join('') : `<article class="card">${empty()}</article>`);
  },
  expenses(s) {
    const month = localNow().slice(0, 7);
    const rows = s.data.expenses.filter(e => e.spent_on.startsWith(month));
    const by = {}; rows.forEach(e => { by[e.category] = (by[e.category] || 0) + e.amount; });
    const total = rows.reduce((a, e) => a + e.amount, 0);
    return toolbar('', 'new-expense', t('new_expense'), false) +
      `<article class="card">${cardHead(t('c_expenses'))}<p class="big-number">${money(total)}</p>${rows.length ? barChart(by) : empty()}</article>` +
      `<article class="card"><div class="list">${s.data.expenses.slice(0, 60).map(e => row({ ref: `expense:${e.id}`, icon: '₹', title: `${money(e.amount)} · ${e.category}`,
        sub: esc([e.note, fmtWhen(e.spent_on)].filter(Boolean).join(' · ')), buttons: btn('delete-expense', e.id, t('delete'), '×') })).join('') || empty()}</div></article>`;
  },
  notifications(s) {
    const items = s.data.notifications;
    return `<div class="screen-toolbar"><p>${items.filter(n => n.status === 'unread').length} ${esc(t('stat_unread'))}</p><button class="secondary" data-act="read-all">${esc(t('mark_all_read'))}</button></div>` +
      `<article class="card">${items.length ? `<div class="list">${items.map(notificationRow).join('')}</div>` : empty()}</article>`;
  },
  memory(s) {
    const items = s.data.memories;
    return toolbar(t('memory_intro'), 'new-memory', t('new_memory'), false) + `<article class="card">${items.length ? `<div class="list">${items.map(m => row({
      ref: `memory:${m.id}`, icon: '✧', title: m.content, sub: esc([m.kind, m.subject, m.source === 'contact' ? '👤' : ''].filter(Boolean).join(' · ')),
      buttons: btn('edit-memory', m.id, t('edit'), '✎') + btn('delete-memory', m.id, t('delete'), '×') })).join('')}</div>` : empty(t('memory_intro'))}</article>`;
  },
  automations(s) {
    const rules = s.data.automation_rules;
    return toolbar(t('rules_intro'), 'new-rule', t('new_rule'), false) + `<article class="card">${rules.length ? `<div class="list">${rules.map(r => row({
      ref: `automation:${r.id}`, icon: '⟳', title: r.name, sub: esc(r.description + (r.fire_count ? ` · ${r.fire_count}×` : '')),
      pills: `<span class="pill ${r.active ? '' : 'amber'}">${esc(r.active ? t('active') : t('paused'))}</span>`,
      buttons: btn('toggle-rule', r.id, r.active ? t('paused') : t('active'), r.active ? '⏸' : '▶') + btn('delete-rule', r.id, t('delete'), '×') })).join('')}</div>` : empty(t('rules_intro'))}</article>`;
  },
  activity() {
    return `<p class="info-line">${esc(t('history_intro'))}</p><article class="card"><div class="list" id="history-list"><div class="empty">…</div></div></article>`;
  },
  services() {
    return `<article class="card"><div class="list" id="services-list"><div class="empty">…</div></div></article>`;
  },
  settings(s) {
    const u = s.user, p = u.prefs, ap = s.ui.config.appearance, nav = s.ui.config.navigation;
    const toggle = (label, key, on, kind = 'pref') => `<div class="setting-row"><div><b>${esc(label)}</b></div><input class="switch" type="checkbox" data-setting="${kind}:${key}" ${on ? 'checked' : ''} aria-label="${esc(label)}"></div>`;
    const range = (label, key, val, min, max) => `<div class="setting-row"><div><b>${esc(label)}</b></div><input type="range" min="${min}" max="${max}" step="0.1" value="${val}" data-setting="ui:${key}" aria-label="${esc(label)}"></div>`;
    return `<div class="settings-grid">
    <article class="card">${cardHead(t('s_language'))}
      <div class="lang-grid">${Object.entries(LANGUAGE_NAMES).map(([k, v]) => `<button class="lang ${u.language === k ? 'active' : ''}" data-lang="${k}">${esc(v)}</button>`).join('')}</div>
      <div class="field"><label for="s-name">${esc(t('s_name'))}</label><input id="s-name" data-setting="pref:name" value="${esc(u.name)}"></div>
      <div class="field"><label for="s-city">${esc(t('s_city'))}</label><input id="s-city" data-setting="pref:city" value="${esc(p.city || '')}"></div>
      <p class="hint">${esc(t('s_voice_help'))}</p></article>
    <article class="card">${cardHead(t('s_appearance'))}
      ${toggle(t('s_dark'), 'theme', ap.theme === 'dark', 'ui')}${toggle(t('s_contrast'), 'high_contrast', ap.high_contrast, 'ui')}
      ${range(t('s_text'), 'text_scale', ap.text_scale, 0.9, 1.8)}${range(t('s_buttons'), 'button_scale', ap.button_scale, 1, 1.8)}
      ${toggle(t('s_simple'), 'nav_mode', nav.mode === 'simple', 'ui')}</article>
    <article class="card">${cardHead(t('s_layout'), `v${s.ui.version} · ${s.ui.reason || ''}`)}
      <div class="btn-row"><button class="secondary" data-act="ui-undo">↶ ${esc(t('undo'))}</button><button class="secondary" data-act="ui-reset">${esc(t('s_reset'))}</button></div>
      <div class="list" id="versions-list"></div></article>
    <article class="card">${cardHead(t('s_proactive'))}
      ${toggle(t('s_proactive'), 'proactive', p.proactive)}${toggle(t('s_speak'), 'speak_notifications', p.speak_notifications)}
      ${toggle(t('s_quiet') + ` (${p.quiet_hours.start}–${p.quiet_hours.end})`, 'quiet_hours_enabled', p.quiet_hours.enabled)}
      <div class="form-grid"><div class="field"><label>${esc(t('s_quiet'))} ⏵</label><input type="time" data-setting="pref:quiet_start" value="${esc(p.quiet_hours.start)}"></div>
      <div class="field"><label>⏴</label><input type="time" data-setting="pref:quiet_end" value="${esc(p.quiet_hours.end)}"></div></div>
      <div class="setting-row"><div><b>${esc(t('s_notifications'))}</b><small id="notif-state"></small></div><button class="secondary" data-act="enable-notifications">${esc(t('s_enable_notif'))}</button></div></article>
    <article class="card">${cardHead(t('s_permissions'))}
      ${toggle(t('s_perm_device'), 'perm_device', p.permissions.device)}${toggle(t('s_perm_network'), 'perm_network', p.permissions.network)}
      ${toggle(t('s_perm_delete'), 'perm_delete_by_voice', p.permissions.delete_by_voice)}${toggle(t('s_memory_consent'), 'memory_consent', p.memory_consent)}</article>
    <article class="card">${cardHead(t('s_privacy'))}
      <div class="btn-row"><a class="secondary as-button" href="/api/data/export?key=${encodeURIComponent(localStorage.getItem('drishti.key') || '')}" download>${esc(t('s_export'))}</a>
      <button class="danger" data-act="wipe">${esc(t('s_wipe'))}</button></div></article></div>`;
  },
};

export function describeRule(r) { return r.description; }
void describeRec;
