// Floating voice controller: a continuous two-way conversation that never covers the app.
// States: idle, connecting, listening, processing, executing, speaking,
//         awaiting_confirmation, error, disconnected (+ muted flag).
// Speech-to-text and text-to-speech use the browser's Web Speech APIs. The waveform is
// drawn from the real microphone signal (Web Audio AnalyserNode); if the device can't share
// the microphone between recognition and the analyser, it falls back to the recognizer's
// own sound/speech events, which are still real activity, not decoration.
import * as api from './api.js';
import { lang, locale, t } from './i18n.js';
import { $, esc, toast } from './ui.js';

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const V = {
  state: 'idle', active: false, muted: false, rec: null, recRunning: false, conversationId: null,
  finalBuf: '', submitTimer: null, failures: 0, speakingText: '', speakingUntil: 0, expanded: false,
  stream: null, audioCtx: null, analyser: null, raf: 0, waveformOk: true, level: 0,
  pending: new Map(), ctxProvider: () => ({}), navigate: () => {}, lastSubmitted: { text: '', at: 0 },
  waitingTurn: null, textOnly: false,
};

export function initVoice({ getContext, navigate }) {
  V.ctxProvider = getContext; V.navigate = navigate;
  $('#voice-fab').onclick = start;
  $('#voice-stop').onclick = stop;
  $('#voice-mute').onclick = toggleMute;
  $('#voice-expand').onclick = () => { V.expanded = !V.expanded; $('#voice-panel').classList.toggle('expanded', V.expanded); };
  $('#voice-form').onsubmit = e => { e.preventDefault(); const i = $('#voice-text'); if (i.value.trim()) { submit(i.value.trim()); i.value = ''; } };
  document.addEventListener('click', e => { if (e.target.closest('[data-voice]')) start(); });

  api.on('connection', ok => {
    if (V.active && ok && V.state === 'disconnected' && !V.textOnly) setState('listening', t('v_hint'));
  });
  for (const type of ['state', 'action', 'partial', 'reply']) api.on(type, msg => msg.turn_ref && handleTurnEvent(msg));
  api.on('pending', msg => { if (V.active) addPending(msg); });
  api.on('pending_resolved', msg => removePending(msg.operation_id));
  renderLabels();
}

export function renderLabels() {
  $('#voice-fab-label').textContent = t('v_talk');
  $('#voice-text').placeholder = t('v_type');
  $('#voice-send').textContent = t('v_send');
  $('#voice-mute').setAttribute('aria-label', t('v_mute'));
  $('#voice-stop').setAttribute('aria-label', t('v_stop'));
  $('#voice-expand').setAttribute('aria-label', t('v_transcript'));
  // Chrome applies the recognition language when a session starts. Let onend
  // restart it with the new locale after a spoken or on-screen language change.
  if (V.active && V.recRunning && V.rec.lang !== locale()) {
    try { V.rec.stop(); } catch {}
  }
  setState(V.state);
}

function setState(state, detail = '') {
  V.state = state;
  const panel = $('#voice-panel');
  panel.dataset.state = state;
  panel.classList.toggle('muted', V.muted);
  $('#voice-state').textContent = V.muted && ['listening', 'idle'].includes(state) ? t('v_muted') : t('v_' + state);
  if (detail) $('#voice-live').textContent = detail;
  $('#voice-mute').textContent = V.muted ? '🔇' : '🎙';
  $('#voice-mute').setAttribute('aria-pressed', String(V.muted));
}

// ---- session lifecycle ---------------------------------------------------------
export function start() {
  if (V.active) { $('#voice-text').focus(); return; }
  V.active = true; V.muted = false; V.failures = 0; V.textOnly = false;
  $('#voice-panel').hidden = false; $('#voice-fab').hidden = true;
  setState('connecting', t('v_hint'));
  if (!window.isSecureContext) { V.textOnly = true; setState('error', t('v_need_https')); return; }
  if (!SR) { V.textOnly = true; setState('error', t('v_no_speech')); return; }
  startRecognition();
}

export function stop() {
  V.active = false; V.muted = false;
  clearTimeout(V.submitTimer); V.finalBuf = '';
  try { V.rec?.abort(); } catch {}
  V.rec = null; V.recRunning = false;
  stopWaveform();
  window.speechSynthesis?.cancel();
  $('#voice-panel').hidden = true; $('#voice-fab').hidden = false;
  $('#voice-actions-out').innerHTML = '';
  setState('idle');
}

function toggleMute() {
  V.muted = !V.muted;
  if (V.muted) { try { V.rec?.stop(); } catch {} stopWaveform(); setState(V.state === 'listening' ? 'listening' : V.state); }
  else { startRecognition(); }
  setState(V.state);
}

// ---- recognition -----------------------------------------------------------------
function startRecognition() {
  if (!V.active || V.muted || V.textOnly || V.recRunning) return;
  const rec = new SR();
  rec.continuous = true; rec.interimResults = true; rec.maxAlternatives = 1;
  rec.lang = locale();
  rec.onstart = () => {
    V.recRunning = true;
    if (['connecting', 'error', 'idle'].includes(V.state)) setState('listening', t('v_hint'));
    if (V.waveformOk && !V.stream) startWaveform(); else if (!V.stream) startLoop();
  };
  rec.onsoundstart = () => { V.level = Math.max(V.level, 0.5); };
  rec.onspeechstart = () => { V.level = 0.9; };
  rec.onresult = onResult;
  rec.onerror = e => {
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { V.textOnly = true; setState('error', t('v_mic_denied')); stopWaveform(); return; }
    if (e.error === 'audio-capture' && V.stream) { V.waveformOk = false; stopWaveform(); return; } // mic busy: drop analyser, keep recognition
    if (e.error === 'no-speech' || e.error === 'aborted') return;
    if (++V.failures >= 3) { V.textOnly = true; stopWaveform(); setState('error', t('v_repeat_fail')); $('#voice-text').focus(); }
  };
  rec.onend = () => {
    V.recRunning = false;
    if (V.active && !V.muted && !V.textOnly) setTimeout(startRecognition, 250); // browsers end sessions after silence
  };
  V.rec = rec;
  try { rec.start(); } catch { V.textOnly = true; setState('error', t('v_no_speech')); }
}

function onResult(e) {
  let interim = '';
  for (let i = e.resultIndex; i < e.results.length; i++) {
    const r = e.results[i];
    if (r.isFinal) {
      const text = r[0].transcript.trim();
      if (text && !isEcho(text)) V.finalBuf += (V.finalBuf ? ' ' : '') + text;
    } else interim += r[0].transcript;
  }
  const live = (V.finalBuf + ' ' + interim).trim();
  // Barge-in: the user starts talking while Drishti speaks → stop speaking and listen.
  if (V.state === 'speaking' && interim.trim().split(/\s+/).length >= 2 && !isEcho(interim)) {
    speechSynthesis.cancel(); setState('listening');
  }
  if (live && !isEcho(live)) { $('#voice-live').textContent = live; V.failures = 0; }
  clearTimeout(V.submitTimer);
  if (V.finalBuf) {
    // Natural pauses: wait a moment for the sentence to continue before sending.
    V.submitTimer = setTimeout(() => { const text = V.finalBuf.trim(); V.finalBuf = ''; if (text) submit(text); }, interim ? 1600 : 900);
  }
}

function words(s) { return s.normalize('NFC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}\s]/gu, ' ').split(/\s+/).filter(Boolean); }
function isEcho(text) {
  if (!V.speakingText || Date.now() > V.speakingUntil + 1500) return false;
  const said = new Set(words(V.speakingText)), heard = words(text);
  if (!heard.length) return false;
  // Short answers like “yes” must get through once the confirmation prompt ends.
  if (heard.length === 1 && V.state !== 'speaking') return false;
  return heard.filter(w => said.has(w)).length / heard.length > 0.6;
}

// ---- turns -------------------------------------------------------------------------
export async function submit(text) {
  const now = Date.now();
  if (text === V.lastSubmitted.text && now - V.lastSubmitted.at < 4000) return; // same final result delivered twice
  V.lastSubmitted = { text, at: now };
  if (!V.active) start();
  addTranscript('user', text);
  $('#voice-live').textContent = text;
  if (/^(stop|बंद करो|थांब|બંધ કરો|ruko|रुको)[.!।]?$/i.test(text.trim())) { stop(); return; }
  const turnRef = api.uid();
  V.waitingTurn = turnRef;
  $('#voice-actions-out').innerHTML = ''; // buttons from an earlier request no longer apply
  setState('processing', text);
  try {
    await api.sendUtterance({ text, context: V.ctxProvider(), conversation_id: V.conversationId, turn_ref: turnRef, turn_id: turnRef });
  } catch (err) {
    if (V.waitingTurn !== turnRef) return;
    V.waitingTurn = null;
    const message = err instanceof TypeError ? t('v_offline') : err.message;
    say(message, { speak: true }); setState('error', message);
  }
}

function handleTurnEvent(msg) {
  if (msg.conversation_id) V.conversationId = msg.conversation_id;
  if (msg.type === 'state') {
    if (msg.state === 'awaiting_confirmation' && msg.pending) addPending(msg.pending);
    setState(msg.state === 'executing' ? 'executing' : msg.state === 'awaiting_confirmation' ? 'awaiting_confirmation' : 'processing');
  } else if (msg.type === 'action') {
    if (msg.status === 'succeeded') toast('✓ ' + (lang() === 'en' ? msg.summary : t('saved')));
    else if (['failed', 'invalid', 'forbidden'].includes(msg.status)) toast('⚠ ' + (msg.error || msg.summary), 'warn');
    (msg.client_actions || []).forEach(clientAction);
    if (msg.operation_id) removePending(msg.operation_id);
  } else if (msg.type === 'partial') {
    addTranscript('assistant', msg.text, true);
  } else if (msg.type === 'reply') {
    V.waitingTurn = null;
    (msg.pending || []).forEach(addPending);
    if (msg.offline) { setState('error'); say(t('v_ai_off'), { speak: true }); return; }
    if (msg.error) { say([msg.text, msg.error].filter(Boolean).join(' '), { speak: true, lang: msg.language }); return; }
    say(msg.text, { speak: true, lang: msg.language });
  }
}

function clientAction(a) {
  if (a.type === 'navigate') V.navigate(a.screen, a.select_id);
  if (a.type === 'open_url') {
    // Opening the dialer/SMS/apps needs a tap from the user (browser rule), so offer a big button.
    const out = $('#voice-actions-out');
    const safe = /^(tel:|sms:|https:\/\/|intent:)/.test(a.url) ? a.url : '#';
    out.innerHTML = `<a class="primary big-action" href="${esc(safe)}" target="${safe.startsWith('https') ? '_blank' : '_self'}" rel="noopener">${esc(actionLabel(a))}</a>${a.note ? `<small>${esc(a.note)}</small>` : ''}`;
  }
}

// ---- localized labels -------------------------------------------------------------
// Server summaries are English; build the user's-language label from the structured args.
const DELETE_TOOLS = { delete_contact: ['contacts', 'name'], delete_task: ['tasks', 'title'], cancel_reminder: ['reminders', 'title'],
  delete_event: ['events', 'title'], delete_note: ['notes', 'title'], forget_memory: ['memories', 'content'],
  delete_expense: ['expenses', 'category'], delete_automation: ['automation_rules', 'name'] };
function rowById(table, id) { return api.store.state?.data?.[table]?.find(x => x.id === id); }
function pendingLabel(p) {
  if (lang() === 'en' || !p.args) return p.summary;
  const a = p.args;
  if (p.tool === 'contact_person') {
    const name = rowById('contacts', a.contact_id)?.name || '';
    const verb = a.channel === 'call' ? '📞 ' + t('call') : a.channel === 'sms' ? '✉ ' + t('message') : '💬 WhatsApp';
    return `${verb}: ${name}${a.message ? ` — “${a.message}”` : ''}`;
  }
  if (DELETE_TOOLS[p.tool]) { const [table, key] = DELETE_TOOLS[p.tool]; return `🗑 ${t('delete')}: ${rowById(table, a.id)?.[key] || ''}`; }
  return p.summary;
}
function actionLabel(a) {
  if (lang() === 'en' || !a.kind) return a.label;
  return `${a.kind === 'call' ? '📞 ' + t('call') : a.kind === 'sms' ? '✉ ' + t('message') : '💬 WhatsApp'}: ${a.contact}`;
}

// ---- pending confirmations ------------------------------------------------------
function addPending(p) {
  if (!p?.operation_id) return;
  V.pending.set(p.operation_id, p);
  renderPending();
}
function removePending(op) { if (V.pending.delete(op)) renderPending(); }
function renderPending() {
  const box = $('#voice-pending');
  box.innerHTML = [...V.pending.values()].map(p => `<div class="pending-card ${p.risk === 'high' ? 'high' : ''}" data-op="${esc(p.operation_id)}">
    <span>${esc(pendingLabel(p))}</span><div><button class="primary" data-pending="confirm">${esc(t('confirm'))}</button>
    <button class="secondary" data-pending="cancel">${esc(t('cancel'))}</button></div></div>`).join('');
  box.querySelectorAll('[data-pending]').forEach(b => b.onclick = async () => {
    const op = b.closest('[data-op]').dataset.op;
    b.disabled = true;
    try {
      const res = b.dataset.pending === 'confirm' ? await api.confirmPending(op) : await api.cancelPending(op);
      if (!api.store.wsOpen) api.scheduleReload();
      removePending(op);
      if (res.status === 'succeeded') { toast('✓ ' + (lang() === 'en' ? res.summary : t('saved'))); (res.client_actions || []).forEach(clientAction); say(res.summary, { speak: false }); }
      else if (res.status === 'cancelled') toast(res.summary);
      else toast('⚠ ' + (res.error || res.status), 'warn');
      if (V.state === 'awaiting_confirmation') setState('listening');
    } catch (e) { toast('⚠ ' + e.message, 'warn'); b.disabled = false; }
  });
}
export function showPending(list) { list.forEach(addPending); }

// ---- speaking + transcript ---------------------------------------------------------
function voiceFor(code) {
  const voices = speechSynthesis.getVoices();
  const want = { en: 'en-IN', hi: 'hi-IN', mr: 'mr-IN', gu: 'gu-IN' }[code] || locale();
  return voices.find(v => v.lang === want) || voices.find(v => v.lang.startsWith(want.slice(0, 2)))
    || (code === 'mr' ? voices.find(v => v.lang.startsWith('hi')) : null) || null;
}

export function say(text, { speak = true, lang: code } = {}) {
  if (!text) return;
  addTranscript('assistant', text);
  $('#voice-live').textContent = text;
  if (!speak || !('speechSynthesis' in window)) { if (V.active) setState('listening'); return; }
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const v = voiceFor(code || lang());
  if (v) { u.voice = v; u.lang = v.lang; } else u.lang = code ? code + '-IN' : locale();
  u.rate = 0.95;
  V.speakingText = text; V.speakingUntil = Date.now() + text.length * 90;
  u.onstart = () => { if (V.active) setState('speaking'); };
  u.onend = u.onerror = () => { V.speakingUntil = Date.now(); if (V.active && V.state === 'speaking') setState(V.pending.size ? 'awaiting_confirmation' : 'listening'); };
  speechSynthesis.speak(u);
  if (!V.active) return;
  setState('speaking');
}

function addTranscript(role, text, partial = false) {
  const log = $('#voice-log');
  const last = log.lastElementChild;
  if (last && last.dataset.partial && role === 'assistant') last.remove();
  const el = document.createElement('p');
  el.className = role; el.textContent = text;
  if (partial) el.dataset.partial = '1';
  log.appendChild(el);
  while (log.children.length > 30) log.firstElementChild.remove();
  log.scrollTop = log.scrollHeight;
}

// ---- waveform from the real microphone signal -----------------------------------------
async function startWaveform() {
  try {
    V.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    if (!V.active || V.muted) { V.stream.getTracks().forEach(tr => tr.stop()); V.stream = null; return; }
    V.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    V.analyser = V.audioCtx.createAnalyser(); V.analyser.fftSize = 512;
    V.audioCtx.createMediaStreamSource(V.stream).connect(V.analyser);
  } catch { V.waveformOk = false; V.stream = null; V.analyser = null; }
  startLoop();
}

function startLoop() {
  cancelAnimationFrame(V.raf);
  const canvas = $('#voice-wave'), ctx = canvas.getContext('2d');
  const bars = 28, history = new Array(bars).fill(0), data = new Uint8Array(256);
  const draw = () => {
    if (!V.active) return;
    let level = 0;
    if (!V.muted && V.analyser) {
      V.analyser.getByteTimeDomainData(data);
      let sum = 0; for (const x of data) sum += ((x - 128) / 128) ** 2;
      level = Math.min(1, Math.sqrt(sum / data.length) * 4);
    } else if (!V.muted) { level = V.level; V.level *= 0.9; } // recognizer sound/speech events
    history.push(level); history.shift();
    const w = canvas.width = canvas.clientWidth * devicePixelRatio, h = canvas.height = canvas.clientHeight * devicePixelRatio;
    ctx.clearRect(0, 0, w, h); ctx.fillStyle = getComputedStyle(canvas).color;
    const bw = w / bars;
    history.forEach((l, i) => { const bh = Math.max(2 * devicePixelRatio, l * h); ctx.fillRect(i * bw + bw * 0.25, (h - bh) / 2, bw * 0.5, bh); });
    V.raf = requestAnimationFrame(draw);
  };
  draw();
}

function stopWaveform() {
  V.stream?.getTracks().forEach(tr => tr.stop()); V.stream = null;
  V.audioCtx?.close().catch(() => {}); V.audioCtx = null; V.analyser = null;
  if (V.active) startLoop(); else cancelAnimationFrame(V.raf);
}

export function speakNotification(n) {
  if (V.waitingTurn || V.state === 'speaking') return;
  const u = new SpeechSynthesisUtterance(n.title + (n.body ? '. ' + n.body : ''));
  const v = voiceFor(lang()); if (v) u.voice = v; u.lang = v?.lang || locale();
  V.speakingText = u.text; V.speakingUntil = Date.now() + u.text.length * 90;
  speechSynthesis?.speak(u);
}
export const voiceActive = () => V.active;
