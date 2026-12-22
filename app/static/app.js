'use strict';
/* CARACAL web administration: one screen - what it plays, its playlist, logins of web pages and on-screen
   notifications. The same look as CARACAL Fleet (style.css). Czech and English; every text is written as T(cs, en). */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* storage blocked */ } },
};
const S = {
  lang: store.get('caracal-language') === 'cs' ? 'cs' : 'en', setup: false,
  view: 'dash', tab: '', system: null, status: null, assets: [], options: [], profiles: [], ok: true,
  open: new Set(), openScale: new Set(), newToken: null, editor: null, picture: null,
};
const T = (cs, en) => (S.lang === 'en' ? en : cs);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const when = t => (t ? new Date(t * 1000).toLocaleString(S.lang === 'en' ? 'en-GB' : 'cs-CZ') : T('nikdy', 'never'));
const fmtSize = n => (n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' kB');
const pct = v => Math.round(Number(v || 1) * 100);
const parseScale = v => {
  const s = Number(String(v ?? '').trim().replace(',', '.'));
  if (!Number.isFinite(s) || s < .5 || s > 3) throw new Error(T('Měřítko musí být číslo od 0,5 do 3,0.', 'The scale must be a number from 0.5 to 3.0.'));
  return s;
};

// ------------------------------------------------------------------ icons (the set of CARACAL Fleet)
const ICONS = {
  dash: 'M3 13h8V3H3zm0 8h8v-6H3zm10 0h8V11h-8zm0-18v6h8V3z',
  playlist: 'M4 6h12M4 12h12M4 18h8M18 15v6l4-3z',
  lock: 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4M12 15v2',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2',
  bell: 'M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0',
  web: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18',
  image: 'M4 4h16v16H4zM4 16l5-5 4 4 3-3 4 4M15 9h.01',
  video: 'M3 6h13v12H3zM16 10l5-3v10l-5-3z',
  camera: 'M3 8h4l2-3h6l2 3h4v12H3zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5',
  grafana: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  play: 'M7 4l13 8-13 8z',
  next: 'M5 4l10 8-10 8zM19 5v14',
  snow: 'M12 2v20M4 6l16 12M20 6 4 18',
  restart: 'M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5',
  power: 'M12 2v10M18.4 6.6a9 9 0 1 1-12.8 0',
  refresh: 'M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5',
  edit: 'M4 20h4L19 9l-4-4L4 16zM14 6l4 4',
  trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
  plus: 'M12 5v14M5 12h14',
  upload: 'M12 21V9M7 14l5-5 5 5M5 3h14',
  drag: 'M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01',
  chev: 'M7 10l5 5 5-5',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  menu: 'M3 6h18M3 12h18M3 18h18',
  x: 'M18 6 6 18M6 6l12 12',
  sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z',
  auto: 'M12 21a9 9 0 1 0 0-18v18z',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 2.5-3 4.5M12 17h.01',
  logout: 'M9 21H5V3h4M16 17l5-5-5-5M21 12H9',
  key: 'M15 7a4 4 0 1 1-3.9 5H9v3H6v3H3v-3l6.1-6.1A4 4 0 0 1 15 7zM16 8h.01',
  sound: 'M11 5 6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13',
  check: 'M20 6 9 17l-5-5',
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7h.01',
  warn: 'M12 3 2 21h20zM12 10v5M12 18h.01',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  screen: 'M4 5h16v11H4zM8 20h8M12 16v4',
  grid: 'M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z',
  widget: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z',
  up: 'M12 19V5M5 12l7-7 7 7',
  down: 'M12 5v14M19 12l-7 7-7-7',
  top: 'M5 4h14M12 20V8M6 14l6-6 6 6',
  start: 'M4 4h16M4 9h16M8 14h8M12 14v7',
};
const icon = (n, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[n] || ICONS.web}"/></svg>`;

// ------------------------------------------------------------------ API, toasts, dialogs

async function api(url, o = {}) {
  const opts = { method: o.method || (o.json || o.form ? 'POST' : 'GET'), headers: { 'X-Lang': S.lang } };
  if (o.json !== undefined) { opts.body = JSON.stringify(o.json); opts.headers['Content-Type'] = 'application/json'; }
  if (o.form) opts.body = o.form;
  const r = await fetch(url, opts);
  let j = {};
  try { j = await r.json(); } catch (e) { /* no body */ }
  if (r.status === 401 && !url.startsWith('/api/login') && !url.startsWith('/api/me')) { showLogin(); throw new Error(T('Přihlášení vypršelo', 'Session expired')); }
  if (!r.ok) {
    const d = j.detail;
    throw new Error(Array.isArray(d) ? d.map(x => x.msg || JSON.stringify(x)).join(', ') : (d && typeof d === 'object' ? JSON.stringify(d) : d) || T('Požadavek selhal', 'Request failed'));
  }
  return j;
}

function toast(msg, kind = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + kind;
  el.textContent = msg;
  const close = () => { el.classList.add('out'); setTimeout(() => el.remove(), 320); };
  el.onclick = close;
  $('#toasts').append(el);
  setTimeout(close, kind === 'err' ? 6000 : 3200);
}
const fail = e => toast(e.message || String(e), 'err');

const dlg = () => $('#modal');
function closeModal() {
  const d = dlg();
  if (!d.open) return;
  d.classList.add('closing');
  setTimeout(() => { d.classList.remove('closing'); d.close(); }, 150);
}
// a sheet with a form; onSubmit(data, form) may return false to keep it open
function modal({ title, body, submit = T('Uložit', 'Save'), danger = false, wide = false, onSubmit, onOpen, close = T('Zavřít', 'Close') }) {
  const d = dlg();
  d.className = wide ? 'wide' : '';
  d.innerHTML = `<form class="modal-form" novalidate><header><h2>${title}</h2><button type="button" class="icon-btn" data-close aria-label="${T('Zavřít', 'Close')}">${icon('x')}</button></header>
    <div class="modal-body">${body}</div><div class="form-error" id="mErr"></div>
    <footer>${onSubmit ? `<button type="button" class="btn ghost" data-close>${T('Zrušit', 'Cancel')}</button><button class="btn ${danger ? 'danger' : 'primary'}" id="mSubmit">${submit}</button>` : `<button type="button" class="btn" data-close>${close}</button>`}</footer></form>`;
  const form = $('form', d);
  $$('[data-close]', d).forEach(b => { b.onclick = closeModal; });
  form.onsubmit = async e => {
    e.preventDefault();
    if (!onSubmit) return closeModal();
    if (!form.checkValidity()) { form.reportValidity(); return; }
    const btn = $('#mSubmit', d);
    btn.disabled = true; btn.classList.add('busy'); $('#mErr', d).textContent = '';
    try {
      if (await onSubmit(new FormData(form), form) !== false) closeModal();
    } catch (err) { $('#mErr', d).textContent = err.message; }
    finally { btn.disabled = false; btn.classList.remove('busy'); }
  };
  if (!d.open) d.showModal();
  onOpen && onOpen(form);
  return d;
}
function confirmBox(text, { danger = true, submit = T('Potvrdit', 'Confirm'), title = T('Opravdu?', 'Are you sure?') } = {}) {
  return new Promise(resolve => {
    let ok = false;
    const d = modal({ title, body: `<p>${text}</p>`, submit, danger, onSubmit: () => { ok = true; } });
    d.addEventListener('close', () => resolve(ok), { once: true });
  });
}
const emptyState = (ic, title, text, action = '') => `<div class="empty-state">${icon(ic)}<b>${title}</b>${text ? `<p>${text}</p>` : ''}${action ? `<div>${action}</div>` : ''}</div>`;
const codeBlock = text => `<pre class="code"><code>${esc(text)}</code><button type="button" class="icon-btn" data-do="copy" title="${T('Kopírovat', 'Copy')}">${icon('copy')}</button></pre>`;
const opts = (list, sel) => list.map(([v, cs, en]) => `<option value="${esc(v)}" ${String(v) === String(sel) ? 'selected' : ''}>${esc(T(cs, en))}</option>`).join('');

// ------------------------------------------------------------------ language and colour scheme

function applyStatic() {
  document.documentElement.lang = S.lang;
  $$('[data-t]').forEach(el => { const [cs, en] = el.dataset.t.split('|'); el.textContent = T(cs, en); });
  $$('[data-lang]').forEach(b => b.classList.toggle('active', b.dataset.lang === S.lang));
}
function setLang(l) {
  S.lang = l === 'cs' ? 'cs' : 'en';
  store.set('caracal-language', S.lang);
  applyStatic();
  if (!$('#app').hidden) { api('/api/player/settings', { method: 'PUT', json: { lang: S.lang } }).catch(() => {}); buildChrome(); render(true); } else loginTexts();
}
const themePref = () => { const t = store.get('caracal-theme'); return t === 'light' || t === 'dark' ? t : 'auto'; };
function applyTheme() {
  const pref = themePref();
  document.documentElement.dataset.theme = pref === 'auto' ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : pref;
  const b = $('#themeBtn');
  if (b) { b.innerHTML = icon(pref === 'light' ? 'sun' : pref === 'dark' ? 'moon' : 'auto'); b.title = T({ light: 'Světlý režim', dark: 'Tmavý režim', auto: 'Podle systému' }[pref], { light: 'Light mode', dark: 'Dark mode', auto: 'Follow the system' }[pref]); }
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);

// ------------------------------------------------------------------ sign-in

async function loginTexts() {
  $('#loginTitle').textContent = S.setup ? T('Vytvořte účet správce', 'Create the administrator') : T('Přihlášení', 'Sign in');
  $('#loginSub').textContent = S.setup ? T('První spuštění: tento účet spravuje obrazovku. Heslo musí mít nejméně 10 znaků.', 'First start: this account manages the screen. The password needs at least 10 characters.')
    : T('Správa obrazovky CARACAL', 'Administration of this CARACAL screen');
  const keys = !S.setup && S.passkeys && !Passkey.problem();
  $('#passkeyBtn').hidden = $('#passkeyOr').hidden = !keys;
  $('#passkeyBtn').innerHTML = `${icon('key')}<span>${T('Přihlásit se přístupovým klíčem', 'Sign in with a passkey')}</span>`;
  $('#loginForm [name=password]').autocomplete = S.setup ? 'new-password' : 'current-password';
  codeTexts();
}
async function showLogin() {
  try { const st = await api('/api/setup-status'); S.setup = st.needed; S.passkeys = st.passkeys; } catch (e) { S.setup = false; }
  $('#app').hidden = true;
  $('#login').hidden = false;
  loginTexts();
  applyStatic();
  $('#loginForm [name=username]').focus();
}
const LOGIN_ERRORS = {
  invalid_totp: ['Kód nesouhlasí. Zkuste ten, který aplikace ukazuje teď.', 'The code is not right. Try the one the app shows now.'],
  passkey_host: ['Přístupové klíče fungují jen na adrese s názvem (ne na IP adrese) a přes HTTPS.', 'Passkeys work only at an address with a name (not an IP address) and over HTTPS.'],
};
const loginError = e => (LOGIN_ERRORS[e.message] ? T(...LOGIN_ERRORS[e.message]) : e.name === 'NotAllowedError' ? T('Přihlášení klíčem bylo zrušeno nebo vypršel čas.', 'The passkey sign-in was cancelled or timed out.') : e.message);
let recovery = false;
const otp = OtpField($('#loginOtp'), () => $('#codeForm').requestSubmit());
function codeTexts() {
  $('#codeMark').innerHTML = icon('shield');
  $('#codeTitle').textContent = recovery ? T('Záložní kód', 'Recovery code') : T('Ověření ve dvou krocích', 'Two-step verification');
  $('#codeSub').textContent = recovery ? T('Zadejte jeden z kódů, které jste si uložili při zapnutí. Každý funguje jen jednou.', 'Enter one of the codes you saved when you turned it on. Each works only once.')
    : T('Zadejte šestimístný kód z ověřovací aplikace.', 'Enter the six-digit code from your authenticator app.');
  $('#codeBack').textContent = T('← Zpět', '← Back');
  $('#codeSwitch').textContent = recovery ? T('Použít kód z aplikace', 'Use the code from the app') : T('Nemám telefon', "I don't have my phone");
  $('#loginOtp').hidden = recovery;
  $('#recoveryRow').hidden = !recovery;
}
function showCode(on) {
  $('#loginForm').hidden = on;
  $('#codeForm').hidden = !on;
  $('#codeError').textContent = '';
  recovery = false;
  otp.clear();
  $('#codeForm').recovery.value = '';
  codeTexts();
  if (on) otp.focus();
}
$('#codeBack').onclick = () => { showCode(false); $('#loginForm [name=password]').focus(); };
$('#codeSwitch').onclick = () => { recovery = !recovery; $('#codeError').textContent = ''; codeTexts(); if (recovery) $('#codeForm').recovery.focus(); else otp.focus(); };
$('#loginForm').onsubmit = async e => {
  e.preventDefault();
  const btn = $('#loginBtn');
  btn.classList.add('busy');
  $('#loginError').textContent = '';
  try {
    await api(S.setup ? '/api/setup' : '/api/login', { form: new FormData(e.target) });
    e.target.password.value = '';
    await showApp();
  } catch (err) {
    if (err.message === 'totp_required') showCode(true);
    else $('#loginError').textContent = loginError(err);
  } finally { btn.classList.remove('busy'); }
};
$('#codeForm').onsubmit = async e => {
  e.preventDefault();
  const code = recovery ? e.target.recovery.value.trim() : otp.value(), btn = $('#codeBtn');
  if (!code || btn.classList.contains('busy')) return;
  const fd = new FormData($('#loginForm'));
  fd.set('code', code);
  btn.classList.add('busy'); $('#loginOtp').classList.add('busy'); $('#codeError').textContent = '';
  try {
    await api('/api/login', { form: fd });
    $('#loginForm').password.value = '';
    showCode(false);
    await showApp();
  } catch (err) {
    $('#codeError').textContent = loginError(err);
    if (!recovery) { otp.clear(); otp.bad(); otp.focus(); }
  } finally { btn.classList.remove('busy'); $('#loginOtp').classList.remove('busy'); }
};
$('#passkeyBtn').onclick = async () => {
  const btn = $('#passkeyBtn');
  $('#loginError').textContent = '';
  btn.classList.add('busy');
  try {
    const begun = await api('/api/login/passkey/begin', { method: 'POST' });
    await api('/api/login/passkey', { json: { key: begun.key, response: await Passkey.get(begun.options) } });
    await showApp();
  } catch (err) { $('#loginError').textContent = loginError(err); }
  finally { btn.classList.remove('busy'); }
};

// ------------------------------------------------------------------ the shell: navigation, toolbar, routing

const NAV = [['dash', 'dash', 'Přehled', 'Overview'], ['playlist', 'playlist', 'Playlist', 'Playlist'], ['logins', 'lock', 'Přihlášení webů', 'Website logins'], ['notify', 'bell', 'Oznámení', 'Notifications']];
const NOTIFY_TABS = [['queue', 'Fronta', 'Queue'], ['look', 'Vzhled', 'Look'], ['settings', 'Nastavení', 'Settings'], ['apps', 'Aplikace a tokeny', 'Apps and tokens'], ['watchers', 'Hlídače', 'Watchers'], ['audit', 'Audit', 'Audit log']];

function buildChrome() {
  $('#nav').innerHTML = NAV.map(([v, ic, cs, en]) => `<a href="#/${v}" data-nav="${v}">${icon(ic)}<span>${T(cs, en)}</span>${v === 'notify' ? '<em id="ntfBadge" hidden></em>' : ''}</a>`).join('');
  $('#menuBtn').innerHTML = icon('menu');
  $('#menuBtn').setAttribute('aria-label', T('Menu', 'Menu'));
  $('#topActions').innerHTML = `<span class="live-dot ${S.ok ? 'ok' : 'bad'}" id="liveDot" title="${S.ok ? T('Zařízení odpovídá', 'The device answers') : T('Zařízení neodpovídá', 'The device does not answer')}"></span>
    <button class="icon-btn" data-do="palette" title="${T('Hledat', 'Search')} (${/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'} K)" aria-label="${T('Hledat', 'Search')}">${icon('search')}</button>
    <button class="icon-btn" data-do="refresh" title="${T('Obnovit', 'Refresh')}" aria-label="${T('Obnovit', 'Refresh')}">${icon('refresh')}</button>
    <div class="menu"><button class="icon-btn bordered" data-do="menu" aria-haspopup="menu" title="${T('Další', 'More')}" aria-label="${T('Další', 'More')}">${icon('more')}</button>
      <div class="menu-pop" role="menu" hidden>
        <button class="mi" data-do="restartPlayer">${icon('restart')}${T('Restart přehrávače', 'Restart player')}</button>
        <button class="mi" data-do="account">${icon('shield')}${T('Účet a zabezpečení', 'Account and security')}</button>
        <button class="mi" data-do="help">${icon('help')}${T('Nápověda', 'Help')}</button>
        <button class="mi" data-do="logout">${icon('logout')}${T('Odhlásit', 'Sign out')}</button><hr>
        <button class="mi danger" data-do="reboot">${icon('power')}${T('Restartovat zařízení', 'Restart the device')}</button>
      </div></div>`;
  applyTheme();
  applyStatic();
  updateNav();
}
function updateNav() {
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.nav === S.view));
  const w = S.queueWaiting;
  const b = $('#ntfBadge');
  if (b) { b.hidden = !w; b.textContent = w || ''; }
}
function parseRoute() {
  const parts = location.hash.replace(/^#\/?/, '').split('/');
  const view = NAV.some(n => n[0] === parts[0]) ? parts[0] : 'dash';
  return { view, tab: view === 'notify' ? (NOTIFY_TABS.some(t => t[0] === parts[1]) ? parts[1] : 'queue') : '' };
}
function setTitle(title, crumb = '') {
  $('#title').textContent = title;
  $('#crumb').textContent = crumb;
  document.title = `${title} · CARACAL`;
  syncTopbar(true);   // another title may change the toolbar's height
}
async function render(full = false) {
  const r = parseRoute();
  const changed = full || r.view !== S.view || r.tab !== S.tab;
  S.view = r.view; S.tab = r.tab;
  updateNav();
  $('#aside').classList.remove('open');
  const view = $('#view');
  try {
    await VIEWS[S.view](view, changed);
    if (changed) { view.classList.remove('enter'); void view.offsetWidth; view.classList.add('enter'); }
  } catch (e) {
    view.innerHTML = `<section class="card">${emptyState('warn', T('Stránku se nepodařilo načíst', 'The page could not be loaded'), esc(e.message))}</section>`;
  }
}
window.addEventListener('hashchange', () => render());
// The toolbar gets lower once the page scrolls. A bottom margin of the difference keeps the page below it in place:
// without it the page got shorter by the same amount, which moved the scroll position back over the threshold and
// the toolbar flickered between both states.
function topbarGap(tb) {
  const c = tb.cloneNode(true);
  [c, ...c.querySelectorAll('[id]')].forEach(x => x.removeAttribute('id'));
  c.setAttribute('aria-hidden', 'true');
  c.style.cssText = `position:absolute;visibility:hidden;left:0;top:0;width:${tb.offsetWidth}px;margin:0`;
  [c, ...c.querySelectorAll('*')].forEach(x => { x.style.transition = 'none'; });
  c.classList.remove('scrolled');
  tb.parentNode.append(c);
  const full = c.offsetHeight;
  c.classList.add('scrolled');
  const gap = full - c.offsetHeight;
  c.remove();
  return Math.max(0, gap);
}
function syncTopbar(remeasure = false) {
  const tb = $('#topbar');
  if (!tb) return;
  const on = scrollY > 8;
  if (on === tb.classList.contains('scrolled') && !(remeasure && on)) return;
  tb.style.marginBottom = on ? topbarGap(tb) + 'px' : '';
  tb.classList.toggle('scrolled', on);
}
window.addEventListener('scroll', () => syncTopbar(), { passive: true });
window.addEventListener('resize', () => syncTopbar(true));

async function showApp() {
  $('#login').hidden = true;
  $('#app').hidden = false;
  buildChrome();
  await loadSystem().catch(() => {});
  await render(true);
}

async function loadSystem() {
  try {
    S.system = await api('/api/system');
    S.ok = true;
  } catch (e) { S.ok = false; throw e; }
  finally {
    const dot = $('#liveDot');
    if (dot) dot.className = 'live-dot ' + (S.ok ? 'ok' : 'bad');
  }
  $('#brandHost').textContent = S.system.hostname || '';
}
async function loadPlayer() {
  const [status, assets, options] = await Promise.all([api('/api/v2/player/status'), api('/api/assets'), api('/api/v5/player/live-options').catch(() => [])]);
  S.status = status; S.assets = assets; S.options = options;
}

// ------------------------------------------------------------------ actions (buttons with data-do)

const ACT = {
  refresh() { loadSystem().catch(() => {}); render(true); },
  menu(b) {
    const pop = b._pop || b.nextElementSibling, open = pop.hidden;
    b._pop = pop;
    closeMenus();
    pop.hidden = !open;
    // an open menu lives in <body>: a card that clips its overflow (or animates) cannot cut it
    if (open) { pop._home = b.parentNode; document.body.append(pop); placeMenu(b, pop); }
  },
  async restartPlayer() {
    try { await api('/api/v3/player/restart', { method: 'POST' }); toast(T('Přehrávač se restartuje', 'The player restarts')); } catch (e) { fail(e); }
  },
  async reboot() {
    closeMenus();
    if (!await confirmBox(T('Restartovat celé zařízení? Administrace bude asi minutu nedostupná.', 'Restart the whole device? The administration is unavailable for about a minute.'), { submit: T('Restartovat', 'Restart') })) return;
    try {
      await api('/api/system/reboot', { json: { confirm: 'REBOOT' } });
      toast(T('Zařízení se restartuje…', 'The device restarts…'));
      setTimeout(() => location.reload(), 65000);
    } catch (e) { fail(e); }
  },
  async logout() { await api('/api/logout', { method: 'POST' }).catch(() => {}); location.hash = ''; location.reload(); },
  help() { closeMenus(); helpDialog(); },
  copy(b) {
    const text = b.parentElement.querySelector('code').textContent;
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).catch(() => {
      const a = document.createElement('textarea'); a.value = text; document.body.append(a); a.select(); document.execCommand('copy'); a.remove();
    }).finally(() => toast(T('Zkopírováno', 'Copied')));
  },
};
function closeMenus() { $$('.menu-pop').forEach(p => { p.hidden = true; if (p._home && p.parentNode !== p._home) p._home.append(p); }); }
// a menu opens next to its button and stays on the screen (above the button near the bottom); fixed, so a list
// that clips its overflow does not cut it
function placeMenu(btn, pop) {
  const r = btn.getBoundingClientRect();
  Object.assign(pop.style, { position: 'fixed', right: 'auto', left: '0px', top: '0px' });
  const w = pop.offsetWidth, h = pop.offsetHeight;
  const left = Math.max(8, Math.min(r.right - w, innerWidth - w - 8));
  const top = r.bottom + 6 + h > innerHeight - 8 ? Math.max(8, r.top - h - 6) : r.bottom + 6;
  Object.assign(pop.style, { left: left + 'px', top: top + 'px' });
}
addEventListener('scroll', closeMenus, true);
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-do]');
  if (!e.target.closest('.menu') || (b && b.classList.contains('mi'))) closeMenus();   // a chosen item closes its menu
  if (b && ACT[b.dataset.do] && !b.disabled) {
    e.preventDefault();
    try { await ACT[b.dataset.do](b, e); } catch (err) { fail(err); }
  }
  const lang = e.target.closest('[data-lang]');
  if (lang) setLang(lang.dataset.lang);
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeMenus(); });
$('#menuBtn').onclick = () => $('#aside').classList.toggle('open');
$('#themeBtn').onclick = () => {
  const next = { auto: 'light', light: 'dark', dark: 'auto' }[themePref()];
  store.set('caracal-theme', next === 'auto' ? null : next);
  applyTheme();
};

function helpDialog() {
  const card = (cs, en, pcs, pen, cls = '') => `<div class="${cls}"><b>${T(cs, en)}</b><p>${T(pcs, pen)}</p></div>`;
  modal({
    title: T('Nápověda', 'Help'), wide: true,
    body: `<div class="help-grid">
      ${card('Playlist', 'Playlist', 'Položky se přehrávají postupně; doba zobrazení je počet sekund na obrazovce. Pořadí změníte přetažením za úchyt. Velikost 100 % je původní velikost stránky, televizním dashboardům obvykle sedí 110 až 150 %.', 'Items play one after another; the display time is the number of seconds on the screen. Drag the handle to change the order. A size of 100 % is the original size of the page; TV dashboards usually look best at 110 to 150 %.')}
      ${card('Kolekce Grafany', 'Grafana collections', 'Kolekce přehraje všechny dashboardy Grafany s vybraným tagem, které vidí účet Guest. Nové dashboardy s tagem se přidají samy.', 'A collection plays every Grafana dashboard with the chosen tag that the Guest account can see. New dashboards with the tag are added on their own.')}
      ${card('Přihlášení webů', 'Website logins', 'Profil uloží šifrované jméno a heslo. Buď vyplní přihlašovací formulář na stránce, nebo odpoví na vyskakovací okno prohlížeče (HTTP přihlášení). Profil přiřadíte položce playlistu.', 'A profile stores an encrypted user name and password. It either fills in the log-in form on the page or answers the browser pop-up (HTTP log-in). Assign the profile to a playlist item.')}
      ${card('Oznámení', 'Notifications', 'Jiné aplikace posílají oznámení na obrazovku přes API s vlastním tokenem; hlídače se samy ptají jiných aplikací. Oznámení se zobrazují po jednom, důležitější mají přednost.', 'Other apps send notifications to the screen through the API with their own token; watchers ask other apps on their own. Notifications are shown one at a time, more important ones first.')}
      ${card('Restart přehrávače', 'Restart player', 'Restartuje jen prohlížeč na obrazovce. Pomůže, když stránka zamrzne.', 'Restarts only the browser on the screen. It helps when a page freezes.')}
      ${card('Restart zařízení', 'Restart the device', 'Restartuje celé zařízení. Administrace bude asi minutu nedostupná.', 'Restarts the whole device. The administration is unavailable for about a minute.', 'warn')}
    </div>`,
  });
}

// ------------------------------------------------------------------ overview

const VIEWS = {};
const live = { timer: null, lastId: null, overlay: null };

function liveLabel(s) {
  if (!s || !s.player_online) return ['bad', T('Přehrávač offline', 'Player offline')];
  if (s.cast) return ['frozen', T('Promítá se', 'Casting')];
  if (s.screen_power === 'off') return ['frozen', T('Obrazovka vypnutá', 'Screen off')];
  if (s.collection_frozen) return ['frozen', T('Kolekce zamražena', 'Collection frozen')];
  if (s.frozen) return ['frozen', T('Zamraženo', 'Frozen')];
  return ['ok', T('Přehrává se', 'Playing')];
}
function kindOf(id) {
  const a = S.assets.find(x => String(x.id) === String(id));
  if (a) return a.kind;
  return Number(id) >= 100000 ? 'grafana-tag' : 'web';
}
const kindIcon = k => icon(k === 'grafana-tag' ? 'grafana' : k === 'image' ? 'image' : k === 'video' ? 'video' : k === 'camera' ? 'camera' : k === 'multi' ? 'grid' : 'web');
const kindLabel = k => ({ web: T('Webová stránka', 'Web page'), image: T('Obrázek', 'Picture'), video: 'Video', camera: T('Kamera', 'Camera'), 'grafana-tag': T('Kolekce Grafany', 'Grafana collection'), multi: T('Více na obrazovce', 'Several on the screen') }[k] || k);

function liveSelectHtml() {
  let html = '', open = false;
  for (const o of S.options) {
    if (o.type === 'collection') {
      if (open) html += '</optgroup>';
      html += `<optgroup label="${esc(T('Kolekce Grafany', 'Grafana collection'))}: ${esc(o.name)} (${o.count})"><option value="collection:${o.id}">${esc(T('Celá kolekce', 'Whole collection'))} · ${esc(o.name)}</option>`;
      open = true;
    } else if (o.type === 'dashboard') {
      html += `<option value="dashboard:${o.id}">↳ ${esc(o.name.replace(/^.*? · /, ''))}</option>`;
    } else {
      if (open) { html += '</optgroup>'; open = false; }
      html += `<option value="asset:${o.id}">${esc(o.name)}</option>`;
    }
  }
  return html + (open ? '</optgroup>' : '');
}

function drawLive() {
  const s = S.status, scr = $('#nowScreen');
  if (!scr) return;
  const [cls, label] = liveLabel(s);
  const id = s ? s.current_id : null;
  scr.classList.toggle('off', !s || !s.player_online);
  $('.screen-state', scr).innerHTML = `<span class="badge dot ${cls === 'ok' ? '' : cls}">${esc(label)}</span>`;
  $('.screen-name', scr).textContent = (s && s.current_name) || T('Žádná položka', 'No item');
  $('.screen-sub', scr).textContent = s && s.player_online && id != null ? kindLabel(kindOf(id)) : T('Čeká se na přehrávač', 'Waiting for the player');
  const kind = id != null ? kindOf(id) : 'web';
  if (scr.dataset.kind !== kind) { scr.querySelector(':scope > .ic').outerHTML = kindIcon(kind); scr.dataset.kind = kind; }
  const p = s && s.duration && s.remaining != null && !s.frozen ? Math.max(0, Math.min(100, (1 - s.remaining / s.duration) * 100)) : (s && s.frozen ? 100 : 0);
  $('.prog i', scr).style.width = p + '%';
  if (live.lastId !== null && id !== live.lastId) { scr.classList.remove('switched'); void scr.offsetWidth; scr.classList.add('switched'); }
  live.lastId = id;
  const cast = s && s.player_online && s.cast, frozen = s && (s.frozen || s.collection_frozen), off = s && !cast && s.screen_power === 'off';
  if (cast) $('.screen-name', scr).textContent = cast.who ? T(`Promítá: ${cast.who}`, `Casting: ${cast.who}`) : T('Někdo promítá svou obrazovku', 'Someone is casting their screen');
  if (cast) $('.screen-sub', scr).textContent = T('Playlist čeká a po skončení promítání pokračuje', 'The playlist waits and goes on when the cast ends');
  const castEnd = $('#castEnd'); if (castEnd) castEnd.hidden = !cast;
  if (off) $('.screen-name', scr).textContent = T('Obrazovka je vypnutá', 'The screen is off');
  if (off) $('.screen-sub', scr).textContent = T('Nic se nepřehrává, dokud ji nezapnete', 'Nothing plays until you switch it on');
  $('#nowCount').textContent = !s || !s.player_online ? '—' : off || cast ? '—' : frozen ? T('Zamraženo', 'Frozen') : s.remaining == null ? '—' : `${s.remaining} s`;
  $('#nowCountLabel').textContent = !s || !s.player_online ? T('Přehrávač neodpovídá', 'The player does not answer') : cast ? T('promítání', 'casting') : off ? T('obrazovka vypnutá', 'screen off') : frozen ? T('až do odmrazení', 'until resumed') : T('do další položky', 'to the next item');
  $('#liveResume').hidden = !frozen || off || !!cast;
  if (off || cast) $('.prog i', scr).style.width = '0%';
  // while the screen is off or someone casts, the player takes no commands: the controls wait
  document.querySelectorAll('.now-side [data-do="next"], .now-side [data-do="reloadPage"], #liveShow, #liveFreeze, #liveSelect').forEach(x => {
    x.disabled = !!(off || cast);
    if (cast) x.title = T('Na obrazovce se promítá', 'Someone is casting to the screen');
    else if (off) x.title = T('Obrazovka je vypnutá', 'The screen is off');
    else if (x.dataset.do === 'reloadPage') x.title = T('Načte položku na obrazovce znovu, její čas běží dál', 'Loads the item on the screen again, its time goes on');
    else x.removeAttribute('title');
  });
  drawScreenPower(s);
  const sel = $('#liveSelect');
  if (sel && id != null && document.activeElement !== sel && !sel.dataset.touched) {
    const v = (Number(id) >= 100000 ? 'dashboard:' : 'asset:') + id;
    if (sel.value !== v && [...sel.options].some(o => o.value === v)) { sel.value = v; liveSelectChanged(); }
  }
}
// The screen on and off: the button, and what the player could do the last time (HDMI-CEC, the HDMI picture)
function drawScreenPower(s) {
  const b = $('#screenPower'), note = $('#screenNote');
  if (!b) return;
  const off = s && s.screen_power === 'off';
  b.innerHTML = off ? `${icon('sun')}<span>${T('Zapnout obrazovku', 'Switch the screen on')}</span>` : `${icon('moon')}<span>${T('Vypnout obrazovku', 'Switch the screen off')}</span>`;
  b.classList.toggle('primary', !!off);
  const r = s && s.screen, fresh = r && r.state === s.screen_power;
  const text = !fresh ? '' : {
    ok: r.state === 'off' ? T('Televize přešla přes HDMI-CEC do pohotovosti a obraz je vypnutý.', 'The TV went to standby over HDMI-CEC and the picture is off.')
      : T('Televize se přes HDMI-CEC zapnula a přepnula na tento vstup.', 'The TV came on over HDMI-CEC and switched to this input.'),
    none: r.state === 'off' ? T('Vypnutý je signál HDMI: monitor se uspí, televize ukáže „Žádný signál“ a podle svého nastavení se vypne. HDMI-CEC tu není k dispozici (v Dockeru ho obstarává agent CARACAL Fleet).', 'The HDMI signal is off: a monitor sleeps, a TV shows “No signal” and switches off as its settings say. HDMI-CEC is not available here (on Docker the CARACAL Fleet agent does it).') : '',
    no_tv: T('Televize přes HDMI-CEC neodpovídá: zapněte CEC v jejím nastavení (Anynet+, Bravia Sync, SimpLink, VIERA Link, EasyLink…). Signál HDMI je vypnutý i tak.', 'The TV does not answer over HDMI-CEC: switch CEC on in its settings (Anynet+, Bravia Sync, SimpLink, VIERA Link, EasyLink…). The HDMI signal is switched anyway.'),
    failed: T('HDMI-CEC selhalo, podrobnosti jsou v logu přehrávače. Signál HDMI je přepnutý i tak.', 'HDMI-CEC failed, see the log of the player. The HDMI signal is switched anyway.'),
  }[r.cec === 'no_answer' ? 'no_tv' : r.cec] || '';
  note.hidden = !text;
  note.textContent = text;
}
function liveSelectChanged() {
  const sel = $('#liveSelect');
  if (!sel) return;
  const col = sel.value.startsWith('collection:');
  $('#liveShow').innerHTML = icon('play') + `<span>${col ? T('Přehrát kolekci', 'Play the collection') : T('Zobrazit teď', 'Show now')}</span>`;
  $('#liveFreeze').innerHTML = icon('snow') + `<span>${col ? T('Zamrazit kolekci', 'Freeze the collection') : T('Zamrazit', 'Freeze')}</span>`;
  $('#liveHint').textContent = col ? T('Přehrání kolekci projede jednou a vrátí se do playlistu, zamrazení ji otáčí bez konce.', 'Playing goes through the collection once and returns to the playlist; freezing keeps rotating it.')
    : T('Zobrazit teď ukáže položku hned a playlist pak pokračuje; zamrazení ji nechá na obrazovce, dokud ji neodmrazíte.', 'Show now shows the item right away and the playlist continues; freezing keeps it on the screen until you resume.');
}
async function liveCommand(action, extra = {}) {
  await api('/api/v6/player/control', { json: { action, ...extra } });
  const msg = { show: T('Přepínám obrazovku', 'Switching the screen'), freeze: T('Položka zamražena', 'Item frozen'), show_collection: T('Spouštím kolekci', 'Playing the collection'),
    freeze_collection: T('Kolekce zamražena', 'Collection frozen'), unfreeze: T('Přehrávání pokračuje', 'Playback resumed'), next: T('Další položka', 'Next item'), reload: T('Stránka se načítá znovu', 'Reloading the page') }[action];
  toast(msg || T('Odesláno', 'Sent'));
  setTimeout(pollLive, 300);
}
Object.assign(ACT, {
  next: () => liveCommand('next'),
  reloadPage: () => liveCommand('reload'),
  async castEnd() {
    const who = S.status && S.status.cast && S.status.cast.who;
    if (!await confirmBox(who ? T(`Promítání uživatele ${who} skončí a obrazovka se vrátí k playlistu.`, `The cast of ${who} ends and the screen goes back to the playlist.`) : T('Promítání skončí a obrazovka se vrátí k playlistu.', 'The cast ends and the screen goes back to the playlist.'), { danger: true, submit: T('Ukončit', 'End'), title: T('Ukončit promítání?', 'End the cast?') })) return;
    try {
      await api('/api/v6/player/cast', { method: 'DELETE' });
      toast(T('Promítání končí', 'The cast ends'));
    } catch (e) { fail(e); }
    setTimeout(pollLive, 300);
  },
  async screenPower() {
    const off = S.status && S.status.screen_power === 'off';
    if (!off && !await confirmBox(T('Obrazovka zhasne a nic se nebude přehrávat, dokud ji znovu nezapnete. Televize s HDMI-CEC přejde do pohotovosti.', 'The screen goes dark and nothing plays until you switch it on again. A TV with HDMI-CEC goes to standby.'), { danger: false, submit: T('Vypnout', 'Switch off'), title: T('Vypnout obrazovku?', 'Switch the screen off?') })) return;
    try {
      await api('/api/player/screen', { method: 'PUT', json: { state: off ? 'on' : 'off' } });
      toast(off ? T('Obrazovka se zapíná', 'The screen comes on') : T('Obrazovka se vypíná', 'The screen goes off'));
    } catch (e) { fail(e); }
    setTimeout(pollLive, 300);
    setTimeout(pollLive, 4000);
  },
  resume: () => liveCommand('unfreeze'),
  liveShow() { const [t, id] = $('#liveSelect').value.split(':'); return t === 'collection' ? liveCommand('show_collection', { collection_id: Number(id) }) : liveCommand('show', { item_id: Number(id) }); },
  liveFreeze() { const [t, id] = $('#liveSelect').value.split(':'); return t === 'collection' ? liveCommand('freeze_collection', { collection_id: Number(id) }) : liveCommand('freeze', { item_id: Number(id) }); },
  showItem: b => liveCommand('show', { item_id: Number(b.dataset.id) }),
  freezeItem: b => liveCommand('freeze', { item_id: Number(b.dataset.id) }),
});
async function pollLive() {
  if (document.hidden || $('#app').hidden || !['dash', 'playlist'].includes(S.view)) return;
  try {
    S.status = await api('/api/v2/player/status');
    if (S.view === 'dash') drawLive();
    if (S.view === 'playlist') markPlaying();
  } catch (e) { /* the next poll tries again */ }
}
setInterval(pollLive, 1000);
setInterval(() => { if (!document.hidden && !$('#app').hidden) loadSystem().then(() => { if (S.view === 'dash') drawMetrics(); }).catch(() => {}); }, 15000);

function meter(label, value, unit, warn, crit) {
  const none = value == null || !Number.isFinite(Number(value));
  const v = none ? 0 : Number(value);
  const cls = none ? 'none' : v >= crit ? 'crit' : v >= warn ? 'warn' : '';
  return `<div class="metric"><span>${label}</span><div class="meter ${cls}"><span>${none ? '—' : (unit === '°C' ? v.toFixed(1) : Math.round(v * 10) / 10) + (unit === '%' ? ' %' : ' ' + unit)}</span><i style="width:${none ? 0 : Math.min(100, unit === '°C' ? v : v)}%"></i></div></div>`;
}
function drawMetrics() {
  const s = S.system, el = $('#metrics');
  if (!s || !el) return;
  el.innerHTML = meter('CPU', s.cpu, '%', 70, 90) + meter('RAM', s.ram, '%', 80, 92) + meter(T('Disk', 'Disk'), s.disk, '%', 80, 92) + meter(T('Teplota', 'Temperature'), s.temperature, '°C', 70, 80);
  const d = Math.floor(s.uptime / 86400), h = Math.floor((s.uptime % 86400) / 3600);
  const cols = S.assets.filter(a => a.kind === 'grafana-tag').length;
  $('#devInfo').innerHTML = `<dt>${T('Název zařízení', 'Device name')}</dt><dd>${esc(s.hostname)}</dd>
    <dt>CARACAL</dt><dd>${esc(s.version || '—')}</dd>
    <dt>${T('Běží', 'Runs')}</dt><dd>${s.runtime === 'docker' ? T('v Dockeru', 'in Docker') : T('přímo v systému', 'directly on the system')}</dd>
    <dt>${T('Doba běhu', 'Uptime')}</dt><dd>${d ? `${d} ${T('d', 'd')} ` : ''}${h} h</dd>
    <dt>Playlist</dt><dd>${S.assets.length} ${T('položek', 'items')}${cols ? ` · ${cols} ${T('kolekcí Grafany', 'Grafana collections')}` : ''}</dd>`;
}

VIEWS.dash = async (root, changed) => {
  setTitle(T('Přehled', 'Overview'));
  await loadPlayer();
  if (changed || !$('#nowScreen')) {
    root.innerHTML = `
      <section class="card now-card">
        <div class="screen" id="nowScreen">${icon('web')}<div class="screen-state"></div><div class="screen-name"></div><div class="screen-sub"></div><div class="prog"><i></i></div></div>
        <div class="now-side">
          <div class="now-count"><b id="nowCount">—</b><span class="muted" id="nowCountLabel"></span></div>
          <div class="action-group"><button class="btn" id="liveResume" data-do="resume" hidden>${icon('play')}<span>${T('Pokračovat', 'Resume')}</span></button><button class="btn" data-do="next">${icon('next')}<span>${T('Další položka', 'Next item')}</span></button><button class="btn" data-do="reloadPage" title="${T('Načte položku na obrazovce znovu, její čas běží dál', 'Loads the item on the screen again, its time goes on')}">${icon('refresh')}<span>${T('Obnovit stránku', 'Reload page')}</span></button></div>
          <div class="pick"><span class="pick-label">${T('Zobrazit na obrazovce', 'Show on the screen')}</span>
            <div class="pick-row"><select id="liveSelect"></select><button class="btn primary" id="liveShow" data-do="liveShow"></button><button class="btn" id="liveFreeze" data-do="liveFreeze"></button></div>
            <small class="muted" id="liveHint"></small></div>
          <div class="screen-power"><button class="btn" id="castEnd" data-do="castEnd" hidden>${icon('x')}<span>${T('Ukončit promítání', 'End the cast')}</span></button><button class="btn" id="screenPower" data-do="screenPower"></button><small class="muted" id="screenNote" hidden></small></div>
        </div>
      </section>
      <div class="metrics4" id="metrics"></div>
      <div class="grid two">
        <section class="card" id="overlayCard"><div class="card-head"><h2>${icon('screen')}${T('Odpočet na obrazovce', 'Countdown on the screen')}</h2></div>
          <p class="card-intro">${T('Tenká lišta na spodním okraji obrazovky se plní zleva doprava a ukazuje, za jak dlouho se přepne na další položku.', 'A thin bar at the bottom edge of the screen fills from left to right and shows how soon the next item comes.')}</p>
          <div class="setting"><span><b>${T('Zobrazovat odpočet', 'Show the countdown')}</b></span><input type="checkbox" class="switch" id="ovEnabled"></div>
          <div class="setting"><div class="slider-row" style="width:100%"><span>${T('Výška lišty', 'Bar height')}</span><input type="range" id="ovRange" min="2" max="40" step="1"><input type="number" id="ovSize" min="1" step="1"></div></div>
        </section>
        <section class="card"><div class="card-head"><h2>${icon('info')}${T('Zařízení', 'Device')}</h2></div><dl class="kv" id="devInfo"></dl></section>
      </div>
      <section class="card screen-card" id="screenCard"></section>`;
    $('#liveSelect').innerHTML = liveSelectHtml();
    $('#liveSelect').onchange = () => { $('#liveSelect').dataset.touched = '1'; liveSelectChanged(); };
    liveSelectChanged();
    bindOverlay();
    drawScreenCard();
  }
  drawLive();
  drawMetrics();
};

async function bindOverlay() {
  try { live.overlay = await api('/api/v4/player/overlay-settings'); } catch (e) { $('#overlayCard').hidden = true; return; }
  const en = $('#ovEnabled'), range = $('#ovRange'), num = $('#ovSize');
  const show = () => { en.checked = !!live.overlay.enabled; range.value = Math.min(40, live.overlay.size); num.value = live.overlay.size; range.disabled = num.disabled = !en.checked; };
  const save = async (patch, msg) => {
    try { live.overlay = await api('/api/v4/player/overlay-settings', { method: 'PUT', json: { ...live.overlay, ...patch } }); show(); toast(msg); } catch (e) { fail(e); show(); }
  };
  show();
  en.onchange = () => save({ enabled: en.checked }, en.checked ? T('Odpočet zapnut', 'Countdown on') : T('Odpočet vypnut', 'Countdown off'));
  range.oninput = () => { num.value = range.value; };
  range.onchange = () => save({ size: Number(range.value) }, T(`Výška lišty ${range.value} px`, `Bar height ${range.value} px`));
  num.onchange = () => { const v = Math.max(1, Math.round(Number(num.value) || 1)); save({ size: v }, T(`Výška lišty ${v} px`, `Bar height ${v} px`)); };
}

// ------------------------------------------------------------------ what the screen shows (a picture taken by the overlay)

window.caracalScreenshot = async function () {
  const { id } = await api('/api/screenshot', { method: 'POST' });
  const until = Date.now() + 20000;
  while (Date.now() < until) {
    await new Promise(r => setTimeout(r, 700));
    const s = await api('/api/screenshot');
    if (s.id === id) { if (s.error) throw new Error(s.error); return '/api/screenshot.jpg?t=' + Math.round(s.taken * 1000); }
  }
  throw new Error(T('Obrazovka neodpověděla. Běží overlay (služba caracal-overlay)?', 'The screen did not answer. Is the overlay running (caracal-overlay service)?'));
};
const ago = t => { const s = Math.max(0, Math.round(Date.now() / 1000 - t)); return s < 60 ? T('před chvílí', 'just now') : s < 3600 ? T(`před ${Math.round(s / 60)} min`, `${Math.round(s / 60)} min ago`) : when(t); };
const shot = { auto: null };
const screenHidden = () => store.get('caracal-screen-hidden') === '1';
async function drawScreenCard() {
  const card = $('#screenCard');
  if (!card) return;
  let info = {};
  try { info = await api('/api/screenshot'); } catch (e) { /* no picture yet */ }
  const has = info.taken && info.id, hidden = screenHidden();
  card.classList.toggle('collapsed', hidden);
  card.innerHTML = `<div class="card-head"><h2>${icon('eye')}${T('Na obrazovce', 'On screen')}</h2>
      <div class="row-actions">${hidden ? '' : `<span class="muted" id="shotNote">${has ? T('Snímek ', 'Captured ') + ago(info.taken) : ''}</span>
        <label class="check-inline"><input type="checkbox" class="switch" id="shotAuto"> ${T('Každých 10 s', 'Every 10 s')}</label>
        <button class="btn sm" data-do="shotRefresh" id="shotBtn">${icon('refresh')}${has ? T('Obnovit', 'Refresh') : T('Zobrazit obrazovku', 'Show the screen')}</button>`}
        <button class="btn sm ghost" data-do="shotToggle">${hidden ? T('Zobrazit', 'Show') : T('Skrýt', 'Hide')}</button></div></div>
    ${hidden ? '' : `<div class="shot" id="shotBox">${has ? `<img src="/api/screenshot.jpg?t=${Math.round(info.taken * 1000)}" alt="${T('Obrazovka zařízení', 'Device screen')}">` : `<span>${T('Snímek toho, co televize právě ukazuje – stránka, odpočet i oznámení.', 'A picture of what the TV shows right now – the page, the countdown and notifications.')}</span>`}</div>`}`;
  const auto = $('#shotAuto');
  if (auto) {
    auto.checked = !!shot.auto;
    auto.onchange = () => { clearInterval(shot.auto); shot.auto = auto.checked ? setInterval(() => { if (!$('#shotBox')) { clearInterval(shot.auto); shot.auto = null; } else if (!document.hidden) ACT.shotRefresh(); }, 10000) : null; };
  }
}
Object.assign(ACT, {
  async shotRefresh() {
    const btn = $('#shotBtn'), box = $('#shotBox');
    if (!btn || !box) return;
    btn.classList.add('busy');
    try {
      const url = await window.caracalScreenshot();
      const img = new Image();
      img.onload = () => box.replaceChildren(img);
      img.alt = T('Obrazovka zařízení', 'Device screen');
      img.src = url;
      $('#shotNote').textContent = T('Snímek ', 'Captured ') + ago(Date.now() / 1000);
    } catch (e) { $('#shotNote').textContent = e.message; }
    finally { btn.classList.remove('busy'); btn.lastChild.textContent = T('Obnovit', 'Refresh'); }
  },
  shotToggle() {
    const hide = !screenHidden();
    store.set('caracal-screen-hidden', hide ? '1' : '0');
    if (hide) { clearInterval(shot.auto); shot.auto = null; }
    drawScreenCard();
  },
});

// ------------------------------------------------------------------ playlist

const grafanaCfg = a => { try { return JSON.parse(a.source || '{}'); } catch (e) { return {}; } };
const hostOf = u => { try { return new URL(u).host; } catch (e) { return u; } };
function sourceText(a) {
  if (a.kind === 'grafana-tag') { const c = grafanaCfg(a); return `${T('tag', 'tag')} ${c.tag || '?'} · ${hostOf(c.grafana_url || '')}`; }
  if (a.kind === 'web') return a.source;
  if (a.kind === 'multi') {
    const m = multiCfg(a);
    return `${layoutName(m.layout)} · ${m.cells.map(c => isWidget(c.source) ? widgetName(c.source) : hostOf(c.source)).join(', ')}`;
  }
  if (a.kind === 'camera') {
    let c = {};
    try { c = JSON.parse(a.source || '{}'); } catch { /* ignore */ }
    const streams = c.streams || [];
    return `${streams.length} ${T(streams.length === 1 ? 'stream' : 'streamy', streams.length === 1 ? 'stream' : 'streams')} · ${[...new Set(streams.map(x => hostOf(x.url)))].join(', ')}`;
  }
  return String(a.source || '').split('/').pop();
}
// An item shown only from / until a time (the browser's local time, stored as Unix time)
const toLocalInput = ts => (ts ? new Date(ts * 1000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16) : '');
const fromLocalInput = v => (v ? Math.round(new Date(v).getTime() / 1000) : null);
const fmtWhen = ts => new Date(ts * 1000).toLocaleString(S.lang === 'en' ? 'en-GB' : 'cs-CZ', { day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' });
function validityText(a) {
  return a.valid_from && a.valid_until ? `${fmtWhen(a.valid_from)} – ${fmtWhen(a.valid_until)}` : a.valid_from ? T('od ', 'from ') + fmtWhen(a.valid_from) : T('do ', 'until ') + fmtWhen(a.valid_until);
}
function validityTag(a) {
  if (!a.valid_from && !a.valid_until) return '';
  const now = Date.now() / 1000;
  const [cls, label] = a.valid_until && now >= a.valid_until ? ['', T('Skončila', 'Ended')] : a.valid_from && now < a.valid_from ? ['accent', T('Čeká', 'Waiting')] : ['ok', T('Platí', 'Valid')];
  return `<span class="tag ${cls}" title="${esc(validityText(a))}">${icon('clock')}${label} · ${esc(validityText(a))}</span>`;
}
const validityFields = (a = {}) => `<details class="validity" ${a.valid_from || a.valid_until ? 'open' : ''}><summary>${T('Platnost', 'Validity')}</summary>
  <p class="muted">${T('Položka se přehrává jen v tomto období. Mimo něj ji player přeskočí; prázdné = bez omezení.', 'The item plays only in this period. Outside it the player skips it; empty = no limit.')}</p>
  <div class="row2"><label>${T('Od', 'From')}<input type="datetime-local" name="valid_from" value="${toLocalInput(a.valid_from)}"></label><label>${T('Do', 'Until')}<input type="datetime-local" name="valid_until" value="${toLocalInput(a.valid_until)}"></label></div></details>`;
const validityBody = f => ({ valid_from: fromLocalInput(f.get('valid_from')), valid_until: fromLocalInput(f.get('valid_until')) });
const saveValidity = (id, f) => api(`/api/assets/${id}/validity`, { method: 'PUT', json: validityBody(f) });
function dashboardsOf(id) { return S.options.filter(o => o.type === 'dashboard' && String(o.parent_id) === String(id)); }
function plRow(a, i) {
  const scalable = a.kind === 'web' || a.kind === 'grafana-tag';
  const prof = a.auth_profile_id ? S.profiles.find(p => String(p.id) === String(a.auth_profile_id)) : null;
  const dashes = a.kind === 'grafana-tag' ? dashboardsOf(a.id) : [];
  const open = S.open.has(String(a.id)), scaleOpen = S.openScale.has(String(a.id));
  const k = a.kind === 'grafana-tag' ? 'grafana' : a.kind;
  let html = `<li class="pl-row" data-id="${a.id}">
    <button class="handle" draggable="true" title="${T('Přetáhněte pro změnu pořadí', 'Drag to change the order')}" aria-label="${T('Přesunout', 'Move')}">${icon('drag')}</button>
    <span class="idx">${i + 1}</span><span class="kind k-${k}">${kindIcon(a.kind)}</span>
    <div class="pl-main"><b>${esc(a.name)}</b><small>${esc(sourceText(a))}</small>
      <div class="row-tags">${validityTag(a)}${scalable ? `<button class="tag" data-do="toggleScale" data-id="${a.id}" title="${T('Velikost obsahu', 'Content size')}">${pct(a.scale)} %</button>` : ''}
        ${scrollTag(a)}
        ${scalable && a.dark ? `<span class="tag" title="${T('Tmavý režim', 'Dark mode')}">${icon('moon')}${(DARK_MODES().find(([m]) => m === a.dark) || [])[1] || ''}</span>` : ''}
        ${a.auth_profile_id ? `<span class="tag accent">${icon('lock')}${esc(prof ? prof.name : T('Přihlášení', 'Login'))}</span>` : ''}
        ${a.kind === 'grafana-tag' ? `<button class="expand ${open ? 'open' : ''}" data-do="toggleDash" data-id="${a.id}">${icon('chev')}${dashes.length} ${T('dashboardů', 'dashboards')}</button>` : ''}</div></div>
    <span class="pl-dur">${a.duration} s</span>
    <span class="pl-actions">${a.kind !== 'grafana-tag' ? `<button class="icon-btn" data-do="showItem" data-id="${a.id}" title="${T('Zobrazit teď', 'Show now')}" aria-label="${T('Zobrazit teď', 'Show now')}">${icon('play')}</button>` : ''}
      <button class="icon-btn" data-do="editItem" data-id="${a.id}" title="${T('Upravit', 'Edit')}" aria-label="${T('Upravit', 'Edit')}">${icon('edit')}</button>
      <span class="menu"><button class="icon-btn" data-do="menu" aria-haspopup="menu" title="${T('Další akce', 'More actions')}" aria-label="${T('Další akce', 'More actions')}">${icon('more')}</button>
        <span class="menu-pop" role="menu" hidden>
          ${a.kind !== 'grafana-tag' ? `<button class="mi" data-do="freezeItem" data-id="${a.id}">${icon('snow')}${T('Zamrazit na obrazovce', 'Freeze on the screen')}</button>` : ''}
          ${scalable ? `<button class="mi" data-do="toggleScale" data-id="${a.id}">${icon('search')}${T('Velikost obsahu', 'Content size')}</button>` : ''}
          ${a.kind === 'web' || a.kind === 'grafana-tag' || a.kind === 'multi' ? `<button class="mi" data-do="pickScroll" data-id="${a.id}">${icon('start')}${T('Začátek stránky…', 'Where the page starts…')}</button>` : ''}
          <hr><button class="mi danger" data-do="deleteItem" data-id="${a.id}">${icon('trash')}${T('Smazat', 'Delete')}</button></span></span></span></li>`;
  if (scalable && scaleOpen) {
    html += `<li class="pl-sub" data-for="${a.id}"><div class="slider-row"><span>${T('Velikost obsahu', 'Content size')}</span><input type="range" min="50" max="300" step="5" value="${pct(a.scale)}" data-scale-range="${a.id}"><input type="number" min="50" max="300" step="5" value="${pct(a.scale)}" data-scale-num="${a.id}"></div>
      <div class="presets">${[75, 100, 125, 150].map(v => `<button class="btn sm" data-do="scalePreset" data-id="${a.id}" data-v="${v}">${v} %</button>`).join('')}<button class="btn sm primary" data-do="saveScale" data-id="${a.id}">${T('Uložit velikost', 'Save size')}</button></div></li>`;
  }
  if (open) {
    html += dashes.map(d => `<li class="dash" data-dash="${d.id}"><span class="dash-name">${icon('grafana')}<span>${esc(d.name.replace(/^.*? · /, ''))}</span></span>
      <span class="pl-actions"><button class="icon-btn" data-do="showItem" data-id="${d.id}" title="${T('Zobrazit teď', 'Show now')}">${icon('play')}</button><button class="icon-btn" data-do="freezeItem" data-id="${d.id}" title="${T('Zamrazit', 'Freeze')}">${icon('snow')}</button></span></li>`).join('')
      || `<li class="dash"><span class="muted">${T('Kolekce zatím nemá žádné dashboardy (nebo je Grafana nedostupná).', 'The collection has no dashboards yet (or Grafana is unreachable).')}</span></li>`;
  }
  return html;
}
function markPlaying() {
  const id = S.status && S.status.player_online ? String(S.status.current_id) : '';
  const parent = Number(id) >= 100000 ? String(Math.floor(Number(id) / 100000)) : id;
  $$('.pl-row').forEach(r => r.classList.toggle('playing', r.dataset.id === parent));
  $$('.dash').forEach(r => r.classList.toggle('playing', r.dataset.dash === id));
}
function drawPlaylist() {
  const list = $('#plList');
  if (!list) return;
  $('#plCount').textContent = S.assets.length;
  const html = S.assets.map(plRow).join('');
  // the view refreshes every few seconds: the list is drawn again only when it changed, never under an open menu
  if ((html && list.dataset.html === html) || $('body > .menu-pop:not([hidden])')) return markPlaying();
  list.dataset.html = html;
  list.innerHTML = html || `<li>${emptyState('playlist', T('Playlist je prázdný', 'The playlist is empty'), T('Přidejte webovou stránku, obrázek, video nebo všechny dashboardy Grafany s jedním tagem.', 'Add a web page, a picture, a video or all Grafana dashboards with one tag.'),
    `<button class="btn primary" data-do="addWeb">${icon('plus')}${T('Přidat web', 'Add website')}</button><button class="btn" data-do="upload">${icon('upload')}${T('Nahrát médium', 'Upload media')}</button>`)}</li>`;
  markPlaying();
  bindDrag(list);
  $$('[data-scale-range]', list).forEach(r => { r.oninput = () => { $(`[data-scale-num="${r.dataset.scaleRange}"]`).value = r.value; }; });
  $$('[data-scale-num]', list).forEach(n => { n.oninput = () => { $(`[data-scale-range="${n.dataset.scaleNum}"]`).value = n.value; }; });
}
function bindDrag(list) {
  let dragged = null;
  $$('.handle', list).forEach(h => {
    h.ondragstart = e => { dragged = h.closest('.pl-row'); dragged.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', dragged.dataset.id); };
    h.ondragend = () => { $$('.pl-row', list).forEach(r => r.classList.remove('dragging', 'drop-before', 'drop-after')); dragged = null; };
  });
  list.ondragover = e => {
    if (!dragged) return;
    e.preventDefault();
    const t = e.target.closest('.pl-row');
    $$('.pl-row', list).forEach(r => r.classList.remove('drop-before', 'drop-after'));
    if (t && t !== dragged) { const r = t.getBoundingClientRect(); t.classList.add(e.clientY < r.top + r.height / 2 ? 'drop-before' : 'drop-after'); }
  };
  list.ondrop = async e => {
    e.preventDefault();
    const t = e.target.closest('.pl-row');
    if (!dragged || !t || t === dragged) return;
    const before = t.classList.contains('drop-before');
    const ids = S.assets.map(a => a.id).filter(id => String(id) !== dragged.dataset.id);
    const at = ids.findIndex(id => String(id) === t.dataset.id) + (before ? 0 : 1);
    ids.splice(at, 0, Number(dragged.dataset.id));
    try {
      await api('/api/playlist/reorder', { method: 'PUT', json: { ids } });
      S.assets = ids.map(id => S.assets.find(a => a.id === id));
      toast(T('Pořadí uloženo', 'Order saved'));
    } catch (err) { fail(err); }
    drawPlaylist();
  };
}

VIEWS.playlist = async (root, changed) => {
  setTitle('Playlist');
  await loadPlayer();
  S.profiles = await api('/api/profiles').catch(() => []);
  if (changed || !$('#plList')) {
    root.innerHTML = `<section class="card flush"><div class="toolbar"><h2 class="grow">Playlist <span class="badge" id="plCount"></span></h2>
        <div class="menu"><button class="btn primary" data-do="menu" aria-haspopup="menu">${icon('plus')}<span>${T('Přidat', 'Add')}</span>${icon('chev')}</button>
          <div class="menu-pop" role="menu" hidden>
            <button class="mi" data-do="addWeb">${icon('web')}<span>${T('Webová stránka', 'Web page')}</span></button>
            <button class="mi" data-do="addMulti">${icon('grid')}<span>${T('Více na jedné obrazovce', 'Several on one screen')}</span></button>
            <button class="mi" data-do="addGrafana">${icon('grafana')}<span>${T('Grafana podle tagu', 'Grafana by tag')}</span></button>
            <button class="mi" data-do="addCamera">${icon('camera')}<span>${T('Kamera', 'Camera')}</span></button>
            <button class="mi" data-do="addElenvar">${icon('eye')}<span>${T('Kamery z Elenvaru', 'Cameras from Elenvar')}</span></button>
            <button class="mi" data-do="upload">${icon('upload')}<span>${T('Obrázek nebo video', 'Picture or video')}</span></button></div></div></div>
      <ol class="list" id="plList"></ol></section>
      <section class="card" id="darkCard" hidden><div class="setting"><span><b>${T('Weby v tmavém režimu', 'Websites in dark mode')}</b>
        <small>${T('Platí pro všechny weby a dashboardy Grafany, u položky jde nastavit jinak.', 'Applies to every website and Grafana dashboard; an item can have its own choice.')}</small></span>
        <select id="webDark" style="width:auto;min-width:220px">${DARK_MODES().map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select></div>
        <small class="muted" id="webDarkHint"></small></section>
      <section class="card" id="zonesCard" hidden></section>
      <p class="muted" style="font-size:13px">${T('Pořadí změníte přetažením za úchyt vlevo.', 'Drag the handle on the left to change the order.')}</p>`;
  }
  drawPlaylist();
  bindWebDark();
};

// dark mode of websites: the device's setting and the choice of each website / Grafana collection
const DARK_MODES = () => [['off', T('Vypnuto', 'Off')], ['dark', T('Tmavý vzhled webu', "The site's dark look")], ['force', T('Vynutit tmavý', 'Force dark')]];
const darkHint = v => ({
  off: T('Weby se zobrazují tak, jak je navrhl jejich autor.', 'Websites look the way their authors made them.'),
  dark: T('Weby, které mají vlastní tmavý vzhled, ho použijí (jako při tmavém režimu systému).', 'Websites with their own dark look use it (as with the dark mode of the system).'),
  force: T('Navíc ztmaví i weby bez tmavého vzhledu. Barvy pak může upravit prohlížeč.', 'Also darkens websites without a dark look; the browser may then change their colours.'),
}[v] || '');
async function bindWebDark() {
  const sel = $('#webDark');
  if (!sel) return;
  try { const ps = await api('/api/player/settings'); S.webDark = ps.web_dark; S.layout = ps.layout || {}; } catch { return; }
  drawZones();
  $('#darkCard').hidden = false;
  sel.value = S.webDark;
  $('#webDarkHint').textContent = darkHint(S.webDark);
  sel.onchange = async () => {
    try {
      S.webDark = (await api('/api/player/settings', { method: 'PUT', json: { web_dark: sel.value } })).web_dark;
      toast(T('Tmavý režim webů uložen', 'Dark mode of websites saved'));
    } catch (e) { fail(e); sel.value = S.webDark; }
    $('#webDarkHint').textContent = darkHint(S.webDark);
    drawPlaylist();
  };
}
function darkField(v, grafana = false) {
  const modes = DARK_MODES().filter(([m]) => !grafana || m !== 'force');
  const own = (DARK_MODES().find(([m]) => m === (S.webDark || 'off')) || [])[1] || '';
  return `<label>${T('Tmavý režim', 'Dark mode')}<select name="dark"><option value="">${T('Podle zařízení', 'As the device')}${own ? ` (${own.toLowerCase()})` : ''}</option>
    ${modes.map(([m, l]) => `<option value="${m}" ${v === m ? 'selected' : ''}>${l}</option>`).join('')}</select>
    <small>${grafana ? T('Grafana dostane svůj tmavý motiv.', 'Grafana gets its dark theme.') : T('„Vynutit“ ztmaví i web bez vlastního tmavého vzhledu.', '"Force" darkens also a website without a dark look of its own.')}</small></label>`;
}
const saveDark = (id, f) => api(`/api/assets/${id}/dark`, { method: 'PUT', json: { dark: f.get('dark') || null } });

async function profileOptions(sel = '') {
  if (!S.profiles.length) S.profiles = await api('/api/profiles').catch(() => []);
  return `<option value="">${T('Bez přihlášení', 'No login')}</option>` + S.profiles.map(p => `<option value="${p.id}" ${String(sel) === String(p.id) ? 'selected' : ''}>${esc(p.name)}</option>`).join('');
}
const scaleField = (v = 1) => `<label>${T('Velikost obsahu', 'Content size')}<input name="scale" inputmode="decimal" value="${String(Number(v || 1)).replace('.', S.lang === 'cs' ? ',' : '.')}" required><small>${T('0,5 = 50 %, 1 = 100 %, 1,3 = 130 %, nejvýš 3', '0.5 = 50 %, 1 = 100 %, 1.3 = 130 %, at most 3')}</small></label>`;

function uploadForm(form) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    const bar = $('.upload-bar', form), fill = $('.upload-bar i', form);
    bar.hidden = false;
    x.upload.onprogress = e => { if (e.lengthComputable) fill.style.width = (e.loaded / e.total * 100) + '%'; };
    x.onload = () => {
      let j = {};
      try { j = JSON.parse(x.responseText); } catch (e) { /* no body */ }
      if (x.status >= 200 && x.status < 300) resolve(j); else reject(new Error(j.detail || T('Nahrání selhalo', 'Upload failed')));
    };
    x.onerror = () => reject(new Error(T('Chyba sítě', 'Network error')));
    x.open('POST', '/api/assets/upload');
    x.send(new FormData(form));
  });
}

Object.assign(ACT, {
  async addWeb() {
    modal({
      title: T('Přidat web', 'Add website'),
      body: `<div class="form"><label>${T('Název', 'Name')}<input name="name" required placeholder="${T('např. Zabbix dashboard', 'e.g. Zabbix dashboard')}"></label>
        <label>URL<input name="source" type="url" required placeholder="https://"></label>
        <div class="row2"><label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="5" value="30" required></label>${scaleField(1)}</div>
        <label>${T('Přihlašovací profil', 'Login profile')}<select name="auth_profile_id">${await profileOptions()}</select></label>
        ${darkField('')}</div>`,
      submit: T('Přidat', 'Add'),
      onSubmit: async f => {
        const r = await api('/api/v9/assets/web', { json: { name: f.get('name').trim(), source: f.get('source').trim(), duration: Number(f.get('duration')), scale: parseScale(f.get('scale')), auth_profile_id: f.get('auth_profile_id') || null } });
        if (f.get('dark') && r.id) await saveDark(r.id, f);
        toast(T(`Web přidán · ${pct(r.scale)} %`, `Website added · ${pct(r.scale)} %`));
        render(true);
      },
    });
  },
  upload() {
    modal({
      title: T('Nahrát médium', 'Upload media'),
      body: `<div class="form"><label>${T('Soubor (obrázek nebo video)', 'File (picture or video)')}<input name="file" type="file" accept="image/*,video/*" required></label>
        <label>${T('Název', 'Name')}<input name="name" required></label>
        <label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="5" value="15" required><small>${T('Video se během doby zobrazení opakuje.', 'A video loops during the display time.')}</small></label>
        <div class="upload-bar" hidden style="height:6px;border-radius:6px;background:var(--fill);overflow:hidden"><i style="display:block;height:100%;width:0;background:var(--accent);transition:width .2s"></i></div></div>`,
      submit: T('Nahrát', 'Upload'),
      onOpen: form => { form.file.onchange = () => { const f = form.file.files[0]; if (f && !form.name.value) form.name.value = f.name.replace(/\.[^.]+$/, ''); }; },
      onSubmit: async (f, form) => { await uploadForm(form); toast(T('Médium nahráno', 'Media uploaded')); render(true); },
    });
  },
  addGrafana() { grafanaDialog(); },
  async editItem(b) {
    const a = S.assets.find(x => String(x.id) === b.dataset.id);
    if (!a) return;
    if (a.kind === 'grafana-tag') return grafanaDialog(a);
    if (a.kind === 'camera') return cameraDialog(a);
    if (a.kind === 'multi') return multiDialog(a);
    const web = a.kind === 'web';
    modal({
      title: T('Upravit položku', 'Edit item'),
      body: `<div class="form"><label>${T('Název', 'Name')}<input name="name" value="${esc(a.name)}" required></label>
        ${web ? `<label>URL<input name="source" type="url" value="${esc(a.source)}" required></label>` : `<label>${T('Soubor', 'File')}<input value="${esc(sourceText(a))}" disabled></label>`}
        <div class="row2"><label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="5" value="${a.duration}" required></label>${web ? scaleField(a.scale) : '<span></span>'}</div>
        ${web ? `<label>${T('Přihlašovací profil', 'Login profile')}<select name="auth_profile_id">${await profileOptions(a.auth_profile_id)}</select></label>${darkField(a.dark || '')}` : ''}
        ${validityFields(a)}</div>`,
      onSubmit: async f => {
        const scale = web ? parseScale(f.get('scale')) : null;
        await api('/api/assets/' + a.id, { method: 'PUT', json: { name: f.get('name').trim(), source: web ? f.get('source').trim() : a.source, duration: Number(f.get('duration')), auth_profile_id: web ? (f.get('auth_profile_id') || null) : null } });
        if (web) await api(`/api/v7/assets/${a.id}/scale`, { method: 'PUT', json: { scale } });
        if (web && (f.get('dark') || '') !== (a.dark || '')) await saveDark(a.id, f);
        await saveValidity(a.id, f);
        toast(T('Položka uložena', 'Item saved'));
        render(true);
      },
    });
  },
  async deleteItem(b) {
    const a = S.assets.find(x => String(x.id) === b.dataset.id);
    if (!a || !await confirmBox(T(`Smazat položku <b>${esc(a.name)}</b> z playlistu?`, `Delete <b>${esc(a.name)}</b> from the playlist?`), { submit: T('Smazat', 'Delete') })) return;
    await api('/api/assets/' + a.id, { method: 'DELETE' });
    toast(T('Položka smazána', 'Item deleted'));
    render(true);
  },
  toggleDash(b) { const id = b.dataset.id; S.open.has(id) ? S.open.delete(id) : S.open.add(id); drawPlaylist(); },
  toggleScale(b) { const id = b.dataset.id; closeMenus(); S.openScale.has(id) ? S.openScale.delete(id) : S.openScale.add(id); drawPlaylist(); },
  scalePreset(b) { $(`[data-scale-range="${b.dataset.id}"]`).value = b.dataset.v; $(`[data-scale-num="${b.dataset.id}"]`).value = b.dataset.v; },
  async saveScale(b) {
    const v = Number($(`[data-scale-num="${b.dataset.id}"]`).value);
    const r = await api(`/api/v7/assets/${b.dataset.id}/scale`, { method: 'PUT', json: { scale: parseScale(v / 100) } });
    const a = S.assets.find(x => String(x.id) === b.dataset.id);
    if (a) a.scale = r.scale;
    S.openScale.delete(b.dataset.id);
    toast(T(`Velikost ${pct(r.scale)} % uložena`, `Size ${pct(r.scale)} % saved`));
    drawPlaylist();
  },
});

// Several things on one screen: 2 to 4 websites or widgets side by side; each cell is a window of its own on the TV.
const MULTI_LAYOUTS = () => [['2', 2, T('Dvě vedle sebe', 'Two side by side')], ['2v', 2, T('Dvě pod sebou', 'Two stacked')],
  ['3', 3, T('Tři vedle sebe', 'Three side by side')], ['1+2', 3, T('Velká a dvě malé', 'One large, two small')], ['2x2', 4, T('Čtyři', 'Four')]];
const LAYOUT_RECTS = { '2': [[0, 0, 12, 16], [12, 0, 12, 16]], '2v': [[0, 0, 24, 8], [0, 8, 24, 8]], '3': [[0, 0, 8, 16], [8, 0, 8, 16], [16, 0, 8, 16]],
  '1+2': [[0, 0, 16, 16], [16, 0, 8, 8], [16, 8, 8, 8]], '2x2': [[0, 0, 12, 8], [12, 0, 12, 8], [0, 8, 12, 8], [12, 8, 12, 8]] };
const layoutSvg = (l, mark = -1) => `<svg viewBox="-1 -1 26 18" class="layout-svg" aria-hidden="true">${(LAYOUT_RECTS[l] || []).map(([x, y, w, h], i) => `<rect x="${x + .6}" y="${y + .6}" width="${w - 1.2}" height="${h - 1.2}" rx="1.2" class="${i === mark ? 'on' : ''}"/>`).join('')}</svg>`;
const layoutName = l => (MULTI_LAYOUTS().find(x => x[0] === l) || [, , l])[2];
const WIDGET_PREFIX = 'caracal-widget:';
const isWidget = src => String(src || '').startsWith(WIDGET_PREFIX);
const WIDGETS = () => [['clock', T('Hodiny', 'Clock'), ''], ['weather', T('Počasí', 'Weather'), 'city'], ['rss', T('Zprávy z RSS', 'News from RSS'), 'url'], ['text', T('Text', 'Text'), 'text'],
  ['calendar', T('Kalendář (ICS)', 'Calendar (ICS)'), 'url'], ['room', T('Zasedačka (ICS)', 'Meeting room (ICS)'), 'url'], ['table', T('Tabulka (CSV)', 'Table (CSV)'), 'url'], ['qr', T('QR kód', 'QR code'), 'url']];
const widgetHint = (type, param) => ({ calendar: 'https://…/calendar.ics', room: 'https://…/room.ics', table: 'https://…/table.csv', qr: 'https://www.example.com', rss: 'https://…/rss' }[type]
  || { city: T('Praha', 'Prague'), text: T('Vítejte', 'Welcome') }[param] || '');
const widgetParams = src => new URLSearchParams(String(src || '').slice(WIDGET_PREFIX.length));
const widgetName = src => (WIDGETS().find(w => w[0] === widgetParams(src).get('type')) || [, T('Widget', 'Widget')])[1];
function multiCfg(a) {
  let m = {};
  try { m = JSON.parse(a.source || '{}'); } catch { /* broken */ }
  return { layout: m.layout || '2x2', cells: Array.isArray(m.cells) ? m.cells : [] };
}
const scrollTag = a => {
  const y = a.kind === 'multi' ? Math.max(0, ...multiCfg(a).cells.map(c => c.scroll_y || 0)) : a.scroll_y;
  return y ? `<button class="tag" data-do="pickScroll" data-id="${a.id}" title="${T('Stránka začíná posunutá', 'The page starts scrolled down')}">${icon('start')}${a.kind === 'multi' ? T('posunuto', 'scrolled') : Math.round(y) + ' px'}</button>` : '';
};

function cellEditor(i, c = {}) {
  const widget = isWidget(c.source), wp = widgetParams(c.source), wtype = wp.get('type') || 'clock';
  return `<fieldset class="cell-edit" data-cell="${i}"><legend>${layoutSvg(S.multiLayout, i)}${T('Pole', 'Cell')} ${i + 1}</legend>
    <div class="seg" role="radiogroup"><label><input type="radio" name="kind${i}" value="web" ${widget ? '' : 'checked'}><span>${icon('web')}${T('Web', 'Website')}</span></label><label><input type="radio" name="kind${i}" value="widget" ${widget ? 'checked' : ''}><span>${icon('widget')}${T('Widget', 'Widget')}</span></label></div>
    <div data-show="web"><label>URL<input name="url${i}" type="url" placeholder="https://" value="${widget ? '' : esc(c.source || '')}"></label>
      <div class="row3"><label>${T('Přihlášení', 'Login')}<select name="profile${i}">${S.profileOpts(c.auth_profile_id)}</select></label>
        <label>${T('Velikost', 'Size')}<input name="scale${i}" inputmode="decimal" value="${String(Number(c.scale || 1)).replace('.', S.lang === 'cs' ? ',' : '.')}"></label>
        <label>${T('Tmavý režim', 'Dark mode')}<select name="dark${i}"><option value="">${T('Podle zařízení', 'As the device')}</option>${DARK_MODES().map(([m, l]) => `<option value="${m}" ${c.dark === m ? 'selected' : ''}>${l}</option>`).join('')}</select></label></div></div>
    <div data-show="widget" class="row2"><label>${T('Widget', 'Widget')}<select name="wtype${i}">${WIDGETS().map(([v, l]) => `<option value="${v}" ${v === wtype ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <label data-wparam>${T('Nastavení', 'Setting')}<input name="wparam${i}" value="${esc(wp.get('city') || wp.get('url') || wp.get('text') || '')}"></label></div></fieldset>`;
}
function readCells(form, n, old = []) {
  return Array.from({ length: n }, (_, i) => {
    const kind = form.querySelector(`[name="kind${i}"]:checked`).value, keep = old[i] || {};
    if (kind === 'widget') {
      const type = form[`wtype${i}`].value, param = (WIDGETS().find(w => w[0] === type) || [])[2], q = new URLSearchParams({ type, lang: widgetParams(keep.source).get('lang') || S.lang });
      if (param) q.set(param, form[`wparam${i}`].value.trim());
      return { source: WIDGET_PREFIX + q.toString() };
    }
    return { source: form[`url${i}`].value.trim(), auth_profile_id: form[`profile${i}`].value || null, scale: parseScale(form[`scale${i}`].value),
      dark: form[`dark${i}`].value || null, scroll_x: keep.scroll_x || 0, scroll_y: keep.source === form[`url${i}`].value.trim() ? keep.scroll_y || 0 : 0 };
  });
}
async function multiDialog(a = null) {
  const cfg = a ? multiCfg(a) : { layout: '2x2', cells: [] };
  S.multiLayout = cfg.layout;
  const profiles = await profileOptions();
  S.profileOpts = sel => profiles.replace(`value="${sel}"`, `value="${sel}" selected`);
  const count = l => (MULTI_LAYOUTS().find(x => x[0] === l) || [, 4])[1];
  modal({
    title: a ? T('Upravit obrazovku', 'Edit the screen') : T('Více na jedné obrazovce', 'Several on one screen'), wide: true,
    submit: a ? T('Uložit', 'Save') : T('Přidat', 'Add'),
    body: `<div class="form"><div class="row2"><label>${T('Název', 'Name')}<input name="name" required value="${esc(a ? a.name : '')}" placeholder="${T('např. Výroba – přehled', 'e.g. Production overview')}"></label>
        <label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="5" value="${a ? a.duration : 60}" required></label></div>
      <div class="layout-pick" role="radiogroup" aria-label="${T('Rozvržení', 'Layout')}">${MULTI_LAYOUTS().map(([v, n, l]) => `<label class="layout-tile"><input type="radio" name="layout" value="${v}" ${v === cfg.layout ? 'checked' : ''}>${layoutSvg(v)}<span>${l}</span></label>`).join('')}</div>
      <div id="cells"></div>
      <p class="hint">${T('Každé pole je samostatné okno na televizi se stejným přihlášením jako ostatní weby. Na Raspberry Pi s 1 GB paměti dávejte přednost dvěma polím.', 'Every cell is a window of its own on the TV with the same logins as other websites. On a Raspberry Pi with 1 GB of memory prefer two cells.')}</p>
      ${validityFields(a || {})}</div>`,
    onOpen: form => {
      const draw = () => {
        const n = count(S.multiLayout), old = $('#cells', form).children.length ? readCellsSafe(form) : cfg.cells;
        $('#cells', form).innerHTML = Array.from({ length: n }, (_, i) => cellEditor(i, old[i] || {})).join('');
        syncCells(form);
      };
      const readCellsSafe = f => $$('.cell-edit', f).map((_, i) => { try { return readCells(f, i + 1, cfg.cells)[i]; } catch { return {}; } });
      $$('[name="layout"]', form).forEach(r => { r.onchange = () => { S.multiLayout = r.value; draw(); }; });
      form.addEventListener('change', e => { if (e.target.name && /^(kind|wtype)\d/.test(e.target.name)) syncCells(form); });
      draw();
    },
    onSubmit: async (f, form) => {
      const n = count(S.multiLayout);
      const body = { name: f.get('name').trim(), duration: Number(f.get('duration')), layout: S.multiLayout, cells: readCells(form, n, cfg.cells), ...validityBody(f) };
      if (a) await api('/api/assets/multi/' + a.id, { method: 'PUT', json: body });
      else await api('/api/assets/multi', { json: body });
      toast(a ? T('Obrazovka uložena', 'Screen saved') : T('Přidáno do playlistu', 'Added to the playlist'));
      render(true);
    },
  });
}
function syncCells(form) {
  $$('.cell-edit', form).forEach(fs => {
    const i = fs.dataset.cell, kind = fs.querySelector(`[name="kind${i}"]:checked`).value;
    $$('[data-show]', fs).forEach(x => { x.hidden = x.dataset.show !== kind; });
    const w = WIDGETS().find(x => x[0] === fs.querySelector(`[name="wtype${i}"]`).value) || [];
    const param = $('[data-wparam]', fs), input = fs.querySelector(`[name="wparam${i}"]`);
    param.hidden = !w[2];
    input.placeholder = widgetHint(w[0], w[2]);
    fs.querySelector(`[name="url${i}"]`).required = kind === 'web';
  });
}

// Where a page starts: the item stays frozen on the TV, a picture of the screen shows it, the wheel or the buttons
// scroll the real page (logins and all), and the position is saved.
async function scrollPicker(a) {
  const multi = a.kind === 'multi', cells = multi ? multiCfg(a).cells : [];
  const target = a.kind === 'grafana-tag' ? (dashboardsOf(a.id)[0] || {}).id : a.id;
  if (!target) return fail(new Error(T('Kolekce zatím nemá žádný dashboard.', 'The collection has no dashboard yet.')));
  const st = { cell: 0, y: 0, max: 0, pending: 0, busy: false, alive: true, timer: null };
  const d = modal({
    title: T('Začátek stránky', 'Where the page starts'), wide: true, submit: T('Uložit tuto pozici', 'Save this position'),
    body: `<div class="form"><p class="muted">${T('Položka je teď zamrazená na televizi. Posuňte ji kolečkem myši nad obrázkem nebo tlačítky a uložte místo, od kterého se má zobrazovat.', 'The item is frozen on the TV now. Scroll it with the mouse wheel over the picture or with the buttons, then save where it should start.')}</p>
      ${multi ? `<div class="seg" role="radiogroup">${cells.map((c, i) => `<label><input type="radio" name="pcell" value="${i}" ${i ? '' : 'checked'} ${isWidget(c.source) ? 'disabled' : ''}><span>${layoutSvg(multiCfg(a).layout, i)}${T('Pole', 'Cell')} ${i + 1}</span></label>`).join('')}</div>` : ''}
      <div class="shot picker" id="pickShot" tabindex="0" aria-label="${T('Obrazovka zařízení', 'Device screen')}"><span>${T('Zobrazuji položku na televizi…', 'Showing the item on the TV…')}</span></div>
      <div class="picker-bar"><div class="action-group">
        <button type="button" class="btn sm" data-dy="top" title="${T('Na začátek', 'To the top')}">${icon('top')}</button>
        <button type="button" class="btn sm" data-dy="-page" title="${T('O obrazovku nahoru', 'One screen up')}">${icon('up')}${icon('up')}</button>
        <button type="button" class="btn sm" data-dy="-80" title="${T('Kousek nahoru', 'A little up')}">${icon('up')}</button>
        <button type="button" class="btn sm" data-dy="80" title="${T('Kousek dolů', 'A little down')}">${icon('down')}</button>
        <button type="button" class="btn sm" data-dy="page" title="${T('O obrazovku dolů', 'One screen down')}">${icon('down')}${icon('down')}</button></div>
        <span class="muted" id="pickPos" aria-live="polite"></span></div></div>`,
    onOpen: form => {
      const box = $('#pickShot', form), pos = $('#pickPos', form);
      const show = () => { pos.textContent = st.max ? T(`Posun ${st.y} px z ${st.max} px`, `Scrolled ${st.y} px of ${st.max} px`) : T(`Posun ${st.y} px`, `Scrolled ${st.y} px`); };
      const picture = async () => {
        try {
          const url = await window.caracalScreenshot();
          if (!st.alive) return;
          box.innerHTML = `<img src="${url}" alt="${T('Obrazovka zařízení', 'Device screen')}">`;
        } catch (e) { box.innerHTML = `<span>${esc(e.message)}</span>`; }
      };
      const position = async () => {
        const s = await api('/api/v2/player/status').catch(() => ({}));
        if (s.scroll && Number(s.scroll.cell) === st.cell) { st.y = s.scroll.y; st.max = s.scroll.max; show(); }
      };
      // scroll steps queue up while the player and the picture catch up
      const send = async (body) => {
        if (st.busy) { st.next = body; return; }
        st.busy = true;
        try {
          await api('/api/v6/player/control', { json: { cell: st.cell, ...body } });
          await new Promise(r => setTimeout(r, 1300));
          await position();
          await picture();
        } catch (e) { fail(e); }
        st.busy = false;
        if (st.next) { const n = st.next; st.next = null; send(n); }
      };
      const page = () => Math.round((multi ? 0.45 : 0.85) * 1080);
      $$('[data-dy]', form).forEach(b => {
        b.onclick = () => {
          const v = b.dataset.dy;
          if (v === 'top') return send({ action: 'scroll_to', y: 0 });
          send({ action: 'scroll', dy: v === 'page' ? page() : v === '-page' ? -page() : Number(v) });
        };
      });
      box.addEventListener('wheel', e => {
        e.preventDefault();
        st.pending += e.deltaY;
        clearTimeout(st.timer);
        st.timer = setTimeout(() => { const dy = Math.round(st.pending); st.pending = 0; if (dy) send({ action: 'scroll', dy }); }, 250);
      }, { passive: false });
      box.addEventListener('keydown', e => {
        const k = { ArrowDown: 80, ArrowUp: -80, PageDown: page(), PageUp: -page() }[e.key];
        if (k) { e.preventDefault(); send({ action: 'scroll', dy: k }); }
        if (e.key === 'Home') { e.preventDefault(); send({ action: 'scroll_to', y: 0 }); }
      });
      $$('[name="pcell"]', form).forEach(r => { r.onchange = () => { st.cell = Number(r.value); send({ action: 'scroll', dy: 0 }); }; });
      (async () => {
        await api('/api/v6/player/control', { json: { action: 'freeze', item_id: target } });
        // the player loads the item (sign-in, saved position) before the first picture
        const until = Date.now() + 45000;
        while (st.alive && Date.now() < until) {
          const s = await api('/api/v2/player/status').catch(() => ({}));
          if (String(s.current_id) === String(target)) break;
          await new Promise(r => setTimeout(r, 1000));
        }
        await new Promise(r => setTimeout(r, 2500));
        if (st.alive) send({ action: 'scroll', dy: 0 });
      })();
    },
    onSubmit: async () => {
      const r = await api(`/api/assets/${a.id}/scroll`, { method: 'PUT', json: { x: 0, y: st.y, cell: st.cell } });
      toast(r.y ? T(`Stránka začne ${r.y} px od začátku`, `The page starts ${r.y} px down`) : T('Stránka začne od začátku', 'The page starts at the top'));
    },
  });
  d.addEventListener('close', () => { st.alive = false; api('/api/v6/player/control', { json: { action: 'unfreeze' } }).catch(() => {}); render(true); }, { once: true });
}
Object.assign(ACT, {
  addMulti() { multiDialog(); },
  pickScroll(b) { const a = S.assets.find(x => String(x.id) === b.dataset.id); if (a) scrollPicker(a); },
});

// A camera: one or more streams (RTSP, HTTP) shown as a grid; ONVIF cameras can be found and asked for their streams.
const streamRow = (s = {}) => `<div class="stream-row" data-stream>
  <input data-f="name" placeholder="${T('Název (nepovinný)', 'Name (optional)')}" value="${esc(s.name || '')}">
  <input data-f="url" placeholder="rtsp://192.168.1.20:554/stream1" value="${esc(s.url || '')}" required spellcheck="false">
  <input data-f="username" placeholder="${T('Uživatel', 'User')}" value="${esc(s.username || '')}" autocomplete="off">
  <input data-f="password" type="password" placeholder="${s.has_password ? T('beze změny', 'unchanged') : T('Heslo', 'Password')}" autocomplete="new-password">
  <button type="button" class="icon-btn" data-preview-row title="${T('Náhled', 'Preview')}">${icon('eye')}</button>
  <button type="button" class="icon-btn danger" data-del-stream title="${T('Odebrat', 'Remove')}">${icon('x')}</button></div>`;
async function cameraDialog(a = null) {
  const c = a ? await api('/api/assets/camera/' + a.id) : { streams: [{}], layout: 'auto' };
  modal({
    title: a ? T('Upravit kameru', 'Edit camera') : T('Přidat kameru', 'Add a camera'), wide: true, submit: a ? T('Uložit', 'Save') : T('Přidat', 'Add'),
    body: `<div class="form"><p class="muted">${T('Video z IP kamer a záznamníků (RTSP) nebo z adresy HTTP (MJPEG, HLS). Víc streamů se zobrazí jako mřížka. Hesla se ukládají šifrovaně.', 'Video from IP cameras and recorders (RTSP) or an HTTP address (MJPEG, HLS). Several streams are shown as a grid. Passwords are stored encrypted.')}</p>
      <div class="row2"><label>${T('Název', 'Name')}<input name="name" required value="${esc(a ? a.name : '')}" placeholder="${T('např. Vstup a parkoviště', 'e.g. Entrance and parking')}"></label>
      <label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="5" value="${a ? a.duration : 30}" required></label></div>
      <div class="row2"><label>${T('Rozložení', 'Layout')}<select name="layout">${[['auto', T('Automaticky', 'Automatic')], ['2', T('Dvě vedle sebe', 'Two side by side')], ['2x2', '2 × 2'], ['3x3', '3 × 3']].map(([v, l]) => `<option value="${v}" ${c.layout === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="check"><input type="checkbox" class="switch" name="audio" ${c.audio ? 'checked' : ''}>${T('Zvuk prvního streamu', 'Sound of the first stream')}</label></div>
      ${validityFields(a || {})}
      <h3>${T('Streamy', 'Streams')}</h3><div id="streamRows">${c.streams.map(streamRow).join('')}</div>
      <div class="form-actions start"><button type="button" class="btn sm" data-add-stream>${icon('plus')}${T('Přidat stream', 'Add a stream')}</button></div>
      <details class="onvif"><summary>${T('Najít kameru přes ONVIF', 'Find a camera with ONVIF')}</summary>
        <p class="muted">${T('Node se zeptá kamery na adresy jejích streamů. Kameru zadejte adresou, nebo ji vyhledejte v síti.', 'The node asks the camera for the addresses of its streams. Enter the camera address, or search the network.')}</p>
        <div class="form-actions start"><button type="button" class="btn sm" data-discover>${icon('search')}${T('Hledat kamery v síti', 'Search the network')}</button></div><div id="camFound"></div>
        <div class="row2"><label>${T('Adresa kamery', 'Camera address')}<input data-onvif="host" placeholder="192.168.1.20"></label><label>Port<input data-onvif="port" type="number" value="80"></label></div>
        <div class="row2"><label>${T('Uživatel', 'User')}<input data-onvif="username" autocomplete="off"></label><label>${T('Heslo', 'Password')}<input data-onvif="password" type="password" autocomplete="new-password"></label></div>
        <input type="hidden" data-onvif="xaddr">
        <div class="form-actions start"><button type="button" class="btn sm primary" data-onvif-load>${icon('camera')}${T('Načíst streamy', 'Load the streams')}</button></div><div id="camStreams"></div></details></div>`,
    onOpen: form => {
      const rowsBox = $('#streamRows', form), ov = k => $(`[data-onvif="${k}"]`, form);
      // a picture of a stream: what is in the row, or the stored stream of this camera when its password is left empty
      const preview = async (payload, box) => {
        box.innerHTML = `<div class="note">${T('Node se připojuje ke kameře…', 'Connecting to the camera…')}</div>`;
        try {
          const r = await api('/api/cameras/preview', { method: 'POST', json: payload });
          box.innerHTML = `<img class="cam-preview" alt="" src="data:${esc(r.type)};base64,${r.image}">`;
        } catch (err) { box.innerHTML = `<div class="note bad">${esc(err.message)}</div>`; }
      };
      form.addEventListener('click', async e => {
        if (e.target.closest('[data-add-stream]')) rowsBox.insertAdjacentHTML('beforeend', streamRow());
        const pr = e.target.closest('[data-preview-row]');
        if (pr) {
          const row = pr.closest('[data-stream]'), f = k => $(`[data-f=${k}]`, row).value.trim();
          const index = $$('[data-stream]', form).indexOf(row);
          let box = row.nextElementSibling;
          if (!box || !box.classList.contains('cam-preview-box')) { row.insertAdjacentHTML('afterend', '<div class="cam-preview-box"></div>'); box = row.nextElementSibling; }
          preview(a && !f('password') && !f('username') ? { id: a.id, index } : { url: f('url'), username: f('username'), password: $('[data-f=password]', row).value }, box);
        }
        const del = e.target.closest('[data-del-stream]');
        if (del && $$('[data-stream]', form).length > 1) del.closest('[data-stream]').remove();
        const disc = e.target.closest('[data-discover]');
        if (disc) {
          disc.classList.add('busy');
          try {
            const r = await api('/api/cameras/discover', { method: 'POST' });
            $('#camFound', form).innerHTML = r.cameras.length ? `<div class="cam-list">${r.cameras.map(x => `<button type="button" class="btn sm" data-pick-cam="${esc(x.address)}" data-xaddr="${esc(x.xaddr)}">${icon('camera')}${esc(x.name || x.hardware || x.address)} <small class="muted">${esc(x.address)}${x.kind === 'recorder' ? ' · ' + T('záznamník (NVR)', 'recorder (NVR)') : ''}</small></button>`).join('')}</div>`
              : `<div class="note">${T('V síti se žádná kamera ONVIF neozvala.', 'No ONVIF camera answered in the network.')}</div>`;
          } catch (err) { $('#camFound', form).innerHTML = `<div class="note bad">${esc(err.message)}</div>`; } finally { disc.classList.remove('busy'); }
        }
        const pick = e.target.closest('[data-pick-cam]');
        if (pick) { ov('host').value = pick.dataset.pickCam; ov('xaddr').value = pick.dataset.xaddr; ov('username').focus(); }
        const load = e.target.closest('[data-onvif-load]');
        if (load) {
          load.classList.add('busy');
          try {
            const r = await api('/api/cameras/onvif', { method: 'POST', json: { host: ov('host').value.trim(), port: Number(ov('port').value) || 80, username: ov('username').value, password: ov('password').value, xaddr: ov('xaddr').value } });
            const channels = new Set(r.streams.map(x => x.source).filter(Boolean));
            $('#camStreams', form).innerHTML = `${channels.size > 1 ? `<div class="note">${T(`Záznamník: ${channels.size} kanálů, ${r.streams.length} streamů.`, `Recorder: ${channels.size} channels, ${r.streams.length} streams.`)} <button type="button" class="btn sm" data-use-mains>${icon('plus')}${T('Přidat hlavní stream každého kanálu', 'Add the main stream of every channel')}</button></div>` : ''}
              <div class="stream-list">${r.streams.map((x, i) => `<div class="stream-pick"><div><b>${esc(x.name || x.url)}</b><small class="muted">${esc(x.url)}</small></div>
              <button type="button" class="btn sm ghost" data-preview-stream="${i}">${icon('eye')}${T('Náhled', 'Preview')}</button><button type="button" class="btn sm" data-use-stream="${i}">${icon('plus')}${T('Přidat', 'Add')}</button></div>`).join('')}</div><div class="cam-preview-box" id="camFoundPreview"></div>`;
            const use = i => {
              const x = r.streams[i], empty = $$('[data-stream]', form).find(row => !$('[data-f=url]', row).value);
              if ($$('[data-stream]', form).some(row => $('[data-f=url]', row).value === x.url)) return;
              if (!empty && $$('[data-stream]', form).length >= 9) return toast(T('Jedna kamera má nejvýš 9 streamů.', 'A camera has at most 9 streams.'), 'err');
              const html = streamRow({ name: x.name, url: x.url, username: ov('username').value });
              if (empty) empty.outerHTML = html; else rowsBox.insertAdjacentHTML('beforeend', html);
              const last = $$('[data-stream]', form).find(row => $('[data-f=url]', row).value === x.url);
              if (last) $('[data-f=password]', last).value = ov('password').value;
              if (!form.name.value) form.name.value = x.name || ov('host').value;
              const b = $(`[data-use-stream="${i}"]`, form);
              if (b) b.disabled = true;
            };
            $$('[data-use-stream]', form).forEach(b => { b.onclick = () => use(Number(b.dataset.useStream)); });
            $$('[data-preview-stream]', form).forEach(b => { b.onclick = () => { const x = r.streams[Number(b.dataset.previewStream)]; preview({ url: x.url, username: ov('username').value, password: ov('password').value }, $('#camFoundPreview', form)); }; });
            const mains = $('[data-use-mains]', form);
            if (mains) mains.onclick = () => { const seen = new Set(); r.streams.forEach((x, i) => { if (x.source && !seen.has(x.source)) { seen.add(x.source); use(i); } }); };
          } catch (err) { $('#camStreams', form).innerHTML = `<div class="note bad">${esc(err.message)}</div>`; } finally { load.classList.remove('busy'); }
        }
      });
    },
    onSubmit: async f => {
      const streams = $$('#streamRows [data-stream]').map(row => Object.fromEntries($$('[data-f]', row).map(i => [i.dataset.f, i.value.trim()])));
      const body = { name: f.get('name').trim(), duration: Number(f.get('duration')), layout: f.get('layout'), audio: f.get('audio') === 'on', streams, ...validityBody(f) };
      await api(a ? '/api/assets/camera/' + a.id : '/api/assets/camera', { method: a ? 'PUT' : 'POST', json: body });
      toast(a ? T('Kamera uložena', 'Camera saved') : T('Kamera přidána', 'Camera added'));
      render(true);
    },
  });
}
ACT.addCamera = () => cameraDialog();

// Cameras from Elenvar: the code is pasted once, then the cameras are picked with their pictures.
ACT.addElenvar = async () => {
  const st = await api('/api/elenvar');
  if (!st.connected) return elenvarConnect();
  let list;
  try { list = await api('/api/elenvar/cameras'); } catch (e) { toast(e.message, 'err'); return elenvarConnect(); }
  const groups = {};
  list.cameras.forEach(c => { (groups[c.recorder] = groups[c.recorder] || []).push(c); });
  modal({
    title: T('Kamery z Elenvaru', 'Cameras from Elenvar'), wide: true, submit: T('Přidat', 'Add'),
    body: `<div class="form"><div class="setting"><span><b>${esc(list.display)}</b><small>${esc(st.url)}</small></span><button type="button" class="btn sm" id="elvChange">${T('Změnit připojení', 'Change the connection')}</button></div>
      ${Object.entries(groups).map(([r, cams]) => `<h3>${esc(r)}</h3><div class="elv-grid">${cams.map(c => `<label class="elv-cam"><input type="checkbox" name="cam" value="${c.id}" data-name="${esc(c.name)}"><img loading="lazy" alt="" src="/api/elenvar/cameras/${c.id}/snapshot">
        <span>${esc(c.name)}${c.state === 'online' ? '' : ` <i class="tag bad">${T('nedostupná', 'unavailable')}</i>`}</span></label>`).join('')}</div>`).join('') || `<div class="note">${T('Elenvar této obrazovce žádnou kameru nepovolil.', 'Elenvar allows this display no camera.')}</div>`}
      <div class="row2"><label>${T('Na obrazovce', 'On the screen')}<select name="mode">${opts([['grid', 'Všechny najednou v mřížce', 'All at once in a grid'], ['single', 'Každá zvlášť, jedna po druhé', 'Each on its own, one after another']], 'grid')}</select></label>
        <label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="5" value="30" required></label></div>
      <label>${T('Název (nepovinný)', 'Name (optional)')}<input name="name" maxlength="200" placeholder="${T('podle kamer', 'after the cameras')}"></label></div>`,
    onOpen: form => {
      $('#elvChange', form).onclick = () => elenvarConnect(st);
      $$('.elv-cam img', form).forEach(i => { i.onerror = () => { i.onerror = null; i.classList.add('none'); i.src = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'; }; });
    },
    onSubmit: async (f, form) => {
      const picked = $$('[name=cam]:checked', form).map(x => ({ id: Number(x.value), name: x.dataset.name })), duration = Number(f.get('duration')), name = f.get('name').trim();
      if (!picked.length) throw new Error(T('Vyberte aspoň jednu kameru.', 'Choose at least one camera.'));
      const grid = f.get('mode') === 'grid';
      if (grid && picked.length > 9) throw new Error(T('V mřížce může být nejvýš 9 kamer.', 'A grid can have at most 9 cameras.'));
      const items = grid ? [picked] : picked.map(p => [p]);
      for (const cams of items) {
        // one camera fills the screen: its main stream; several of them: the smaller ones, so the board keeps up
        await api('/api/assets/camera', { json: { name: (grid || picked.length === 1 ? name : name && `${name} · ${cams[0].name}`) || cams.map(c => c.name).join(', ').slice(0, 200), duration, layout: 'auto',
          streams: cams.map(c => ({ elenvar: c.id, name: c.name, quality: cams.length === 1 ? 'main' : 'sub' })) } });
      }
      toast(T(`Přidáno do playlistu: ${items.length}`, `Added to the playlist: ${items.length}`));
      render(true);
    },
  });
};
function elenvarConnect(st = null) {
  modal({
    title: T('Připojit Elenvar', 'Connect Elenvar'), submit: T('Připojit', 'Connect'),
    body: `<div class="form"><p class="muted">${T('V Elenvaru otevřete <b>Obrazovky → Přidat obrazovku</b>, vyberte kamery a zkopírujte připojovací kód. Hesla k záznamníkům do CARACAL nejdou.', 'In Elenvar open <b>Displays → Add display</b>, choose the cameras and copy the connection code. The passwords of the recorders do not come to CARACAL.')}</p>
      <label>${T('Připojovací kód', 'Connection code')}<textarea name="code" rows="4" required spellcheck="false" placeholder="elenvar1.…"></textarea></label>
      <label class="check" id="elvInsecure" hidden><input type="checkbox" name="insecure">${T('Certifikát Elenvaru nejde ověřit. Přesto se připojit (jen ve vlastní síti)', 'The certificate of Elenvar cannot be verified. Connect anyway (only in your own network)')}</label>
      ${st ? `<button type="button" class="btn sm danger" id="elvOff">${T('Odpojit Elenvar', 'Disconnect Elenvar')}</button>` : ''}</div>`,
    onOpen: form => { const off = $('#elvOff', form); if (off) off.onclick = async () => { await api('/api/elenvar', { method: 'DELETE' }); closeModal(); toast(T('Elenvar odpojen, přidané kamery v playlistu zůstaly', 'Elenvar disconnected, the cameras in the playlist stay')); }; },
    onSubmit: async (f, form) => {
      try { await api('/api/elenvar', { method: 'PUT', json: { code: f.get('code'), insecure: f.get('insecure') === 'on' } }); } catch (e) {
        if (e.message !== 'elenvar_certificate') throw e;
        $('#elvInsecure', form).hidden = false;
        throw new Error(T('Certifikát Elenvaru nejde ověřit. Bývá to u jeho vlastního certifikátu v místní síti.', 'The certificate of Elenvar cannot be verified. That is usual with its own certificate in a local network.'));
      }
      toast(T('Elenvar připojen', 'Elenvar connected'));
      await ACT.addElenvar();
      return false;
    },
  });
}

function grafanaDialog(a = null) {
  const c = a ? grafanaCfg(a) : { kiosk: true };
  modal({
    title: a ? T('Upravit kolekci Grafany', 'Edit Grafana collection') : T('Grafana podle tagu', 'Grafana by tag'),
    body: `<div class="form"><p class="muted">${T('CARACAL se zeptá Grafany (účtem Guest) na všechny dashboardy s tagem a přehraje je jeden po druhém. Nové dashboardy s tagem přibudou samy.', 'CARACAL asks Grafana (as the Guest account) for every dashboard with the tag and plays them one after another. New dashboards with the tag are added on their own.')}</p>
      <label>${T('Název kolekce', 'Collection name')}<input name="name" required value="${esc(a ? a.name : '')}" placeholder="${T('např. Dashboardy NOC', 'e.g. NOC dashboards')}"></label>
      <div class="row2"><label>${T('Adresa Grafany', 'Grafana address')}<input name="grafana_url" type="url" required value="${esc(c.grafana_url || '')}" placeholder="https://grafana.example"></label>
      <label>${T('Tag dashboardů', 'Dashboard tag')}<input name="tag" required value="${esc(c.tag || '')}" placeholder="caracal-tv"></label></div>
      <div class="row2"><label>${T('Doba jednoho dashboardu (s)', 'Time per dashboard (s)')}<input name="duration" type="number" min="5" value="${a ? a.duration : 60}" required></label>${scaleField(a ? a.scale : 1)}</div>
      ${darkField(a ? a.dark || '' : '', true)}
      ${validityFields(a || {})}
      <label class="check"><input type="checkbox" class="switch" name="kiosk" ${c.kiosk !== false ? 'checked' : ''}>${T('Kiosk režim Grafany (bez menu a lišt)', 'Grafana kiosk mode (no menus and bars)')}</label>
      <div class="form-actions start"><button type="button" class="btn sm" data-do="testTag">${icon('check')}${T('Vyzkoušet tag', 'Try the tag')}</button></div><div class="result-box" id="tagResult"></div></div>`,
    submit: a ? T('Uložit', 'Save') : T('Přidat', 'Add'),
    onSubmit: async f => {
      const scale = parseScale(f.get('scale'));
      if (a) {
        const r = await api('/api/grafana-collections/' + a.id, { method: 'PUT', json: { name: f.get('name').trim(), grafana_url: f.get('grafana_url').trim(), tag: f.get('tag').trim(), duration: Number(f.get('duration')), scale, kiosk: f.get('kiosk') === 'on' } });
        await api(`/api/v7/assets/${a.id}/scale`, { method: 'PUT', json: { scale } });
        if ((f.get('dark') || '') !== (a.dark || '')) await saveDark(a.id, f);
        await saveValidity(a.id, f);
        toast(T(`Kolekce uložena · ${r.dashboards} dashboardů`, `Collection saved · ${r.dashboards} dashboards`));
      } else {
        const fd = new FormData();
        for (const k of ['name', 'grafana_url', 'tag', 'duration']) fd.set(k, String(f.get(k)).trim());
        fd.set('scale', String(scale));
        if (f.get('kiosk') === 'on') fd.set('kiosk', 'on');
        const r = await api('/api/assets/grafana-tag', { form: fd });
        if (f.get('dark') && r.id) await saveDark(r.id, f);
        if (r.id && (f.get('valid_from') || f.get('valid_until'))) await saveValidity(r.id, f);
        toast(T(`Kolekce přidána · ${r.dashboards} dashboardů`, `Collection added · ${r.dashboards} dashboards`));
      }
      render(true);
    },
  });
}
ACT.testTag = async b => {
  const form = b.closest('form'), box = $('#tagResult');
  const fd = new FormData();
  fd.set('grafana_url', form.grafana_url.value.trim());
  fd.set('tag', form.tag.value.trim());
  b.classList.add('busy');
  try {
    const r = await api('/api/grafana/discover', { form: fd });
    box.innerHTML = `<div class="note ok"><div><b>${T('Nalezeno', 'Found')}: ${r.count}</b><br>${r.dashboards.map(x => esc(x.title)).join(' · ') || T('Žádný dashboard s tímto tagem.', 'No dashboard with this tag.')}</div></div>`;
  } catch (e) { box.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }
  finally { b.classList.remove('busy'); }
};

// ------------------------------------------------------------------ website logins

VIEWS.logins = async root => {
  setTitle(T('Přihlášení webů', 'Website logins'));
  const [profiles, assets] = await Promise.all([api('/api/profiles'), api('/api/assets')]);
  S.profiles = profiles; S.assets = assets;
  const used = id => assets.filter(a => String(a.auth_profile_id) === String(id)).length;
  root.innerHTML = `<section class="card flush"><div class="toolbar"><h2 class="grow">${T('Přihlašovací profily', 'Login profiles')} <span class="badge">${profiles.length}</span></h2>
      <button class="btn primary" data-do="addProfile">${icon('plus')}<span>${T('Nový profil', 'New profile')}</span></button></div>
    <p class="card-intro" style="padding-top:12px">${T('Weby, které chtějí jméno a heslo: CARACAL se přihlásí sám. Údaje jsou uložené šifrovaně jen v tomto zařízení; profil pak přiřadíte položce playlistu.', 'Websites that ask for a user name and password: CARACAL logs in on its own. The credentials are stored encrypted on this device only; assign the profile to a playlist item.')}</p>
    <ul class="list">${profiles.map(p => {
      const http = p.auth_type === 'http', n = used(p.id);
      return `<li class="row"><span class="row-icon accent">${icon('lock')}</span><div class="row-main"><b>${esc(p.name)}</b>
        <small>${esc(http ? p.target_url : `${p.login_url} → ${p.target_url}`)}</small>
        <div class="row-tags"><span class="tag ok">${icon('shield')}${T('Šifrováno', 'Encrypted')}</span><span class="tag info">${http ? T('HTTP přihlášení', 'HTTP log-in') : T('Formulář na stránce', 'Log-in form')}</span>
          <span class="tag">${n ? T(`${n} v playlistu`, `${n} in the playlist`) : T('nepoužito', 'not used')}</span></div></div>
        <div class="row-actions"><button class="icon-btn" data-do="editProfile" data-id="${p.id}" title="${T('Upravit', 'Edit')}">${icon('edit')}</button><button class="icon-btn danger" data-do="deleteProfile" data-id="${p.id}" title="${T('Smazat', 'Delete')}">${icon('trash')}</button></div></li>`;
    }).join('') || `<li>${emptyState('lock', T('Zatím žádný profil', 'No profile yet'), T('Vytvořte profil pro Zabbix, Grafanu nebo jiný web, který vyžaduje přihlášení.', 'Create a profile for Zabbix, Grafana or another website that needs a log-in.'), `<button class="btn primary" data-do="addProfile">${icon('plus')}${T('Nový profil', 'New profile')}</button>`)}</li>`}</ul></section>`;
};
function profileDialog(p = null) {
  const keep = T('Prázdné = beze změny', 'Empty = unchanged'), type = p ? p.auth_type || 'form' : 'form';
  modal({
    title: p ? T('Upravit profil', 'Edit profile') : T('Nový přihlašovací profil', 'New login profile'), wide: true,
    body: `<div class="form">
      <label>${T('Typ přihlášení', 'Login type')}<select name="auth_type">${opts([['form', 'Přihlašovací formulář na stránce', 'Log-in form on the page'], ['http', 'HTTP přihlášení (vyskakovací okno prohlížeče)', 'HTTP log-in (the browser pop-up)']], type)}</select></label>
      <div class="note" data-http>${T('Pro weby, kde prohlížeč sám ukáže okno se jménem a heslem (HTTP Basic/Digest). Přihlášení platí jen pro server z cílové adresy.', 'For websites where the browser itself asks for a user name and password (HTTP Basic/Digest). The log-in is used only for the server of the target address.')}</div>
      <label>${T('Název', 'Name')}<input name="name" value="${esc(p ? p.name : '')}" required></label>
      <div class="row2"><label data-form>${T('Adresa přihlašovací stránky', 'Log-in page address')}<input name="login_url" type="url" value="${esc(p ? p.login_url : '')}" data-req></label>
      <label>${T('Cílová adresa', 'Target address')}<input name="target_url" type="url" value="${esc(p ? p.target_url : '')}" required placeholder="https://"></label></div>
      <div class="row2"><label>${T('Uživatel', 'User')}<input name="username" autocomplete="off" ${p ? `placeholder="${keep}"` : 'required'}></label>
      <label>${T('Heslo', 'Password')}<input name="password" type="password" autocomplete="new-password" ${p ? `placeholder="${keep}"` : 'required'}></label></div>
      <div class="row3" data-form><label>${T('Selektor uživatele', 'User selector')}<input name="user_selector" value="${esc(p ? p.user_selector : '#name')}" data-req></label>
      <label>${T('Selektor hesla', 'Password selector')}<input name="pass_selector" value="${esc(p ? p.pass_selector : '#password')}" data-req></label>
      <label>${T('Selektor tlačítka', 'Button selector')}<input name="submit_selector" value="${esc(p ? p.submit_selector : '#enter')}" data-req></label></div>
      <small class="muted" data-form>${T('Selektory jsou CSS selektory polí přihlašovacího formuláře, např. #name, input[name="password"].', 'Selectors are CSS selectors of the log-in form fields, e.g. #name, input[name="password"].')}</small></div>`,
    onOpen: form => {
      const sync = () => {
        const http = form.auth_type.value === 'http';
        $$('[data-form]', form).forEach(x => { x.hidden = http; $$('[data-req]', x).forEach(i => { i.required = !http; }); });
        $$('[data-form] [data-req], label[data-form] input', form).forEach(i => { i.required = !http; });
        $$('[data-http]', form).forEach(x => { x.hidden = !http; });
      };
      form.auth_type.onchange = sync;
      sync();
    },
    onSubmit: async f => {
      if (p) {
        await api('/api/profiles/' + p.id, { method: 'PUT', json: Object.fromEntries(f.entries()) });
      } else {
        await api('/api/profiles', { form: f });
      }
      toast(T('Profil uložen', 'Profile saved'));
      render(true);
    },
  });
}
Object.assign(ACT, {
  addProfile() { profileDialog(); },
  editProfile(b) { profileDialog(S.profiles.find(p => String(p.id) === b.dataset.id)); },
  async deleteProfile(b) {
    const p = S.profiles.find(x => String(x.id) === b.dataset.id);
    if (!p || !await confirmBox(T(`Smazat profil <b>${esc(p.name)}</b>? Weby, které ho používají, zůstanou bez automatického přihlášení.`, `Delete the profile <b>${esc(p.name)}</b>? Websites using it stay without automatic log-in.`), { submit: T('Smazat', 'Delete') })) return;
    await api('/api/profiles/' + p.id, { method: 'DELETE' });
    toast(T('Profil smazán', 'Profile deleted'));
    render(true);
  },
});

// ------------------------------------------------------------------ notifications

const LEVELS = [['info', 'Info', 'Info', 'info', 'info'], ['success', 'OK', 'OK', 'ok', 'check'], ['warning', 'Varování', 'Warning', 'warn', 'warn'], ['critical', 'Kritické', 'Critical', 'bad', 'warn']];
const level = l => LEVELS.find(x => x[0] === l) || LEVELS[0];
const POSITIONS = [['top-right', 'Vpravo nahoře', 'Top right'], ['top', 'Nahoře uprostřed', 'Top centre'], ['top-left', 'Vlevo nahoře', 'Top left'], ['bottom-right', 'Vpravo dole', 'Bottom right'], ['bottom', 'Dole uprostřed', 'Bottom centre'], ['bottom-left', 'Vlevo dole', 'Bottom left'], ['center', 'Uprostřed', 'Centre']];
const CAST_NTF = [['critical', 'Jen kritická', 'Critical only'], ['none', 'Žádná', 'None'], ['all', 'Všechna', 'All']];
const SOUNDS = [['off', 'Jen když si o zvuk řekne oznámení', 'Only when a notification asks'], ['critical', 'Jen kritická', 'Critical only'], ['warning', 'Varování a kritická', 'Warning and critical'], ['all', 'Všechna oznámení', 'All notifications']];
const STATES = { 1: ['Zobrazeno', 'Shown'], 2: ['Zahozeno / vypršelo', 'Dropped / expired'], 3: ['Odebráno', 'Removed'] };
const endpoint = () => location.origin + '/api/notify/v1';

function noteRow(n, extra = '', actions = '') {
  const [, cs, en, cls, ic] = level(n.level);
  return `<li class="row"><span class="row-icon ${cls}">${icon(ic)}</span><div class="row-main"><b>${esc(n.title || n.message)}</b>${n.title && n.message ? `<span class="msg">${esc(n.message)}</span>` : ''}
    <div class="row-tags"><span class="tag ${cls === 'warn' ? 'warn' : cls === 'bad' ? 'bad' : cls === 'ok' ? 'ok' : 'info'}">${T(cs, en)}</span>${n.source ? `<span class="tag">${esc(n.source)}</span>` : ''}<span class="tag">${n.duration} s</span><span class="tag">${when(n.created)}</span>${extra}</div></div>
    <div class="row-actions">${actions}</div></li>`;
}
function examples(token) {
  const t = token || '<TOKEN>', u = endpoint();
  return codeBlock(`curl -X POST ${u} \\\n  -H "Authorization: Bearer ${t}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"title":"${T('Záloha dokončena', 'Backup finished')}","message":"Server DB01, 42 GB","level":"success"}'`)
    + codeBlock(`curl -H "Authorization: Bearer ${t}" -H "Title: Deploy" -H "X-Level: warning" \\\n  -d "${T('Nasazení verze 2.4 začíná', 'Deploying version 2.4')}" ${u}`)
    + codeBlock(`Invoke-RestMethod -Method Post -Uri "${u}" -Headers @{Authorization="Bearer ${t}"} \`\n  -ContentType "application/json; charset=utf-8" \`\n  -Body (@{title="${T('Tisk', 'Printer')}"; message="${T('Došel toner', 'Out of toner')}"; level="warning"} | ConvertTo-Json)`);
}
async function notifyCounts() {
  const [q, tokens, watchers] = await Promise.all([api('/api/notify/queue'), api('/api/notify/tokens').catch(() => []), api('/api/notify/watchers').catch(() => [])]);
  S.queueWaiting = q.waiting.length + (q.current ? 1 : 0);
  updateNav();
  return { q, tokens, watchers };
}

VIEWS.notify = async (root, changed) => {
  setTitle(T('Oznámení', 'Notifications'));
  const { q, tokens, watchers } = await notifyCounts();
  const counts = { queue: S.queueWaiting, apps: tokens.length, watchers: watchers.length };
  const tabs = `<nav class="tabs">${NOTIFY_TABS.map(([k, cs, en]) => `<a href="#/notify/${k}" class="${k === S.tab ? 'active' : ''}">${T(cs, en)}${counts[k] ? `<span class="count">${counts[k]}</span>` : ''}</a>`).join('')}</nav>`;
  if (S.tab === 'queue') return queueTab(root, tabs, q, changed);
  root.innerHTML = tabs + '<div id="ntfBody" class="grid"></div>';
  const body = $('#ntfBody');
  if (S.tab === 'look') return lookTab(body);
  if (S.tab === 'settings') return settingsTab(body);
  if (S.tab === 'apps') return appsTab(body, tokens);
  if (S.tab === 'watchers') return watchersTab(body, watchers);
  if (S.tab === 'audit') return auditTab(body);
};

function queueHtml(q) {
  const left = q.current ? Math.max(0, Math.ceil(q.current.shown_at + q.current.duration - q.now)) : 0;
  return `<section class="card flush"><div class="toolbar"><h2 class="grow">${T('Na obrazovce a ve frontě', 'On screen and waiting')} <span class="badge">${q.waiting.length} ${T('čeká', 'waiting')}</span></h2>
      <button class="btn" data-do="ntfTest">${icon('bell')}<span>${T('Poslat test', 'Send test')}</span></button>
      <button class="btn danger" data-do="ntfClear" ${q.current || q.waiting.length ? '' : 'disabled'}>${icon('x')}<span>${T('Vyprázdnit', 'Clear')}</span></button></div>
    <ul class="list">${q.current ? noteRow(q.current, `<span class="tag accent">${T('Na obrazovce', 'On screen')} · ${left} s</span>`, `<button class="btn sm" data-do="ntfSkip">${icon('next')}${T('Přeskočit', 'Skip')}</button>`) : ''}
      ${q.waiting.map(n => noteRow(n, '', `<button class="icon-btn danger" data-do="ntfRemove" data-id="${n.id}" title="${T('Odebrat', 'Remove')}">${icon('trash')}</button>`)).join('')}
      ${q.current || q.waiting.length ? '' : `<li>${emptyState('bell', T('Nic nečeká', 'Nothing is waiting'), T('Oznámení se zobrazují po jednom, důležitější mají přednost. Vyzkoušejte to tlačítkem Poslat test.', 'Notifications are shown one at a time, more important ones first. Try it with Send test.'))}</li>`}</ul></section>
    <section class="card flush"><div class="toolbar"><h2 class="grow">${T('Poslední oznámení', 'Recent notifications')} <span class="badge">${q.history_count} ${T('v historii', 'in history')}</span></h2>
      <button class="btn danger" data-do="ntfClearHistory" ${q.history_count ? '' : 'disabled'}>${icon('trash')}<span>${T('Smazat historii', 'Clear history')}</span></button></div>
    <ul class="list">${q.history.map(n => noteRow(n, `<span class="tag">${T(...(STATES[n.done] || STATES[1]))}</span>`)).join('') || `<li class="row no-icon"><span class="muted">${T('Zatím žádná.', 'None yet.')}</span></li>`}</ul></section>`;
}
function queueTab(root, tabs, q, changed) {
  if (changed || !$('#ntfQueue')) root.innerHTML = tabs + `<div id="ntfQueue" class="grid"></div>`;
  else root.querySelector('.tabs').outerHTML = tabs;
  $('#ntfQueue').innerHTML = queueHtml(q);
}
setInterval(async () => {
  if (document.hidden || $('#app').hidden || S.view !== 'notify' || S.tab !== 'queue' || dlg().open) return;
  try { const { q } = await notifyCounts(); const el = $('#ntfQueue'); if (el) el.innerHTML = queueHtml(q); } catch (e) { /* next time */ }
}, 2000);

Object.assign(ACT, {
  ntfTest() {
    modal({
      title: T('Testovací oznámení', 'Test notification'),
      body: `<div class="form"><label>${T('Nadpis', 'Title')}<input name="title" value="${esc(T('Test oznámení', 'Test notification'))}"></label>
        <label>${T('Text', 'Message')}<input name="message" value="${esc(T('Takhle vypadá oznámení na obrazovce.', 'This is how a notification looks on the screen.'))}"></label>
        <div class="row2"><label>${T('Úroveň', 'Level')}<select name="level">${opts(LEVELS.map(l => l.slice(0, 3)), 'info')}</select></label>
        <label>${T('Doba zobrazení (s)', 'Display time (s)')}<input name="duration" type="number" min="3" max="120" placeholder="${T('výchozí', 'default')}"></label></div>
        <div class="row3"><label>${T('Zvuk', 'Sound')}<select name="sound">${opts([['', 'Podle nastavení', 'By the settings'], ['1', 'Zahrát', 'Play'], ['0', 'Bez zvuku', 'Silent']], '')}</select></label>
        <label>${T('Přečíst nahlas', 'Read aloud')}<select name="speak">${opts([['', 'Podle nastavení', 'By the settings'], ['1', 'Ano', 'Yes'], ['0', 'Ne', 'No']], '')}</select></label>
        <label>${T('Obrázek', 'Picture')}<select name="image">${opts([['', 'Podle vzhledu', 'As in the look'], ['none', 'Bez obrázku', 'No picture'], ['left', 'Vlevo', 'Left'], ['right', 'Vpravo', 'Right'], ['top', 'Nahoře', 'Top'], ['bottom', 'Dole', 'Bottom'], ['background', 'Jako pozadí', 'As background']], '')}</select></label>
        <label>${T('Velikost obrázku (%)', 'Picture size (%)')}<input name="image_size" type="number" min="10" max="60" step="5" placeholder="${T('podle vzhledu', 'as in the look')}"></label></div></div>`,
      submit: T('Poslat', 'Send'),
      onSubmit: async f => { await api('/api/notify/test', { json: Object.fromEntries(f.entries()) }); toast(T('Oznámení odesláno', 'Notification sent')); if (S.tab === 'queue') render(); },
    });
  },
  async ntfSkip() { await api('/api/notify/skip', { method: 'POST' }); render(); },
  async ntfRemove(b) { await api('/api/notify/queue/' + b.dataset.id, { method: 'DELETE' }); render(); },
  async ntfClear() {
    if (!await confirmBox(T('Odebrat všechna čekající oznámení i to, které je právě na obrazovce?', 'Remove all waiting notifications and the one on the screen?'), { submit: T('Vyprázdnit', 'Clear') })) return;
    const r = await api('/api/notify/clear', { method: 'POST' });
    toast(T('Odebráno: ', 'Removed: ') + r.cleared);
    render();
  },
  async ntfClearHistory() {
    if (!await confirmBox(T('Smazat celou historii oznámení? Čekající oznámení zůstanou.', 'Delete the whole notification history? Waiting notifications stay.'), { submit: T('Smazat', 'Delete') })) return;
    const r = await api('/api/notify/history/clear', { method: 'POST' });
    toast(T('Smazáno záznamů: ', 'Entries deleted: ') + r.deleted);
    render();
  },
});

async function lookTab(body) {
  const [s, picture] = await Promise.all([api('/api/notify/settings'), api('/api/notify/image').catch(() => null)]);
  S.picture = picture && picture.sha256 ? picture : null;
  body.innerHTML = `<section class="card"><div class="card-head"><h2>${icon('image')}${T('Vzhled oznámení', 'Notification look')}</h2>
      <div class="row-actions"><button class="btn" data-do="ntfTest">${icon('bell')}${T('Poslat test', 'Send test')}</button><button class="btn" data-do="lookDefault">${T('Výchozí', 'Default')}</button><button class="btn primary" data-do="lookSave">${T('Uložit vzhled', 'Save look')}</button></div></div>
    <p class="card-intro">${T('Barvy, tvar, průhlednost, obrázek, písmo a animace oznámení na televizi. Náhled odpovídá obrazovce 1920 × 1080 s pozicí a velikostí z nastavení; tlačítkem Skutečná obrazovka ho uvidíte nad tím, co televize právě ukazuje.', 'Colours, shape, transparency, picture, font and animation of the notifications on the TV. The preview matches a 1920 × 1080 screen with the position and size from the settings; Real screen shows it over what the TV shows right now.')}</p>
    <div id="lookEditor"></div></section>`;
  if (!window.NotifyStyle) return;
  const image = S.picture ? '/api/notify/image/file?v=' + S.picture.sha256.slice(0, 12) : '';
  S.editor = NotifyStyle.editor($('#lookEditor'), s.style, {
    t: T, position: s.position, scale: s.scale, image,
    onImage: async file => {
      if (file.size > 5 * 1048576) { toast(T('Obrázek je větší než 5 MB.', 'The picture is larger than 5 MB.'), 'err'); throw new Error('size'); }
      const fd = new FormData(); fd.append('file', file);
      try { S.picture = await api('/api/notify/image', { form: fd }); } catch (e) { fail(e); throw e; }
      toast(T('Obrázek nahrán – uložte vzhled', 'Picture uploaded – save the look'));
      return '/api/notify/image/file?v=' + S.picture.sha256.slice(0, 12);
    },
    onImageRemove: async () => {
      if (!await confirmBox(T('Odebrat obrázek oznámení?', 'Remove the notification picture?'), { submit: T('Odebrat', 'Remove') })) throw new Error('cancel');
      await api('/api/notify/image', { method: 'DELETE' });
      S.picture = null;
    },
    capture: () => window.caracalScreenshot(),
  });
}
Object.assign(ACT, {
  async lookSave() {
    if (!S.editor) return;
    await api('/api/notify/settings', { method: 'PUT', json: { style: S.editor.get() } });
    toast(T('Vzhled uložen – projeví se s dalším oznámením', 'Look saved – the screen uses it with the next notification'));
  },
  lookDefault() { if (S.editor) S.editor.set(NotifyStyle.DEFAULT); },
});

const SPEECH = [['off', 'Žádná', 'None'], ['critical', 'Jen kritická', 'Only critical'], ['warning', 'Varování a kritická', 'Warnings and critical'], ['all', 'Všechna', 'All']];
// the natural voice downloads by itself after saving: the better one, or a lighter one on a slow device
function drawVoice() {
  const el = $('#voiceState'), form = $('#ntfSettings'), v = S.voices;
  if (!el || !form || !v) return;
  if (form.speech.value === 'off' || form.speech_voice.value !== 'natural') { el.innerHTML = ''; return; }
  const mb = n => Math.round((n || 0) / 1048576), hd = v.hd || {}, slow = hd.speed > 1;
  const one = v.languages.find(l => l.lang === form.speech_lang.value) || {}, job = [hd, ...v.languages].find(x => x.state === 'running');
  const failed = !hd.installed && (hd.state === 'error' ? ['hd', hd] : one.state === 'error' ? [one.lang, one] : null);
  el.innerHTML = !v.natural ? `<div class="note warn">${T('Přirozený hlas tahle instalace neumí, čte základní.', 'This installation cannot use the natural voice, the basic one reads.')}</div>`
    : job ? `<div class="note">${job.total && job.done >= job.total ? T('Zkouší se rychlost zařízení', 'Trying how fast the device is') + '…' : `${T('Stahuje se hlas', 'Downloading the voice')}… ${mb(job.done)} / ${mb(job.total)} MB`}</div>`
      : hd.installed ? `<div class="note ok"><div>${icon('check')} ${T('Přirozený hlas je připravený.', 'The natural voice is ready.')}</div></div>`
        : failed ? `<div class="note warn"><div><b>${T('Stažení hlasu se nepovedlo', 'The voice could not be downloaded')}:</b> ${esc(failed[1].error)} <button type="button" class="btn sm" data-do="voiceGet" data-lang-code="${failed[0]}">${T('Zkusit znovu', 'Try again')}</button></div></div>`
          : one.installed ? `<div class="note ok"><div>${icon('check')} ${slow ? T('Přirozený hlas je připravený. Zařízení je na ten nejlepší pomalé, čte úspornější.', 'The natural voice is ready. The device is too slow for the best one, a lighter one reads.') : T('Přirozený hlas je připravený.', 'The natural voice is ready.')}</div></div>`
            : `<div class="note">${T('Hlas (až 145 MB) se stáhne sám po uložení. Do té doby čte základní.', 'The voice (up to 145 MB) downloads by itself after saving. Until then the basic one reads.')}</div>`;
  if (job) { clearTimeout(S.voiceTimer); S.voiceTimer = setTimeout(refreshVoice, 1200); }
}
async function refreshVoice() { if (!$('#voiceState')) return; S.voices = await api('/api/notify/speech').catch(() => S.voices); drawVoice(); }
Object.assign(ACT, {
  async voiceGet(b) { S.voices = await api('/api/notify/speech/voices/' + b.dataset.langCode, { method: 'POST' }); drawVoice(); },
});
async function settingsTab(body) {
  const [s, sounds, voices] = await Promise.all([api('/api/notify/settings'), api('/api/notify/sounds').catch(() => ({})), api('/api/notify/speech').catch(() => null)]);
  S.voices = voices;
  const num = (name, min, max, step = 1) => `<input name="${name}" type="number" min="${min}" max="${max}" step="${step}" value="${esc(s[name])}" required>`;
  body.innerHTML = `<section class="card"><div class="card-head"><h2>${icon('bell')}${T('Nastavení', 'Settings')}</h2></div>
    <form class="form" id="ntfSettings">
      <label class="check"><input type="checkbox" class="switch" name="enabled" ${s.enabled ? 'checked' : ''}>${T('Zobrazovat oznámení na obrazovce', 'Show notifications on the screen')}</label>
      <div class="row3"><label>${T('Pozice', 'Position')}<select name="position">${opts(POSITIONS, s.position)}</select></label>
        <label>${T('Doba zobrazení (s)', 'Display time (s)')}${num('duration', 3, 120)}</label><label>${T('Velikost (%)', 'Size (%)')}${num('scale', 50, 300, 10)}</label></div>
      <div class="row3"><label>${T('Zvuk', 'Sound')}<select name="sound">${opts(SOUNDS, s.sound)}</select></label>
        <label>${T('Hlasitost (%)', 'Volume (%)')}${num('volume', 0, 100, 10)}</label><label>${T('Nejvíc ve frontě', 'At most waiting')}${num('max_queue', 1, 200)}</label></div>
      <div class="row3"><label>${T('Historie: záznamů', 'History: entries')}${num('history_max', 50, 5000, 50)}</label><label>${T('Historie: dní', 'History: days')}${num('history_days', 1, 90)}</label>
        <label>${T('Zvukový výstup (ALSA)', 'Sound output (ALSA)')}<input name="sound_device" value="${esc(s.sound_device || '')}" placeholder="${T('prázdné = výchozí', 'empty = default')}"></label></div>
      <div class="row3"><label>${T('Během promítání (cast) ukazovat', 'During a cast show')}<select name="cast">${opts(CAST_NTF, s.cast || 'critical')}</select></label></div>
      <p class="hint">${T('Kritická oznámení zůstávají nejméně 15 s. Zvuk hraje zařízení přes HDMI nebo zvukový výstup, pro každou úroveň jinou znělkou; hlasitost 0 % obrazovku ztlumí. Plná fronta zahodí nejstarší méně důležité oznámení, oznámení se stejným klíčem (key) se nahrazují.', 'Critical notifications stay at least 15 s. The device plays the sound through HDMI or its audio output, with a different chime per level; volume 0 % mutes the screen. A full queue drops the oldest less important notification; notifications with the same key replace each other.')}</p>
      <fieldset class="zone-box"><legend>${T('Předčítání nahlas', 'Read aloud')}</legend>
        <div class="row3"><label>${T('Která oznámení číst', 'Which notifications to read')}<select name="speech">${opts(SPEECH, s.speech)}</select></label>
          <label>${T('Výchozí jazyk', 'Default language')}<select name="speech_lang">${((voices || {}).languages || []).map(l => `<option value="${l.lang}" ${l.lang === s.speech_lang ? 'selected' : ''}>${esc(l.name)}</option>`).join('')}</select></label>
          <label>${T('Hlas', 'Voice')}<select name="speech_voice">${opts([['natural', 'Přirozený', 'Natural'], ['basic', 'Základní (robotický)', 'Basic (robotic)']], s.speech_voice)}</select></label></div>
        <div id="voiceState"></div>
        <small class="hint">${T('Zařízení přečte po znělce nadpis a text oznámení. Češtinu, slovenštinu, angličtinu, němčinu a polštinu pozná samo; výchozí jazyk použije, když to z textu nejde. Hlas vzniká přímo v zařízení, text se nikam neposílá.', 'After the chime the device reads the title and the text. It recognizes English, Czech, Slovak, German and Polish by itself; the default language is for texts that do not tell. The voice is made on the device, the text is not sent anywhere.')}</small></fieldset>
      <fieldset class="zone-box"><legend>${T('Tichý režim', 'Quiet hours')}</legend>
        <label class="check"><input type="checkbox" class="switch" name="quiet" ${s.quiet_from ? 'checked' : ''}>${T('V noci hrát a číst jen kritická oznámení', 'At night only critical notifications make a sound')}</label>
        <div class="row2" id="quietTimes"><label>${T('Od', 'From')}<input type="time" name="quiet_from" value="${esc(s.quiet_from || '22:00')}"></label><label>${T('Do', 'To')}<input type="time" name="quiet_to" value="${esc(s.quiet_to || '06:00')}"></label></div></fieldset>
      <div class="form-actions"><button class="btn primary">${T('Uložit nastavení', 'Save settings')}</button></div></form></section>
    <section class="card flush"><div class="toolbar"><h2 class="grow">${icon('sound')}${T('Vlastní zvuky', 'Custom sounds')}</h2></div>
      <p class="card-intro" style="padding-top:12px">${T('Pro každou úroveň jde nahrát vlastní MP3 (nejvýš 5 MB); obrazovka přehraje nejvýš 15 s s hlasitostí z nastavení. Bez souboru hraje vygenerovaná znělka.', 'For each level you can upload your own MP3 (at most 5 MB); the screen plays at most 15 s with the volume of the settings. Without a file the generated chime plays.')}</p>
      <ul class="list">${LEVELS.map(([lv, cs, en, cls, ic]) => { const snd = sounds[lv]; return `<li class="row"><span class="row-icon ${cls}">${icon(ic)}</span><div class="row-main"><b>${T(cs, en)}</b>
        <small>${snd ? `${esc(snd.name)} · ${fmtSize(snd.size)}` : T('Výchozí znělka', 'Default chime')}</small>${snd ? `<audio controls preload="none" src="/api/notify/sounds/${lv}/file?v=${esc(snd.sha256.slice(0, 12))}"></audio>` : ''}</div>
        <div class="row-actions"><input type="file" id="snd-${lv}" accept=".mp3,audio/mpeg" hidden data-sound="${lv}"><button class="btn sm" data-do="soundPick" data-lv="${lv}">${icon('upload')}${T('Nahrát MP3', 'Upload MP3')}</button>${snd ? `<button class="btn sm danger" data-do="soundReset" data-lv="${lv}">${T('Výchozí', 'Default')}</button>` : ''}</div></li>`; }).join('')}</ul></section>`;
  $('#ntfSettings').onsubmit = async e => {
    e.preventDefault();
    const f = new FormData(e.target), btn = $('button.primary', e.target);
    btn.classList.add('busy');
    try {
      const body = { enabled: !!f.get('enabled'), position: f.get('position'), sound: f.get('sound'), cast: f.get('cast'), sound_device: f.get('sound_device').trim(),
        speech: f.get('speech'), speech_lang: f.get('speech_lang') || s.speech_lang, speech_voice: f.get('speech_voice'),
        quiet_from: f.get('quiet') ? f.get('quiet_from') : '', quiet_to: f.get('quiet') ? f.get('quiet_to') : '', quiet_tz: Intl.DateTimeFormat().resolvedOptions().timeZone || '' };
      for (const k of ['duration', 'scale', 'volume', 'max_queue', 'history_max', 'history_days']) body[k] = Number(f.get(k));
      await api('/api/notify/settings', { method: 'PUT', json: body });
      toast(T('Nastavení oznámení uloženo', 'Notification settings saved'));
      refreshVoice();
    } catch (err) { fail(err); }
    finally { btn.classList.remove('busy'); }
  };
  const form = $('#ntfSettings'), sync = () => { $('#quietTimes').hidden = !form.quiet.checked; drawVoice(); };
  form.quiet.onchange = form.speech_lang.onchange = form.speech_voice.onchange = form.speech.onchange = sync;
  sync();
  $$('[data-sound]', body).forEach(inp => {
    inp.onchange = async () => {
      const file = inp.files[0];
      if (!file) return;
      if (file.size > 5 * 1048576) return toast(T('Soubor je větší než 5 MB.', 'The file is larger than 5 MB.'), 'err');
      const fd = new FormData(); fd.append('file', file);
      try { await api('/api/notify/sounds/' + inp.dataset.sound, { form: fd }); toast(T('Zvuk nahrán', 'Sound uploaded')); render(true); } catch (e) { fail(e); }
    };
  });
}
Object.assign(ACT, {
  soundPick(b) { $('#snd-' + b.dataset.lv).click(); },
  async soundReset(b) {
    if (!await confirmBox(T('Vrátit výchozí znělku?', 'Restore the default chime?'), { danger: false })) return;
    await api('/api/notify/sounds/' + b.dataset.lv, { method: 'DELETE' });
    toast(T('Výchozí znělka obnovena', 'Default chime restored'));
    render(true);
  },
});

function appsTab(body, tokens) {
  const fresh = S.newToken ? `<section class="card"><div class="card-head"><h2>${icon('key')}${T('Token pro', 'Token for')} ${esc(S.newToken.name)}</h2><button class="btn" data-do="tokenDone">${T('Hotovo', 'Done')}</button></div>
      <div class="note warn">${T('Token se zobrazí jen teď. Uložte ho do aplikace, která bude oznámení posílat; zařízení si pamatuje jen jeho otisk.', 'The token is shown only now. Store it in the app that will send notifications; the device keeps only its hash.')}</div>
      ${codeBlock(S.newToken.token)}${examples(S.newToken.token)}</section>` : '';
  body.innerHTML = fresh + `<section class="card flush"><div class="toolbar"><h2 class="grow">${T('Aplikace a tokeny', 'Apps and tokens')} <span class="badge">${tokens.length}</span></h2>
      <button class="btn primary" data-do="tokenAdd">${icon('plus')}<span>${T('Nový token', 'New token')}</span></button></div>
    <ul class="list">${tokens.map(t => `<li class="row"><span class="row-icon ${t.enabled ? 'accent' : ''}">${icon('key')}</span><div class="row-main"><b>${esc(t.name)}</b>
      <div class="row-tags"><span class="tag">${esc(t.prefix)}…</span><span class="tag">${t.rate_per_min} / min</span><span class="tag ${t.enabled ? 'ok' : ''}">${t.enabled ? T('Povoleno', 'Enabled') : T('Zakázáno', 'Disabled')}</span><span class="tag">${T('Naposledy', 'Last used')}: ${when(t.last_used)}</span></div></div>
      <div class="row-actions"><button class="btn sm" data-do="tokenToggle" data-id="${t.id}" data-on="${t.enabled ? 0 : 1}">${t.enabled ? T('Zakázat', 'Disable') : T('Povolit', 'Enable')}</button>
        <button class="icon-btn" data-do="tokenEdit" data-id="${t.id}" title="${T('Upravit', 'Edit')}">${icon('edit')}</button><button class="icon-btn danger" data-do="tokenDelete" data-id="${t.id}" title="${T('Smazat', 'Delete')}">${icon('trash')}</button></div></li>`).join('')
      || `<li>${emptyState('key', T('Zatím žádná aplikace', 'No apps yet'), T('Každá aplikace (Grafana, zálohy, Home Assistant…) dostane vlastní token, který jde kdykoli zakázat nebo smazat.', 'Every app (Grafana, backups, Home Assistant…) gets its own token that can be disabled or deleted at any time.'), `<button class="btn primary" data-do="tokenAdd">${icon('plus')}${T('Nový token', 'New token')}</button>`)}</li>`}</ul></section>
    <section class="card"><div class="card-head"><h2>${icon('info')}${T('Jak posílat oznámení', 'How to send notifications')}</h2></div>
      <p class="card-intro">${T('POST na adresu níže s tokenem v hlavičce Authorization: Bearer (nebo X-Caracal-Token, nebo jako heslo v Basic auth). Pole: title, message, level (info, success, warning, critical), duration, key. Webhooky z Grafany, Alertmanageru a Uptime Kuma fungují tak, jak jsou: stačí jim zadat tuto adresu a token.', 'POST to the address below with the token in the Authorization: Bearer header (or X-Caracal-Token, or as the Basic auth password). Fields: title, message, level (info, success, warning, critical), duration, key. Webhooks from Grafana, Alertmanager and Uptime Kuma work as they are: give them this address and the token.')}</p>
      ${codeBlock(endpoint())}${examples()}</section>`;
}
function tokenDialog(t = null) {
  modal({
    title: t ? T('Upravit token', 'Edit token') : T('Nový token', 'New token'),
    body: `<div class="form">${t ? '' : `<p class="muted">${T('Jeden token pro jednu aplikaci. Název se zobrazí u jejích oznámení.', 'One token per app. The name is shown on its notifications.')}</p>`}
      <label>${T('Název aplikace', 'App name')}<input name="name" required value="${esc(t ? t.name : '')}" placeholder="Grafana"></label>
      <label>${T('Nejvíc oznámení za minutu', 'Notifications per minute at most')}<input name="rate_per_min" type="number" min="1" max="600" value="${t ? t.rate_per_min : 30}" required></label></div>`,
    submit: t ? T('Uložit', 'Save') : T('Vytvořit', 'Create'),
    onSubmit: async f => {
      const json = { name: f.get('name').trim(), rate_per_min: Number(f.get('rate_per_min')) };
      if (t) await api('/api/notify/tokens/' + t.id, { method: 'PUT', json });
      else S.newToken = { name: json.name, token: (await api('/api/notify/tokens', { json })).token };
      render(true);
    },
  });
}
Object.assign(ACT, {
  tokenAdd() { tokenDialog(); },
  async tokenEdit(b) { tokenDialog((await api('/api/notify/tokens')).find(x => String(x.id) === b.dataset.id)); },
  tokenDone() { S.newToken = null; render(true); },
  async tokenToggle(b) { await api('/api/notify/tokens/' + b.dataset.id, { method: 'PUT', json: { enabled: b.dataset.on === '1' } }); render(true); },
  async tokenDelete(b) {
    if (!await confirmBox(T('Smazat token? Aplikace, která ho používá, už nebude moct posílat oznámení.', 'Delete the token? The app using it will no longer be able to send notifications.'), { submit: T('Smazat', 'Delete') })) return;
    await api('/api/notify/tokens/' + b.dataset.id, { method: 'DELETE' });
    render(true);
  },
});

// watchers: CARACAL asks another app's API for new items (tickets, issues, e-mails) and announces each new one
const W_AUTH = [['none', 'Bez přihlášení', 'None'], ['bearer', 'Bearer token', 'Bearer token'], ['basic', 'Jméno a heslo / API klíč (Basic)', 'User and password / API key (Basic)'], ['header', 'Vlastní hlavička', 'Custom header'], ['oauth2', 'OAuth2', 'OAuth2'], ['template', 'Jen v těle nebo hlavičce ({{secret}})', 'Only in the body or a header ({{secret}})']];
const W_METHODS = ['GET', 'POST', 'PUT', 'PATCH'].map(m => [m, m, m]);
// Zabbix JSON-RPC: active problems of a host group, newest first; each problem (eventid) is announced once
const W_ZABBIX = (auth) => JSON.stringify({ jsonrpc: '2.0', method: 'problem.get', params: { groupids: ['<GROUP-ID>'], output: ['eventid', 'name', 'severity', 'clock', 'opdata'], recent: false, sortfield: ['eventid'], sortorder: 'DESC', limit: 100 }, ...(auth ? { auth: '{{secret}}' } : {}), id: 1 }, null, 2);
const W_ZABBIX_COMMON = { url: 'https://zabbix.example.com/api_jsonrpc.php', method: 'POST', content_type: 'application/json-rpc', secret_hint: 'API token', list_path: 'result', id_field: 'eventid', title_template: '{name}', message_template: '{opdata}', level_field: 'severity', level_map: '5=critical, 4=critical, 3=warning, 2=warning, 1=info, 0=info' };
const W_GRANTS = [['client_credentials', 'Client credentials (server–server)', 'Client credentials (server to server)'], ['password', 'Password (technický uživatel)', 'Password (service user)'], ['refresh_token', 'Refresh token', 'Refresh token']];
const W_CLIENT = [['body', 'V těle požadavku (client_secret_post)', 'In the request body (client_secret_post)'], ['basic', 'Basic hlavička (client_secret_basic)', 'Basic header (client_secret_basic)']];
const W_PRESETS = {
  custom: { label: ['Vlastní API (JSON)', 'Custom API (JSON)'] },
  zammad: { label: ['Zammad – nové tickety', 'Zammad – new tickets'], url: 'https://zammad.example.com/api/v1/tickets/search?query=state.name:new&sort_by=created_at&order_by=desc&limit=50&expand=true', auth_type: 'header', auth_header: 'Authorization', secret_hint: 'Token token=…', list_path: '', id_field: 'id', title_template: 'Nový ticket #{number}: {title}', message_template: '{customer} · {group}', level_field: '' },
  jira: { label: ['Jira – nové issues', 'Jira – new issues'], url: 'https://example.atlassian.net/rest/api/3/search/jql?jql=project%3DSD%20AND%20statusCategory%3D%22To%20Do%22%20ORDER%20BY%20created%20DESC&fields=summary,priority,reporter&maxResults=50', auth_type: 'basic', username_hint: 'e-mail', secret_hint: 'API token', list_path: 'issues', id_field: 'key', title_template: '{key}: {fields.summary}', message_template: '{fields.reporter.displayName}', level_field: 'fields.priority.name' },
  redmine: { label: ['Redmine – nové úkoly', 'Redmine – new issues'], url: 'https://redmine.example.com/issues.json?status_id=open&sort=created_on:desc&limit=50', auth_type: 'header', auth_header: 'X-Redmine-API-Key', secret_hint: 'API key', list_path: 'issues', id_field: 'id', title_template: '#{id}: {subject}', message_template: '{project.name} · {author.name}', level_field: 'priority.name' },
  freshdesk: { label: ['Freshdesk – nové tickety', 'Freshdesk – new tickets'], url: 'https://example.freshdesk.com/api/v2/tickets?order_by=created_at&order_type=desc&per_page=50', auth_type: 'basic', username_hint: 'API key', secret_hint: 'X', list_path: '', id_field: 'id', title_template: 'Nový ticket #{id}: {subject}', message_template: '', level_field: '' },
  gitlab: { label: ['GitLab – nové issues', 'GitLab – new issues'], url: 'https://gitlab.example.com/api/v4/projects/123/issues?state=opened&order_by=created_at&per_page=50', auth_type: 'header', auth_header: 'PRIVATE-TOKEN', secret_hint: 'Personal access token', list_path: '', id_field: 'id', title_template: '#{iid}: {title}', message_template: '{author.name}', level_field: '' },
  github: { label: ['GitHub – nové issues', 'GitHub – new issues'], url: 'https://api.github.com/repos/OWNER/REPO/issues?state=open&sort=created&per_page=50', auth_type: 'bearer', secret_hint: 'Personal access token', list_path: '', id_field: 'id', title_template: '#{number}: {title}', message_template: '{user.login}', level_field: '' },
  graph: { label: ['Microsoft 365 – nové e-maily ve schránce (OAuth2)', 'Microsoft 365 – new e-mails in a mailbox (OAuth2)'], url: 'https://graph.microsoft.com/v1.0/users/helpdesk@example.com/mailFolders/inbox/messages?$top=25&$orderby=receivedDateTime%20desc&$select=subject,from,receivedDateTime,importance', auth_type: 'oauth2', oauth_token_url: 'https://login.microsoftonline.com/<TENANT-ID>/oauth2/v2.0/token', oauth_grant: 'client_credentials', oauth_scope: 'https://graph.microsoft.com/.default', oauth_client_auth: 'body', oauth_extra: '', list_path: 'value', id_field: 'id', title_template: '{subject}', message_template: '{from.emailAddress.name}', level_field: '' },
  servicenow: { label: ['ServiceNow – nové incidenty (OAuth2)', 'ServiceNow – new incidents (OAuth2)'], url: 'https://example.service-now.com/api/now/table/incident?sysparm_query=active%3Dtrue%5EORDERBYDESCsys_created_on&sysparm_limit=50&sysparm_fields=sys_id,number,short_description,priority,category', auth_type: 'oauth2', oauth_token_url: 'https://example.service-now.com/oauth_token.do', oauth_grant: 'password', oauth_scope: '', oauth_client_auth: 'body', oauth_extra: '', username_hint: 'service user', list_path: 'result', id_field: 'sys_id', title_template: '{number}: {short_description}', message_template: '{category}', level_field: '' },
  zabbix: { label: ['Zabbix 6.4 a novější – problémy ve skupině hostitelů', 'Zabbix 6.4 and newer – problems in a host group'], ...W_ZABBIX_COMMON, auth_type: 'bearer', body: W_ZABBIX(false) },
  zabbix6: { label: ['Zabbix 6.0–7.0 – problémy ve skupině hostitelů (auth v těle)', 'Zabbix 6.0–7.0 – problems in a host group (auth in the body)'], ...W_ZABBIX_COMMON, auth_type: 'template', body: W_ZABBIX(true) },
  oauth: { label: ['Vlastní API s OAuth2', 'Custom API with OAuth2'], url: '', auth_type: 'oauth2', oauth_token_url: 'https://login.example.com/realms/example/protocol/openid-connect/token', oauth_grant: 'client_credentials', oauth_scope: '', oauth_client_auth: 'body', oauth_extra: '', list_path: '', id_field: 'id', title_template: '', message_template: '', level_field: '' },
};
const W_FIELDS = ['url', 'auth_type', 'auth_header', 'list_path', 'id_field', 'title_template', 'message_template', 'level_field', 'oauth_token_url', 'oauth_grant', 'oauth_scope', 'oauth_client_auth', 'oauth_extra', 'method', 'body', 'content_type', 'headers', 'level_map'];
const W_REQUEST_DEFAULTS = { method: 'GET', body: '', content_type: '', headers: '', level_map: '' };   // a preset without them
function watcherPayload(form, id) {
  const out = Object.fromEntries(new FormData(form).entries());
  delete out.preset;
  out.interval = Number(out.interval || 60);
  out.verify_tls = form.verify_tls.checked;
  if (id) out.id = id;
  return out;
}
function watchersTab(body, list) {
  body.innerHTML = `<section class="card flush"><div class="toolbar"><h2 class="grow">${T('Hlídače', 'Watchers')} <span class="badge">${list.length}</span></h2>
      <button class="btn primary" data-do="watcherAdd">${icon('plus')}<span>${T('Nový hlídač', 'New watcher')}</span></button></div>
    <p class="card-intro" style="padding-top:12px">${T('CARACAL se sám pravidelně ptá API jiné aplikace (helpdesk, Jira, GitLab, schránka…) a každou novou položku ukáže jako oznámení.', 'CARACAL regularly asks another app\'s API (helpdesk, Jira, GitLab, a mailbox…) on its own and shows every new item as a notification.')}</p>
    <ul class="list">${list.map(w => `<li class="row"><span class="row-icon ${w.last_error ? 'bad' : w.enabled ? 'accent' : ''}">${icon('eye')}</span><div class="row-main"><b>${esc(w.name)}</b><small>${esc(hostOf(w.url))}</small>
      <div class="row-tags"><span class="tag ${w.enabled ? 'ok' : ''}">${w.enabled ? T('Hlídá', 'Watching') : T('Vypnuto', 'Off')}</span><span class="tag">${T('každých', 'every')} ${w.interval} s</span><span class="tag">${T('Kontrola', 'Checked')}: ${when(w.last_check)}</span>
        ${w.last_count != null && !w.last_error ? `<span class="tag">${w.last_count} ${T('položek', 'items')}</span>` : ''}${w.last_error ? `<span class="tag bad" title="${esc(w.last_error)}">${T('Chyba', 'Error')}: ${esc(w.last_error.slice(0, 80))}</span>` : ''}</div></div>
      <div class="row-actions"><button class="btn sm" data-do="watcherCheck" data-id="${w.id}">${T('Zkontrolovat', 'Check now')}</button><button class="btn sm" data-do="watcherToggle" data-id="${w.id}" data-on="${w.enabled ? 0 : 1}">${w.enabled ? T('Vypnout', 'Turn off') : T('Zapnout', 'Turn on')}</button>
        <button class="icon-btn" data-do="watcherEdit" data-id="${w.id}" title="${T('Upravit', 'Edit')}">${icon('edit')}</button><button class="icon-btn danger" data-do="watcherDelete" data-id="${w.id}" title="${T('Smazat', 'Delete')}">${icon('trash')}</button></div></li>`).join('')
      || `<li>${emptyState('eye', T('Zatím žádný hlídač', 'No watcher yet'), T('Přidejte hlídač a vyberte předvolbu: Zammad, Jira, Redmine, Freshdesk, GitLab, GitHub, Microsoft 365, ServiceNow, Zabbix nebo vlastní API.', 'Add a watcher and pick a preset: Zammad, Jira, Redmine, Freshdesk, GitLab, GitHub, Microsoft 365, ServiceNow, Zabbix or a custom API.'), `<button class="btn primary" data-do="watcherAdd">${icon('plus')}${T('Nový hlídač', 'New watcher')}</button>`)}</li>`}</ul></section>`;
}
function watcherDialog(w = null) {
  const v = { auth_type: 'none', id_field: 'id', level: 'info', interval: 60, oauth_grant: 'client_credentials', oauth_client_auth: 'body', method: 'GET', ...(w || {}) };
  const keep = w && w.has_credentials ? T('Prázdné = beze změny', 'Empty = unchanged') : '';
  const field = (name, label, attrs = '', cls = '') => `<label ${cls}>${label}<input name="${name}" value="${esc(v[name] || '')}" ${attrs}></label>`;
  modal({
    title: w ? T('Upravit hlídač', 'Edit watcher') : T('Nový hlídač', 'New watcher'), wide: true,
    body: `<div class="form">${w ? '' : `<label>${T('Předvolba', 'Preset')}<select name="preset">${Object.entries(W_PRESETS).map(([k, p]) => `<option value="${k}">${esc(T(...p.label))}</option>`).join('')}</select></label>`}
      <div class="row2">${field('name', T('Název (zobrazí se u oznámení)', 'Name (shown on notifications)'), 'required placeholder="Helpdesk"')}
        <label>${T('Přihlášení', 'Authentication')}<select name="auth_type">${opts(W_AUTH, v.auth_type)}</select></label></div>
      <div class="row2"><label>${T('Metoda', 'Method')}<select name="method">${opts(W_METHODS, v.method || 'GET')}</select></label>
        ${field('url', T('URL API (vrací JSON)', 'API URL (returns JSON)'), 'type="url" required placeholder="https://…"')}</div>
      <div data-method="POST PUT PATCH">${field('content_type', 'Content-Type', 'placeholder="application/json"')}
        <label>${T('Tělo požadavku', 'Request body')}<textarea name="body" rows="7" spellcheck="false" style="font-family:var(--mono,monospace);font-size:13px" placeholder='{"query": "…"}'>${esc(v.body || '')}</textarea></label></div>
      <label>${T('Další hlavičky (jedna na řádek)', 'More headers (one per line)')}<textarea name="headers" rows="2" spellcheck="false" style="font-family:var(--mono,monospace);font-size:13px" placeholder="X-Tenant: brno">${esc(v.headers || '')}</textarea></label>
      <div class="row2">${field('auth_header', T('Název hlavičky', 'Header name'), 'placeholder="X-API-Key"', 'data-auth="header"')}
        ${field('oauth_token_url', 'Token URL', 'placeholder="https://login…/oauth2/token"', 'data-auth="oauth2"')}
        <label data-auth="oauth2">${T('Způsob získání tokenu', 'Grant type')}<select name="oauth_grant">${opts(W_GRANTS, v.oauth_grant)}</select></label>
        ${field('oauth_client_id', 'Client ID', 'autocomplete="off"', 'data-auth="oauth2"')}
        <label data-auth="oauth2">Client Secret<input name="client_secret" type="password" autocomplete="new-password" placeholder="${keep}"></label>
        ${field('oauth_scope', 'Scope', `placeholder="${T('nepovinné', 'optional')}"`, 'data-auth="oauth2"')}
        <label data-auth="basic oauth2 template" data-grant="password">${T('Uživatel / API klíč', 'User / API key')}<input name="username" autocomplete="off" placeholder="${keep}"></label>
        <label data-auth="bearer basic header oauth2 template" data-grant="password">${T('Heslo / token / hodnota hlavičky', 'Password / token / header value')}<input name="secret" type="password" autocomplete="new-password" placeholder="${keep}"></label>
        <label data-auth="oauth2" data-grant="refresh_token">Refresh token<input name="refresh_token" type="password" autocomplete="new-password" placeholder="${keep || T('vložte jednou, CARACAL si ho obnovuje sám', 'paste once, CARACAL renews it')}"></label>
        <label data-auth="oauth2">${T('Předání Client Secret', 'Client authentication')}<select name="oauth_client_auth">${opts(W_CLIENT, v.oauth_client_auth)}</select></label>
        ${field('oauth_extra', T('Další parametry tokenu', 'Extra token parameters'), 'placeholder="audience=https://api.example.com"', 'data-auth="oauth2"')}</div>
      <div class="row2">${field('list_path', T('Cesta k seznamu v odpovědi', 'Path to the list in the response'), `placeholder="${T('prázdné = odpověď je seznam; např. data.tickets', 'empty = the response is a list; e.g. data.tickets')}"`)}
        ${field('id_field', T('Pole s ID položky', 'Item ID field'))}</div>
      ${field('title_template', T('Nadpis oznámení', 'Notification title'), `placeholder="${T('Nový ticket #{id}: {subject}', 'New ticket #{id}: {subject}')}"`)}
      ${field('message_template', T('Text oznámení', 'Notification text'), 'placeholder="{customer.name} · {group}"')}
      <div class="row3"><label>${T('Úroveň', 'Level')}<select name="level">${opts(LEVELS.map(l => l.slice(0, 3)), v.level)}</select></label>
        ${field('level_field', T('Úroveň podle pole', 'Level from field'), 'placeholder="priority.name"')}
        ${field('level_map', T('Převod hodnot pole na úrovně', 'Field values to levels'), 'placeholder="5=critical, 3=warning, 1=info"')}
        <label>${T('Kontrolovat každých (s)', 'Check every (s)')}<input name="interval" type="number" min="15" max="86400" value="${v.interval}"></label></div>
      <label class="check"><input type="checkbox" class="switch" name="verify_tls" ${v.verify_tls === 0 ? '' : 'checked'}>${T('Ověřovat HTTPS certifikát', 'Verify the HTTPS certificate')}</label>
      <p class="hint">${T('V nadpisu a textu jde použít pole položky ve složených závorkách, i vnořená: {id}, {subject}, {fields.summary}. První kontrola si jen zapamatuje, co v systému už je; oznámí až položky, které přibudou potom.', 'Title and text can use item fields in braces, nested too: {id}, {subject}, {fields.summary}. The first check only remembers what is already there; only items that appear later are announced.')}</p>
      <p class="hint">${T('V těle a hlavičkách jde použít {{secret}} (heslo nebo token z přihlášení, uložené šifrovaně), {{username}} a {{now}} (čas v sekundách). U Zabbixu doplňte do těla ID skupiny hostitelů: najdete ho v Data collection → Host groups v adrese skupiny (groupid=…).', 'The body and the headers can use {{secret}} (the password or token from the authentication, stored encrypted), {{username}} and {{now}} (time in seconds). For Zabbix, put the ID of the host group into the body: it is in Data collection → Host groups, in the address of the group (groupid=…).')}</p>
      <div class="form-actions start"><button type="button" class="btn sm" data-do="watcherTry" data-id="${w ? w.id : ''}">${icon('check')}${T('Vyzkoušet', 'Try it')}</button></div><div class="result-box" id="watcherResult"></div></div>`,
    onOpen: form => {
      const sync = () => {
        const type = form.auth_type.value, grant = form.oauth_grant.value;
        $$('[data-auth]', form).forEach(x => { x.hidden = !x.dataset.auth.split(' ').includes(type) || (type === 'oauth2' && x.dataset.grant !== undefined && !x.dataset.grant.split(' ').includes(grant)); });
        $$('[data-method]', form).forEach(x => { x.hidden = !x.dataset.method.split(' ').includes(form.method.value) && !form.body.value.trim(); });
      };
      form.auth_type.onchange = form.oauth_grant.onchange = form.method.onchange = sync;
      if (form.preset) form.preset.onchange = () => {
        const p = W_PRESETS[form.preset.value];
        if (!p || form.preset.value === 'custom') return;
        const preset = { ...W_REQUEST_DEFAULTS, ...p };
        for (const k of W_FIELDS) if (preset[k] !== undefined && form[k]) form[k].value = preset[k];
        if (!form.name.value) form.name.value = T(...p.label).split(' – ')[0];
        form.username.placeholder = p.username_hint || '';
        form.secret.placeholder = p.secret_hint || '';
        sync();
      };
      sync();
    },
    onSubmit: async (f, form) => {
      if (w) {
        const r = await api('/api/notify/watchers/' + w.id, { method: 'PUT', json: watcherPayload(form) });
        if (r.reset) setTimeout(() => toast(T('Jiná URL nebo seznam: hlídač začíná znovu a stávající položky neoznámí', 'Different URL or list: the watcher starts again and will not announce existing items')), 400);
      } else await api('/api/notify/watchers', { json: watcherPayload(form) });
      toast(T('Hlídač uložen', 'Watcher saved'));
      render(true);
    },
  });
}
Object.assign(ACT, {
  watcherAdd() { watcherDialog(); },
  async watcherEdit(b) { watcherDialog((await api('/api/notify/watchers')).find(x => String(x.id) === b.dataset.id)); },
  async watcherTry(b) {
    const form = b.closest('form'), box = $('#watcherResult');
    b.classList.add('busy');
    try {
      const r = await api('/api/notify/watchers/preview', { json: watcherPayload(form, b.dataset.id ? Number(b.dataset.id) : undefined) });
      box.innerHTML = `<div class="note ok"><div><b>${T('Nalezeno položek', 'Items found')}: ${r.count}</b>${r.samples.map(x => `<div class="sample"><b>${esc(x.title)}</b>${x.message ? `<br>${esc(x.message)}` : ''} <span class="muted">(${esc(x.level)})</span></div>`).join('') || `<br>${T('Seznam je teď prázdný – to je v pořádku, nové položky se ukážou, až přibudou.', 'The list is empty right now – that is fine, new items show up when they appear.')}`}</div></div>`;
    } catch (e) { box.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }
    finally { b.classList.remove('busy'); }
  },
  async watcherCheck(b) {
    b.classList.add('busy');
    try {
      const r = await api(`/api/notify/watchers/${b.dataset.id}/check`, { method: 'POST' });
      toast(!r.ok ? T('Chyba: ', 'Error: ') + r.error : r.first ? T('Zapamatováno položek: ', 'Items remembered: ') + r.count : T('Nové: ', 'New: ') + r.new + ' · ' + T('položek: ', 'items: ') + r.count, r.ok ? '' : 'err');
    } finally { b.classList.remove('busy'); }
    render(true);
  },
  async watcherToggle(b) { await api('/api/notify/watchers/' + b.dataset.id, { method: 'PUT', json: { enabled: b.dataset.on === '1' } }); render(true); },
  async watcherDelete(b) {
    if (!await confirmBox(T('Smazat hlídač?', 'Delete the watcher?'), { submit: T('Smazat', 'Delete') })) return;
    await api('/api/notify/watchers/' + b.dataset.id, { method: 'DELETE' });
    render(true);
  },
});

async function auditTab(body) {
  const a = await api('/api/notify/audit?limit=100');
  body.innerHTML = `<section class="card flush"><div class="toolbar"><h2 class="grow">${T('Audit log', 'Audit log')} <span class="badge">${a.count} / ${a.max} · ${a.days} ${T('dní', 'days')}</span></h2>
      <button class="btn danger" data-do="auditClear" ${a.count ? '' : 'disabled'}>${icon('trash')}<span>${T('Smazat audit', 'Clear audit log')}</span></button></div>
    <p class="card-intro" style="padding-top:12px">${T('Kdo co změnil v oznámeních, odmítnuté tokeny a odesílatelé nad svým limitem.', 'Who changed what in the notifications, refused tokens and senders over their limit.')}</p>
    <ul class="list">${a.entries.map(x => `<li class="row no-icon"><div class="row-main"><b>${esc(x.action)}</b>${x.detail ? `<small>${esc(x.detail)}</small>` : ''}
      <div class="row-tags"><span class="tag">${when(x.ts)}</span>${x.actor ? `<span class="tag accent">${esc(x.actor)}</span>` : ''}${x.ip ? `<span class="tag">${esc(x.ip)}</span>` : ''}</div></div><span></span></li>`).join('')
      || `<li class="row no-icon"><span class="muted">${T('Zatím žádné záznamy.', 'No entries yet.')}</span></li>`}
      ${a.count > a.entries.length ? `<li class="row no-icon"><span class="muted">${T('Zobrazeno posledních ', 'Showing the last ')}${a.entries.length}.</span></li>` : ''}</ul></section>`;
}
ACT.auditClear = async () => {
  if (!await confirmBox(T('Smazat audit log? Samotné smazání v něm zůstane zapsané.', 'Clear the audit log? The clearing itself stays in it.'), { submit: T('Smazat', 'Delete') })) return;
  const r = await api('/api/notify/audit/clear', { method: 'POST' });
  toast(T('Smazáno záznamů: ', 'Entries deleted: ') + r.deleted);
  render(true);
};

// ------------------------------------------------------------------ start

// ------------------------------------------------------------------ permanent widgets next to the playlist

const zoneName = q => { const p = new URLSearchParams(q || ''); return p.get('type') === 'ticker' ? T('Běžící text', 'Running text') : (WIDGETS().find(w => w[0] === p.get('type')) || [, T('Widget', 'Widget')])[1]; };
function zonesPic(l) {
  const s = l.side, t = l.ticker, th = t ? t.height : 0, left = s && s.position === 'left';
  const box = (x, y, w, h, cls = '') => `<i class="${cls}" style="left:calc(${x}% + 1px);top:calc(${y}% + 1px);width:calc(${w}% - 2px);height:calc(${h}% - 2px)"></i>`;
  return `<span class="zones-pic" aria-hidden="true">${box(left ? s.width : 0, 0, 100 - (s ? s.width : 0), 100 - th, 'main')}${s ? box(left ? 0 : 100 - s.width, 0, s.width, 100 - th) : ''}${t ? box(0, 100 - th, 100, th) : ''}</span>`;
}
function drawZones() {
  const el = $('#zonesCard'), l = S.layout || {};
  if (!el) return;
  el.hidden = false;
  const on = [l.side && `${T('panel', 'panel')}: ${zoneName(l.side.widget)}`, l.ticker && `${T('spodní lišta', 'bottom bar')}: ${zoneName(l.ticker.widget)}`].filter(Boolean);
  el.innerHTML = `<div class="setting"><span class="zones-row" style="display:flex">${zonesPic(l)}<span><b>${T('Stálé widgety', 'Permanent widgets')}</b>
    <small>${on.length ? esc(on.join(' · ')) : T('Hodiny, počasí, zprávy nebo běžící text, které zůstávají na obrazovce vedle playlistu.', 'A clock, the weather, news or a running text that stay on the screen next to the playlist.')}</small></span></span>
    <button class="btn" data-do="zones">${icon('widget')}${on.length ? T('Upravit', 'Edit') : T('Nastavit', 'Set up')}</button></div>`;
}
ACT.zones = () => {
  const l = S.layout || {}, side = l.side || {}, tick = l.ticker || {}, sq = new URLSearchParams(side.widget || 'type=clock'), tq = new URLSearchParams(tick.widget || '');
  const read = form => {
    const out = {};
    if (form.side_on.checked) {
      const w = WIDGETS().find(x => x[0] === form.side_type.value), same = sq.get('type') === w[0], q = same ? new URLSearchParams(sq) : new URLSearchParams({ type: w[0] });
      if (w[2]) q.set(w[2], form.side_param.value.trim());
      if (form.side_title.value.trim()) q.set('title', form.side_title.value.trim()); else q.delete('title');
      if (!q.get('lang')) q.set('lang', same ? 'cs' : S.lang);
      out.side = { width: Number(form.side_width.value), position: form.side_position.value, widget: q.toString() };
    }
    if (form.tick_on.checked) {
      const q = new URLSearchParams(tq.get('type') === 'ticker' ? tq : { type: 'ticker' });
      for (const [k, v] of [['text', form.tick_text.value.trim()], ['url', form.tick_url.value.trim()]]) if (v) q.set(k, v); else q.delete(k);
      out.ticker = { height: Number(form.tick_height.value), widget: q.toString() };
    }
    return out;
  };
  modal({
    title: T('Stálé widgety', 'Permanent widgets'),
    body: `<div class="form"><div class="zones-row"><span id="zonePic"></span><p class="muted">${T('Playlist se přehrává ve zbytku obrazovky. Změna obrazovku na pár sekund restartuje.', 'The playlist plays in the rest of the screen. A change restarts the screen for a few seconds.')}</p></div>
      <label class="check"><input type="checkbox" class="switch" name="side_on" ${l.side ? 'checked' : ''}>${T('Panel na boku', 'A panel at the side')}</label>
      <div class="zone-box" data-zone="side"><div class="row2"><label>${T('Strana', 'Side')}<select name="side_position">${opts([['right', 'Vpravo', 'Right'], ['left', 'Vlevo', 'Left']], side.position || 'right')}</select></label>
          <label>${T('Šířka', 'Width')} <output></output><input type="range" name="side_width" min="15" max="40" value="${side.width || 25}"></label></div>
        <div class="row2"><label>${T('Widget', 'Widget')}<select name="side_type">${WIDGETS().map(([v, n]) => `<option value="${v}" ${v === sq.get('type') ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
          <label>${T('Nadpis (nepovinný)', 'Title (optional)')}<input name="side_title" maxlength="80" value="${esc(sq.get('title') || '')}"></label></div>
        <label id="sideParam"><span></span><input name="side_param" maxlength="1500" value="${esc(sq.get('city') || sq.get('url') || sq.get('text') || '')}"></label></div>
      <label class="check"><input type="checkbox" class="switch" name="tick_on" ${l.ticker ? 'checked' : ''}>${T('Lišta dole s běžícím textem', 'A bar at the bottom with a running text')}</label>
      <div class="zone-box" data-zone="tick"><label>${T('Výška', 'Height')} <output></output><input type="range" name="tick_height" min="5" max="25" value="${tick.height || 8}"></label>
        <label>${T('Text (každý řádek je jedna zpráva)', 'Text (every line is one message)')}<textarea name="tick_text" rows="3" maxlength="1500">${esc(tq.get('text') || '')}</textarea></label>
        <label>${T('Zprávy z RSS (nepovinné)', 'News from RSS (optional)')}<input name="tick_url" type="url" placeholder="https://…/rss" value="${esc(tq.get('url') || '')}"></label></div></div>`,
    onOpen: form => {
      const sync = () => {
        $('[data-zone="side"]', form).hidden = !form.side_on.checked;
        $('[data-zone="tick"]', form).hidden = !form.tick_on.checked;
        const w = WIDGETS().find(x => x[0] === form.side_type.value);
        $('#sideParam').hidden = !w[2];
        $('#sideParam span').textContent = { city: T('Město', 'City'), url: T('Adresa', 'Address'), text: T('Text', 'Text') }[w[2]] || '';
        form.side_param.placeholder = widgetHint(w[0], w[2]);
        form.side_param.required = form.side_on.checked && !!w[2];
        $$('input[type=range]', form).forEach(r => { r.parentElement.querySelector('output').textContent = r.value + ' %'; });
        $('#zonePic').innerHTML = zonesPic(read(form));
      };
      form.addEventListener('input', sync);
      form.side_type.addEventListener('change', () => { form.side_param.value = ''; });
      sync();
    },
    onSubmit: async (f, form) => {
      if (form.tick_on.checked && !form.tick_text.value.trim() && !form.tick_url.value.trim()) throw new Error(T('Napište text lišty nebo adresu RSS.', 'Write the text of the bar or an RSS address.'));
      S.layout = (await api('/api/player/settings', { method: 'PUT', json: { layout: read(form) } })).layout;
      toast(T('Uloženo, obrazovka se přeskládá', 'Saved, the screen rearranges itself'));
      drawZones();
    },
  });
};

// ------------------------------------------------------------------ the account: password, second step, passkeys

const PASSKEY_WHY = {
  https: ['Přístupové klíče prohlížeč dovolí jen přes HTTPS. Otevřete administraci přes reverzní proxy s certifikátem a názvem, třeba https://tv.firma.cz.', 'Browsers allow passkeys only over HTTPS. Open the administration through a reverse proxy with a certificate and a name, such as https://tv.example.com.'],
  ip: ['Přístupový klíč patří k názvu, ne k IP adrese. Otevřete administraci pod názvem, třeba https://tv.firma.cz.', 'A passkey belongs to a name, not to an IP address. Open the administration under a name, such as https://tv.example.com.'],
  browser: ['Tenhle prohlížeč přístupové klíče neumí.', 'This browser does not support passkeys.'],
};
const passwordField = () => `<label>${T('Současné heslo', 'Current password')}<input type="password" name="password" autocomplete="current-password" required></label>`;
ACT.account = async () => {
  closeMenus();
  const a = await api('/api/account'), why = Passkey.problem();
  modal({
    title: T('Účet a zabezpečení', 'Account and security'),
    body: `<div class="setting"><span><b>${esc(a.username)}</b><small>${T('Správce této obrazovky', 'Administrator of this screen')}</small></span><button type="button" class="btn sm" data-do="accPassword">${T('Změnit heslo', 'Change password')}</button></div>
      <div class="setting"><span><b>${T('Ověření ve dvou krocích', 'Two-step verification')} ${a.totp ? `<span class="tag ok">${T('zapnuto', 'on')}</span>` : ''}</b><small>${a.totp ? T(`Zbývá záložních kódů: ${a.recovery_left}`, `Recovery codes left: ${a.recovery_left}`) : T('K heslu ještě kód z aplikace v telefonu.', 'The password and a code from an app on your phone.')}</small></span>
        ${a.totp ? `<button type="button" class="btn sm danger" data-do="accTotpOff">${T('Vypnout', 'Turn off')}</button>` : `<button type="button" class="btn sm primary" data-do="accTotpOn">${T('Zapnout', 'Turn on')}</button>`}</div>
      <div class="setting"><span><b>${T('Přístupové klíče', 'Passkeys')}</b><small>${T('Přihlášení bez hesla klíčem uloženým třeba v Bitwardenu, telefonu nebo na YubiKey.', 'Sign in without a password, with a key kept in Bitwarden, a phone or a YubiKey.')}</small></span>
        <button type="button" class="btn sm" data-do="accKeyAdd" ${why ? 'disabled' : ''}>${icon('plus')}${T('Přidat klíč', 'Add a passkey')}</button></div>
      ${why ? `<div class="note">${T(...PASSKEY_WHY[why])}</div>` : ''}
      <ul class="list">${a.passkeys.map(k => `<li class="row"><span class="row-icon">${icon('key')}</span><div class="row-main"><b>${esc(k.name)}</b><small>${esc(k.rp_id)} · ${T('naposledy', 'last used')}: ${when(k.last_used)}</small></div>
        <button type="button" class="icon-btn danger" data-do="accKeyDel" data-id="${k.id}" data-name="${esc(k.name)}" title="${T('Odebrat', 'Remove')}" aria-label="${T('Odebrat', 'Remove')}">${icon('trash')}</button></li>`).join('')}</ul>`,
  });
};
Object.assign(ACT, {
  accPassword() {
    modal({ title: T('Změnit heslo', 'Change password'), body: `<div class="form">${passwordField()}<label>${T('Nové heslo (nejméně 10 znaků)', 'New password (at least 10 characters)')}<input type="password" name="new_password" minlength="10" maxlength="200" autocomplete="new-password" required></label></div>`,
      onSubmit: async f => { await api('/api/account/password', { method: 'PUT', json: Object.fromEntries(f) }); toast(T('Heslo změněno, ostatní přihlášení skončila', 'Password changed, other sessions ended')); } });
  },
  async accTotpOn() {
    const s = await api('/api/account/totp/setup', { method: 'POST' });
    modal({
      title: T('Zapnout ověření ve dvou krocích', 'Turn on two-step verification'), submit: T('Zapnout', 'Turn on'),
      body: `<div class="form"><p class="muted">${T('Naskenujte kód ověřovací aplikací (Bitwarden, Aegis, Google Authenticator…) a opište šest číslic, které ukáže.', 'Scan the code with an authenticator app (Bitwarden, Aegis, Google Authenticator…) and enter the six digits it shows.')}</p>
        <div class="totp-qr">${s.qr}</div><details><summary>${T('Zadat ručně', 'Enter by hand')}</summary>${codeBlock(s.secret)}</details>
        <div class="otp" id="setupOtp"><input inputmode="numeric" autocomplete="one-time-code" maxlength="8" aria-label="${T('Kód z aplikace', 'Code from the app')}"><span aria-hidden="true"><i></i><i></i><i></i><b></b><i></i><i></i><i></i></span></div></div>`,
      onOpen: form => { form._otp = OtpField($('#setupOtp'), null); form._otp.focus(); },
      onSubmit: async (f, form) => {
        let r;
        try { r = await api('/api/account/totp/enable', { json: { code: form._otp.value() } }); } catch (e) { form._otp.clear(); form._otp.bad(); form._otp.focus(); throw new Error(loginError(e)); }
        modal({ title: T('Uložte si záložní kódy', 'Save your recovery codes'), close: T('Mám je uložené', 'I have saved them'),
          body: `<div class="form"><div class="note warn">${T('Každý kód nahradí telefon jednou. Znovu už je neuvidíte.', 'Each code replaces the phone once. You will not see them again.')}</div><ul class="recovery">${r.recovery_codes.map(c => `<li>${c}</li>`).join('')}</ul>
            <button type="button" class="btn" id="recCopy">${icon('copy')}${T('Kopírovat všechny', 'Copy all')}</button></div>`,
          onOpen: d => { $('#recCopy', d).onclick = () => (navigator.clipboard ? navigator.clipboard.writeText(r.recovery_codes.join('\n')) : Promise.reject()).then(() => toast(T('Zkopírováno', 'Copied')), () => toast(T('Kódy označte a zkopírujte ručně', 'Select the codes and copy them by hand'), 'err')); } });
        return false;
      },
    });
  },
  accTotpOff() {
    modal({ title: T('Vypnout ověření ve dvou krocích', 'Turn off two-step verification'), danger: true, submit: T('Vypnout', 'Turn off'), body: `<div class="form"><p>${T('K přihlášení pak bude stačit heslo.', 'The password alone will be enough to sign in.')}</p>${passwordField()}</div>`,
      onSubmit: async f => { await api('/api/account/totp/disable', { json: { password: f.get('password') } }); toast(T('Vypnuto', 'Turned off')); } });
  },
  accKeyAdd() {
    modal({ title: T('Přidat přístupový klíč', 'Add a passkey'), submit: T('Pokračovat', 'Continue'), body: `<div class="form"><label>${T('Název', 'Name')}<input name="name" maxlength="60" value="Bitwarden" required></label>${passwordField()}<p class="hint">${T('Prohlížeč pak nabídne, kam klíč uložit.', 'The browser then offers where to keep the key.')}</p></div>`,
      onSubmit: async f => {
        const begun = await api('/api/account/passkeys/begin', { json: { password: f.get('password') } });
        let response;
        try { response = await Passkey.create(begun.options); } catch (e) { throw new Error(e.name === 'InvalidStateError' ? T('Tenhle klíč už je přidaný.', 'This passkey is added already.') : loginError(e)); }
        await api('/api/account/passkeys', { json: { key: begun.key, name: f.get('name'), response } });
        S.passkeys = true;
        toast(T('Klíč přidán. Příště se přihlásíte bez hesla.', 'Passkey added. Next time you sign in without the password.'));
      } });
  },
  async accKeyDel(b) {
    if (!await confirmBox(T(`Odebrat klíč ${esc(b.dataset.name)}?`, `Remove the passkey ${esc(b.dataset.name)}?`), { submit: T('Odebrat', 'Remove') })) return;
    await api('/api/account/passkeys/' + b.dataset.id, { method: 'DELETE' });
    toast(T('Klíč odebrán', 'Passkey removed'));
  },
});

// ------------------------------------------------------------------ quick search (Ctrl/⌘ K or /): show an item, open a page, do something

const norm = v => String(v ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function paletteItems() {
  const showNow = o => async () => { await api('/api/v6/player/control', { json: o }); toast(T('Zobrazuji na obrazovce', 'Showing on the screen')); render(); };
  const page = h => () => { location.hash = h; };
  return [
    ...S.options.map(o => ({ group: T('Zobrazit na obrazovce', 'Show on the screen'), icon: o.type === 'collection' ? 'grid' : 'play', label: o.name + (o.type === 'collection' ? ` (${o.count})` : ''),
      run: showNow(o.type === 'collection' ? { action: 'show_collection', collection_id: o.id } : { action: 'show', item_id: o.id }) })),
    ...NAV.map(([v, ic, cs, en]) => ({ group: T('Stránky', 'Pages'), icon: ic, label: T(cs, en), run: page('#/' + v) })),
    ...NOTIFY_TABS.map(([v, cs, en]) => ({ group: T('Stránky', 'Pages'), icon: 'bell', label: `${T('Oznámení', 'Notifications')} › ${T(cs, en)}`, run: page('#/notify/' + v) })),
    ...[['next', 'Další položka', 'Next item', showNow({ action: 'next' })], ['restart', 'Restart přehrávače', 'Restart player', ACT.restartPlayer], ['bell', 'Poslat testovací oznámení', 'Send a test notification', ACT.ntfTest],
      ['widget', 'Stálé widgety', 'Permanent widgets', async () => { S.layout = (await api('/api/player/settings')).layout || {}; ACT.zones(); }], ['shield', 'Účet a zabezpečení', 'Account and security', ACT.account],
      ['moon', 'Světlý / tmavý vzhled', 'Light / dark look', () => $('#themeBtn').click()], ['help', 'Nápověda', 'Help', ACT.help]].map(([ic, cs, en, run]) => ({ group: T('Akce', 'Actions'), icon: ic, label: T(cs, en), run })),
  ];
}
ACT.palette = async () => {
  closeMenus();
  if (!S.options.length) await loadPlayer().catch(() => {});
  let box = $('#palette');
  if (!box) { box = document.createElement('div'); box.id = 'palette'; box.className = 'palette'; document.body.append(box); box.onmousedown = e => { if (e.target === box) box.hidden = true; }; }
  const all = paletteItems();
  let list = [], at = 0;
  box.innerHTML = `<div class="palette-box" role="dialog" aria-label="${T('Hledat', 'Search')}"><label class="palette-search">${icon('search')}<input placeholder="${T('Co ukázat nebo otevřít?', 'What to show or open?')}" autocomplete="off" spellcheck="false"><kbd>esc</kbd></label><div class="palette-list"></div></div>`;
  const q = $('input', box), out = $('.palette-list', box);
  const mark = i => { at = (i + list.length) % (list.length || 1); $$('.pi', out).forEach((x, n) => { x.classList.toggle('active', n === at); if (n === at) x.scrollIntoView({ block: 'nearest' }); }); };
  const draw = () => {
    const words = norm(q.value).split(/\s+/).filter(Boolean), seen = {};
    list = all.filter(x => words.every(w => norm(x.label).includes(w)) && (seen[x.group] = (seen[x.group] || 0) + 1) <= (words.length ? 12 : 6));
    out.innerHTML = list.map((x, i) => `${i && list[i - 1].group === x.group ? '' : `<h3>${x.group}</h3>`}<button type="button" class="pi" data-i="${i}">${icon(x.icon)}<span>${esc(x.label)}</span></button>`).join('') || `<div class="palette-empty">${T('Nic takového tu není.', 'Nothing like that here.')}</div>`;
    mark(0);
  };
  const run = i => { box.hidden = true; if (list[i]) Promise.resolve(list[i].run()).catch(fail); };
  out.onmousemove = e => { const b = e.target.closest('.pi'); if (b && Number(b.dataset.i) !== at) mark(Number(b.dataset.i)); };
  out.onclick = e => { const b = e.target.closest('.pi'); if (b) run(Number(b.dataset.i)); };
  q.oninput = draw;
  q.onkeydown = e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); mark(at + (e.key === 'ArrowDown' ? 1 : -1)); }
    else if (e.key === 'Enter') { e.preventDefault(); run(at); } else if (e.key === 'Escape') { e.preventDefault(); box.hidden = true; }
  };
  box.hidden = false;
  draw();
  q.focus();
};
document.addEventListener('keydown', e => {
  if ($('#app').hidden || dlg().open) return;
  const typing = e.target.closest && e.target.closest('input, textarea, select, [contenteditable]');
  if (((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') || (e.key === '/' && !typing)) { e.preventDefault(); const p = $('#palette'); if (p && !p.hidden) p.hidden = true; else ACT.palette(); }
});

(async function boot() {
  applyTheme();
  applyStatic();
  try { await api('/api/me'); await showApp(); } catch (e) { await showLogin(); }
})();
