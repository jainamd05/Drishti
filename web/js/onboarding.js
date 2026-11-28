// Voice-first, skippable onboarding: language → name → screen comfort → people → daily help.
// Spoken prompts are read aloud; the language can be chosen by tapping or by saying it.
import * as api from './api.js';
import { LANGUAGE_NAMES, LOCALES, locale, setLang, t } from './i18n.js';
import { $, esc, toast } from './ui.js';

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const answers = { name: '', language: 'en', larger_text: false, simple_mode: false, high_contrast: false, city: '', contacts: [], followup_rule: true, morning_briefing: '' };
let step = 0, onDone = () => {};

function speak(text) {
  if (!('speechSynthesis' in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text); u.lang = locale(); u.rate = 0.95;
  speechSynthesis.speak(u);
}

const STEPS = [
  () => ({ title: t('ob_welcome'), say: t('ob_choose_lang'), body: `<p>${esc(t('ob_choose_lang'))}</p>
    <div class="lang-grid big">${Object.entries(LANGUAGE_NAMES).map(([k, v]) => `<button class="lang ${answers.language === k ? 'active' : ''}" data-ob-lang="${k}">${esc(v)}</button>`).join('')}</div>
    ${SR && window.isSecureContext ? `<button class="secondary" data-ob-listen>🎙 ${esc(t('v_talk'))}</button>` : ''}<p class="hint">${esc(t('ob_mic_why'))}</p>` }),
  () => ({ title: t('ob_name_q'), say: t('ob_name_q'), body: `<div class="field"><input id="ob-name" class="big-input" value="${esc(answers.name)}" autocomplete="given-name" aria-label="${esc(t('f_name'))}"></div>
    <div class="field"><label for="ob-city">${esc(t('s_city'))}</label><input id="ob-city" value="${esc(answers.city)}"></div>` }),
  () => ({ title: t('ob_access_q'), say: t('ob_access_q'), body: `<div class="choice-list">
    ${choice('larger_text', t('ob_bigger'), 'Aa')}${choice('simple_mode', t('ob_simple'), '▢')}${choice('high_contrast', t('ob_contrast'), '◐')}</div>` }),
  () => ({ title: t('ob_people_q'), say: t('ob_people_q'), body: [0, 1].map(i => `<div class="form-grid ob-person">
    <div class="field"><label>${esc(t('f_name'))}</label><input data-person="${i}" data-k="name" value="${esc(answers.contacts[i]?.name || '')}"></div>
    <div class="field"><label>${esc(t('f_relationship'))}</label><input data-person="${i}" data-k="relationship" value="${esc(answers.contacts[i]?.relationship || '')}"></div>
    <div class="field"><label>${esc(t('f_phone'))}</label><input type="tel" data-person="${i}" data-k="phone" value="${esc(answers.contacts[i]?.phone || '')}"></div></div>`).join('') }),
  () => ({ title: t('ob_routine_q'), say: t('ob_routine_q'), body: `<div class="choice-list">${choice('followup_rule', t('ob_followup'), '⟳')}</div>
    <div class="field"><label for="ob-brief">${esc(t('ob_briefing'))}</label><input id="ob-brief" type="time" value="${esc(answers.morning_briefing)}"></div><p class="hint">${esc(t('ob_later'))}</p>` }),
];

function choice(key, label, icon) {
  return `<button class="choice ${answers[key] ? 'active' : ''}" data-ob-toggle="${key}" aria-pressed="${answers[key]}"><span>${icon}</span>${esc(label)}</button>`;
}

export function startOnboarding(done) {
  onDone = done; step = 0;
  $('#onboarding').hidden = false;
  render();
}

function collect() {
  if (step === 1) { answers.name = $('#ob-name').value.trim(); answers.city = $('#ob-city').value.trim(); }
  if (step === 3) {
    document.querySelectorAll('[data-person]').forEach(el => { const i = +el.dataset.person; (answers.contacts[i] ||= {})[el.dataset.k] = el.value.trim(); });
  }
  if (step === 4) answers.morning_briefing = $('#ob-brief').value;
}

function render() {
  const s = STEPS[step]();
  const last = step === STEPS.length - 1;
  $('#onboarding').innerHTML = `<div class="ob-card" role="dialog" aria-modal="true" aria-labelledby="ob-title">
    <div class="ob-progress">${STEPS.map((_, i) => `<i class="${i <= step ? 'on' : ''}"></i>`).join('')}</div>
    <span class="brand-mark">द</span><h1 id="ob-title">${esc(s.title)}</h1>${s.body}
    <div class="ob-actions">${step ? `<button class="secondary" data-ob="back">${esc(t('ob_back'))}</button>` : '<span></span>'}
      <div>${step ? `<button class="text-link" data-ob="skip">${esc(t('ob_skip'))}</button>` : ''}
      <button class="primary" data-ob="${last ? 'finish' : 'next'}">${esc(last ? t('ob_finish') : t('ob_next'))}</button></div></div></div>`;
  speak(s.say);
  const root = $('#onboarding');
  root.querySelectorAll('[data-ob-lang]').forEach(b => b.onclick = () => { answers.language = b.dataset.obLang; setLang(answers.language); render(); });
  root.querySelectorAll('[data-ob-toggle]').forEach(b => b.onclick = () => { answers[b.dataset.obToggle] = !answers[b.dataset.obToggle]; collect(); render(); });
  root.querySelector('[data-ob-listen]')?.addEventListener('click', listenForLanguage);
  root.querySelectorAll('[data-ob]').forEach(b => b.onclick = () => {
    const a = b.dataset.ob;
    if (a !== 'skip') collect();
    if (a === 'back') step--; else if (a === 'next' || a === 'skip') step++; else return finish();
    if (step >= STEPS.length) return finish();
    render();
  });
  setTimeout(() => root.querySelector('input,button.lang.active,button.primary')?.focus(), 50);
}

function listenForLanguage() {
  // Listen in Hindi (it also transcribes English, Marathi and Gujarati language names well).
  const rec = new SR(); rec.lang = 'hi-IN'; rec.interimResults = false;
  const names = { en: ['english', 'इंग्लिश', 'अंग्रेज़ी', 'अंग्रेजी', 'અંગ્રેજી'], hi: ['hindi', 'हिंदी', 'हिन्दी', 'હિન્દી'], mr: ['marathi', 'मराठी', 'મરાઠી'], gu: ['gujarati', 'गुजराती', 'ગુજરાતી'] };
  rec.onresult = e => {
    const heard = e.results[0][0].transcript.toLowerCase();
    const found = Object.entries(names).find(([, words]) => words.some(w => heard.includes(w)));
    if (found) { answers.language = found[0]; setLang(found[0]); render(); }
    else toast(`“${heard}” — ${t('ob_choose_lang')}`);
  };
  rec.onerror = () => toast(t('v_mic_denied'), 'warn');
  try { rec.start(); toast('🎙 …'); } catch {}
}

async function finish() {
  collect();
  const body = { ...answers, contacts: answers.contacts.filter(c => c?.name), morning_briefing: answers.morning_briefing || null };
  try {
    await api.onboard(body);
    $('#onboarding').hidden = true;
    speechSynthesis?.cancel();
    onDone();
  } catch (e) { toast('⚠ ' + e.message, 'warn'); }
}
void LOCALES;
