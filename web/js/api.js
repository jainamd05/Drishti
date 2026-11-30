// Server communication: REST for state and touch actions, one WebSocket for live events and
// voice turns. The last state snapshot is cached locally so saved information stays
// readable offline; touch actions made offline are queued with operation ids and replayed
// (the server's idempotency check makes replays safe).
const CACHE_KEY = 'drishti.snapshot.v2';
const OUTBOX_KEY = 'drishti.outbox.v1';

const listeners = {};
export function on(type, fn) { (listeners[type] ||= []).push(fn); }
function emit(type, payload) { (listeners[type] || []).forEach(fn => { try { fn(payload); } catch (e) { console.error(e); } }); }

// Access key: on a single-user server it is DRISHTI_ACCESS_TOKEN, opened once as ?key=...; on a
// multi-device server (drishti.tenants) it is this browser's private device ID. Either way it is
// remembered. Without one, a long random ID is generated on first visit.
const KEY_STORE = 'drishti.key';
(() => {
  const u = new URL(location.href), k = u.searchParams.get('key');
  if (k) { localStorage.setItem(KEY_STORE, k); u.searchParams.delete('key'); history.replaceState(null, '', u.pathname + u.search + u.hash); }
  if (!localStorage.getItem(KEY_STORE)) {
    // getRandomValues also works on plain-http LAN addresses, unlike crypto.randomUUID.
    const bytes = crypto.getRandomValues(new Uint8Array(24));
    localStorage.setItem(KEY_STORE, 'web-' + Array.from(bytes, b => b.toString(16).padStart(2, '0')).join(''));
  }
})();
const accessKey = () => localStorage.getItem(KEY_STORE) || '';

export const store = { state: null, online: navigator.onLine, wsOpen: false, fromCache: false };

export function uid() { return (crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2)).replace(/-/g, '').slice(0, 20); }

async function request(path, opts = {}) {
  const res = await fetch(path, { headers: { 'Content-Type': 'application/json', 'X-Drishti-Token': accessKey() }, ...opts });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

export async function loadState() {
  try {
    const s = await request('/api/state');
    store.state = s; store.fromCache = false; store.online = true;
    localStorage.setItem(CACHE_KEY, JSON.stringify(s));
  } catch (e) {
    const cached = localStorage.getItem(CACHE_KEY);
    store.online = false;
    if (cached) { store.state = JSON.parse(cached); store.fromCache = true; }
    else throw e;
  }
  emit('state', store.state);
  return store.state;
}

let reloadTimer = null;
export function scheduleReload() { clearTimeout(reloadTimer); reloadTimer = setTimeout(loadState, 120); }

export async function action(tool, args = {}, { confirmed = false, operationId = uid() } = {}) {
  const body = { tool, args, operation_id: operationId, confirmed };
  try {
    const res = await request('/api/actions', { method: 'POST', body: JSON.stringify(body) });
    if (!store.wsOpen) scheduleReload();
    return res;
  } catch (e) {
    if (!navigator.onLine || e instanceof TypeError) {
      const box = JSON.parse(localStorage.getItem(OUTBOX_KEY) || '[]');
      box.push(body); localStorage.setItem(OUTBOX_KEY, JSON.stringify(box));
      return { status: 'queued', operation_id: operationId };
    }
    return { status: 'failed', error: String(e.message || e) };
  }
}

export async function flushOutbox() {
  const box = JSON.parse(localStorage.getItem(OUTBOX_KEY) || '[]');
  if (!box.length) return 0;
  const left = [];
  for (const body of box) {
    try { await request('/api/actions', { method: 'POST', body: JSON.stringify(body) }); }
    catch { left.push(body); }
  }
  localStorage.setItem(OUTBOX_KEY, JSON.stringify(left));
  await loadState();
  return box.length - left.length;
}

export const confirmPending = (op, changes) => request(`/api/actions/${op}/confirm`, { method: 'POST', body: JSON.stringify({ changes: changes || null }) });
export const cancelPending = op => request(`/api/actions/${op}/cancel`, { method: 'POST' });
export const actNotification = (id, act) => request(`/api/notifications/${id}/act`, { method: 'POST', body: JSON.stringify({ action: act }) });
export const getHistory = () => request('/api/history');
export const getVersions = () => request('/api/ui/versions');
export const getServices = () => request('/api/services');
export const onboard = body => request('/api/onboarding', { method: 'POST', body: JSON.stringify(body) });
export const wipe = () => request('/api/data/wipe', { method: 'POST', body: JSON.stringify({ confirm: 'DELETE' }) });

// ---- WebSocket ---------------------------------------------------------------
let ws = null, backoff = 500, pingTimer = null;

export function connect() {
  const url = (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws?key=' + encodeURIComponent(accessKey());
  try { ws = new WebSocket(url); } catch { return retry(); }
  ws.onopen = () => {
    store.wsOpen = true; backoff = 500; emit('connection', true);
    flushOutbox().then(n => n && emit('flushed', n));
    loadState();
    clearInterval(pingTimer);
    pingTimer = setInterval(() => ws?.readyState === 1 && ws.send(JSON.stringify({ type: 'ping' })), 25000);
  };
  ws.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (msg.type === 'changed') scheduleReload();
    emit(msg.type, msg);
  };
  ws.onclose = () => { store.wsOpen = false; emit('connection', false); clearInterval(pingTimer); retry(); };
  ws.onerror = () => { try { ws.close(); } catch {} };
}
function retry() { setTimeout(connect, backoff); backoff = Math.min(backoff * 2, 10000); }

export async function sendUtterance(payload) {
  const msg = JSON.stringify({ type: 'utterance', ...payload });
  if (ws && ws.readyState === WebSocket.OPEN) { ws.send(msg); return; }
  // Some HTTPS tunnels serve the app but do not forward WebSocket upgrades.
  // Choose the transport before sending so a lost reply never replays an action.
  const { events } = await request('/api/agent/turn', { method: 'POST', body: JSON.stringify(payload) });
  for (const event of events) emit(event.type, { ...event, turn_ref: payload.turn_ref });
  scheduleReload();
}
