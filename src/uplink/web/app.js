// Toad Uplink pack 14 screen: the app's whole window as a web page inside the app (WebView2). The app sends what to
// show (the same models its old screen drew, and the window's own state); this page draws it and tells the app
// what was pressed. Nothing here talks to the internet: the pictures and 3D models come from the app's own folders.
// Our own code.
import { setLowPower } from './holo.js';
import { esc, stc, act, setHTML, dot, tip, btn, arr } from './util.js';
import * as P from './panels.js';
import { renderPage, afterLayout, LIVE, nameOf, kept, modelArrived, busyHolos, cardName } from './pages.js';
import { initRadio, radioFoot, radioUi, radioDeck } from './radio.js';   // the RADIO (to-do 15, 2026-12-07; radioDeck = to-do 21)
import { localAct, LOCAL } from './ops.js';   // pack 17: picks the page makes by itself (CALLOUTS' SEND TO, the op on the card)

const q = new URLSearchParams(location.search);
const wv = window.chrome && window.chrome.webview;
export const S = window.S = { m: {}, ui: {}, scale: 1, wide: false, dev: q.has('dev') && !wv };
const $ = id => document.getElementById(id);
const $top = $('top'), $strips = $('strips'), $page = $('page'), $foot = $('foot');

// ---------------------------------------------------------------- to and from the app
const ALWAYS = new Set(['unlock', 'ready', 'typing', 'model', 'error', 'settled', 'lockpress', 'vis', 'radiodeck']);   // (radiodeck: to-do 21, not a press)
let devAct = null;
export function send(a, arg) {
  if (S.ui.locked && !ALWAYS.has(a)) { lockedPress(); return; }
  const msg = { act: a, arg: arg === undefined ? null : arg };
  if (wv) wv.postMessage(msg);
  else if (devAct) devAct(msg);
  else console.log('send ' + JSON.stringify(msg));
}
// (pack 21, to-do 14) a finger on the page while the app fills the XENEON EDGE: the app hears "down" when the first
// finger lands and "up" when the last one lifts, and gives the game its mouse pointer back. Straight to the app, never
// a press (COCKPIT LOCK too). A finger that starts the page scrolling cancels its pointer: then the lift is the touch
// event's end, so the pointer goes back after the scroll, not halfway. (The touch events come even where the page
// says it has none, 'ontouchstart' in window = false: the first touchstart proves they do.)
{
  const fingers = new Set();
  let touchEv = false;
  let down = false;
  const word = d => {
    if (d === down) return;
    if (d && !S.ui.xeneon) return;
    down = d;
    if (wv) wv.postMessage({ act: 'touch', arg: d ? 'down' : 'up' });
  };
  const isFinger = e => e.pointerType === 'touch' || e.pointerType === 'pen';
  const opt = { capture: true, passive: true };
  window.addEventListener('pointerdown', e => { if (isFinger(e)) { fingers.add(e.pointerId); word(true); } }, opt);
  window.addEventListener('pointerup', e => { if (isFinger(e)) { fingers.delete(e.pointerId); if (!fingers.size) word(false); } }, opt);
  window.addEventListener('pointercancel', e => { if (isFinger(e)) { fingers.delete(e.pointerId); if (!fingers.size && !touchEv) word(false); } }, opt);
  const end = e => { if (!e.touches.length) { fingers.clear(); word(false); } };
  window.addEventListener('touchstart', () => { touchEv = true; }, opt);
  window.addEventListener('touchend', end, opt);
  window.addEventListener('touchcancel', end, opt);
}
function onMsg(d) {
  if (typeof d === 'string') { try { d = JSON.parse(d); } catch { return; } }
  if (!d) return;
  if (d.t === 'm') Object.assign(S.m, d.m || {});
  else if (d.t === 'ui') S.ui = d.full ? (d.ui || {}) : Object.assign(S.ui, d.ui || {});
  else if (d.t === 'all') { S.m = d.m || {}; S.ui = d.ui || {}; S.got = true; }
  else if (d.t === 'low') setLowPower(!!d.on);
  else if (d.t === 'model') modelArrived(d.key);
  else if (d.t === 'code') setLinkCode(d.code || '', true);
  else if (d.t === 'clearcode') { const n = d.box === 'fcode' ? 'fcode' : 'code'; const b = kept(n, () => makeKeep(n)); if (b && b.clear) b.clear(); }
  else if (d.t === 'radio') radioDeck(d);       // (to-do 21: a word from the owner's Stream Deck for the radio)
  queue();
}
if (wv) wv.addEventListener('message', e => onMsg(e.data));
// (to-do 28: tucked into the tray, the page counts as hidden and holo.js draws nothing; the app logs each change)
document.addEventListener('visibilitychange', () => send('vis', document.visibilityState));
window.addEventListener('error', e => { try { send('error', String(e.message || e.error || 'error') + ' @' + (e.filename || '').split('/').pop() + ':' + e.lineno); } catch { /* ignore */ } });

// where the app keeps the 3D models and the gear pictures (its own folders, mapped to these names by the app)
let modelUrl = (kind, key) => (S.ui.modelBase || 'https://models.toad.local/') + (kind === 'ship' ? `ships/${key}.thm` : 'pilot/pilot.glb');
let picUrl = id => (S.ui.picBase === '' ? '' : (S.ui.picBase || 'https://pics.toad.local/') + id + '.png');
let figureItems = p => arr(p._fig).filter(f => f && f.path).map(f => ({ url: (S.ui.modelBase || 'https://models.toad.local/') + f.path, hide: f.hide || [] }));
// (to-do 24) the figure in your own kit, standing the way the game has you stand: a 'posed:' spec for holo.js
// (figpose.js), '' when the app sends no pose. The posable pieces come from the Spacetoads server (models\pilot\rig,
// same names as the worn pieces); the helmet goes on the head, or on the hip hook when it hangs there; what's in
// the right hand goes by its game class. n = how many models have come in (a new one = posed again).
let posedFigure = (p, n) => {
  if (!p || !p._pose) return '';
  const base = S.ui.modelBase || 'https://models.toad.local/';
  const rig = nm => base + 'pilot/rig/' + nm + '.glb';
  const pieces = [];
  let helmet = '', helmetAt = '';
  for (const f of arr(p._fig)) {
    const nm = f && (f.want || (String(f.path || '').match(/([a-z0-9_]+)\.glb$/) || [])[1]);
    if (!nm) continue;
    if (f.slot === 'HELMET') { helmet = rig(nm); helmetAt = 'head'; } else pieces.push({ url: rig(nm), hide: f.parts || f.hide || [] });
  }
  if (!helmet && p._pose.hip) { helmet = rig(p._pose.hip); helmetAt = 'hip'; }
  return 'posed:' + JSON.stringify({ body: rig('pilot_body'), pieces, helmet, helmetAt, heldCls: p._pose.held || '', gearBase: base + 'gear/', n: n || 0 });
};

// ---------------------------------------------------------------- size: the whole screen grows and shrinks with the window
function scaleRoot() {
  const W = window.innerWidth, H = window.innerHeight;
  // (a card window is sized for its one card: it grows from a smaller base)
  const cw = !!(S.ui && S.ui.card);
  // (to-do 14, owner 2026-12-08: filling the XENEON EDGE strip (14.5", 720 screen pixels tall, ~183 an inch) the page
  //  has its own size, from the strip's short side: 720 tall = 2, so the smallest words (0.75rem) come out 24 screen
  //  pixels (~9-point print) and the smallest keys ~66 (9 mm). In page pixels, so Windows' scaling changes nothing:
  //  at 125% the page is 576 tall and gets 1.6. The pages then lay their panels out in one sliding row: pages.js STRIP)
  const strip = !!(S.ui && S.ui.xeneon && !S.ui.pop && !cw);
  const s = strip ? Math.max(1, Math.min(2.25, Math.min(W, H) / 360))
    : Math.max(0.55, Math.min(2, Math.min(W / (cw ? 760 : 1600), H / (cw ? 480 : 900))));
  S.strip = strip;
  if (Math.abs(s - S.scale) > 0.001) { S.scale = s; document.documentElement.style.fontSize = (16 * s).toFixed(3) + 'px'; }
  S.wide = !strip && (W / s) >= 2150 && W >= 2.6 * H;
}

// ---------------------------------------------------------------- the header
const DEF_TABS = [['cockpit', 'COCKPIT', 'Everything at once: your ship, you, your contracts and your party'],
  ['ship', 'FLIGHT', 'Flying: speed, altitude, heading, fuel, boost, power and your ship controls'],
  ['onfoot', 'ON FOOT', 'You on foot: health, vitals, gear, status, the event log and your party'],
  ['ground', 'GROUND', 'Driving: speed, heading, fuel, power and controls for ground vehicles'],
  ['mfd', 'MFD', 'Four ship screens side by side: self status, power, configuration and weapons'],
  ['social', 'SOCIAL', 'Your party and squads, help calls, groups looking for people, friends online'],
  ['ops', 'OPS', "The next 7 days of ops: GOING / MAYBE / CAN'T, each op's card and its ASOP sign-ups"],
  ['calls', 'HELP CALLS', 'Open help calls: who needs help, where, and ON MY WAY'],
  ['contracts', 'CONTRACTS', 'Your contracts, over the right of the page'],
  ['settings', 'SETTINGS', 'Your ASOP sign-in, your help key, game words, live data, radio, updates and socials']];
const TOOL_ORDER = ['BAuto', 'BPin', 'BLock', 'BEdit', 'BPop', 'BScreen'];
const linkOn = () => !!(S.ui.linkPage && S.ui.linkPage.on);
const openCalls = () => arr(S.m.calls && S.m.calls.calls);
function headerHTML() {
  const ui = S.ui;
  const nCalls = openCalls().filter(c => !c.answered).length;
  const nContracts = arr((S.m.contracts || {}).rows).filter(r => r.state === 'green').length;   // (Toad's tab number: contracts on)
  // (pack 17: OPS only while the server sends an ops calendar)
  const opsOn = !!(S.m.ops && S.m.ops.on);
  const tabList = (ui.tabs || DEF_TABS.map(([key, label, t]) => ({ key, label, tip: t }))).filter(t => (t.key !== 'ops' || opsOn) && !(S.strip && t.key === 'calls'));   // (the strip: HELP CALLS is a blade, owner 2026-12-09)
  // (a page key's number: open help calls in red, active contracts in mint)
  const tabHTML = t => {
    const pg = S.strip && ui.page === 'calls' ? 'cockpit' : (ui.page || 'cockpit');
    const on = t.key === 'contracts' ? !!ui.drawer : (t.key === pg && !linkOn());
    const n = t.key === 'calls' ? (t.n ?? nCalls) : t.key === 'contracts' ? (t.n ?? nContracts) : t.n;
    const alert = t.key === 'calls' ? (t.alert ?? nCalls > 0) : t.alert;
    return `<button class="tab${on ? ' on' : ''}${alert ? ' alert' : ''}"${act('page', t.key)}${tip(t.tip)}>${esc(t.label)}${n ? `<span class="n${t.key === 'contracts' ? ' ok' : ''}">${n}</span>` : ''}</button>`;
  };
  // (the header's name: SPACETOADS UPLINK + the pack you're on, or DEMO in amber while the demo's made-up data shows)
  const mode = ui.demo ? '<span class="pk demo">DEMO</span>' : (ui.version ? `<span class="pk">${esc(ui.version)}</span>` : '');
  const brand = `<div class="brand"><img class="ttl" src="img/uplink-title.png" alt="SPACETOADS UPLINK">${mode}</div>`;
  // a POP OUT window: its page's name and the CONTRACTS drawer (as the old HUD line)
  if (ui.pop && ui.card) return `<div class="row">${brand}<div class="popname">${esc(cardName(ui))}</div></div>`;
  if (ui.pop) {
    const pg = ui.page || 'cockpit';
    const lab = (tabList.find(t => t.key === pg) || { label: '' }).label;
    const ct = tabList.find(t => t.key === 'contracts');
    return `<div class="row">${brand}<div class="popname">${esc(lab)}</div><nav class="tabs">${ct ? tabHTML(ct) : ''}</nav></div>`;
  }
  const tabs = tabList.map(tabHTML).join('');
  const lights = arr(ui.lights).map(l => `<div class="light ${stc(l.state)}"${act('light', l.key)}${tip(l.tip)}>${dot(l.state)}<div><i>${esc(l.label)}</i><b>${esc(l.text)}</b></div></div>`).join('');
  // (the window keys in two short rows: AUTO, PIN, LOCK over EDIT, POP OUT, SCREEN; lit in their own colour)
  const tools = [...arr(ui.tools)].sort((a, b) => TOOL_ORDER.indexOf(a.key) - TOOL_ORDER.indexOf(b.key)).map(t => `<button class="tool${t.state ? ' ' + stc(t.state) : ''}${t.on ? ' on' : ''}${t.off ? ' off' : ''}"${act('tool', t.key)}${t.key === 'BLock' ? ' data-always="1"' : ''}${tip(t.tip)}>${esc(t.text)}</button>`).join('');
  return `<div class="row">${brand}<nav class="tabs">${tabs}</nav><div class="lights">${lights}</div><div class="tools">${tools}</div></div><div class="row2"><nav class="tabs">${tabs}</nav></div>`;
}
// (one row when everything fits, else the page keys get a row of their own: measured after every draw)
function fitHeader() {
  const row = $top.firstElementChild;
  if (!row) return;
  if (S.ui.pop) { $top.classList.remove('two'); return; }
  // (the XENEON EDGE strip: always two rows, the page keys a row of their own)
  if (S.strip) { $top.classList.add('two'); return; }
  const was = $top.classList.contains('two');
  $top.classList.remove('two');
  const two = row.scrollWidth > row.clientWidth + 1;
  $top.classList.toggle('two', two);
  return two !== was;
}

// ---------------------------------------------------------------- the strips under the header (banner, update, help calls, edit, game words, note)
function strip(s, extraCls = '') {
  if (!s || !(s.text || s.head)) return '';
  const st = s.state || 'green';
  const btns = (s.btns || (s.btn ? [s.btn] : [])).map(b => btn(b.label, b.act || 'btn', b.arg ?? b.key, { cls: (b.main ? 'main ' : '') + 'sm', st: b.state || st, tip: b.tip })).join('');
  const x = s.close ? `<button class="x"${act(s.close, null)}${tip('Close')}>&#10005;</button>` : '';
  // (to-do 40: the update's bar, under its words, while it downloads and installs)
  const bar = Number.isFinite(s.pct) && s.pct >= 0 ? `<div class="upbar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.min(100, Math.round(s.pct))}"><i style="width:${Math.min(100, Math.max(0, s.pct))}%"></i></div>` : '';
  return `<div class="strip ${stc(st)} ${extraCls}"><span class="sh">${dot(st)}${esc(s.head || '')}</span><div class="sb">${esc(s.text || '')}${bar}</div>${btns ? `<div class="btns">${btns}</div>` : ''}${x}</div>`;
}
function stripsHTML(page) {
  const ui = S.ui, out = [];
  if (ui.card) return ui.note && ui.note.text ? `<div class="note ${stc(ui.note.state || 'green')}">${dot(ui.note.state || 'green')}<span>${esc(ui.note.text)}</span><button class="x"${act('note-x', null)}${tip('Close')}>&#10005;</button></div>` : '';
  out.push(strip(ui.banner));
  out.push(strip(ui.xetouch));   // (to-do 49: Windows sends the XENEON EDGE's taps to another screen: FIX TOUCH)
  if (!linkOn()) out.push(strip(ui.update));
  const cl = openCalls();
  // (not on the XENEON EDGE strip: there open help calls are a red CALLS blade, pages.js, so pages keep the full height)
  if (cl.length && !['cockpit', 'social', 'calls'].includes(page) && !linkOn() && !S.strip) out.push(P.callsStrip(cl.slice(0, 3), Math.max(0, cl.length - 3)));
  if (ui.edit && LIVE.includes(page) && !linkOn()) {
    const hid = arr(ui.hidden);
    const shows = hid.map(id => ({ label: 'Show ' + nameOf(id), act: 'show', arg: id, state: 'amber' }));
    out.push(strip({ head: 'EDITING PANELS', text: ui.editText || 'HIDE takes a panel off this page. SHOW puts it back.', state: 'amber', btns: [...shows, { label: 'Done', key: 'BEditDone', main: true, state: 'amber' }] }));
  }
  if (!linkOn()) out.push(strip(ui.words));
  if (ui.note && ui.note.text) out.push(`<div class="note ${stc(ui.note.state || 'green')}">${dot(ui.note.state || 'green')}<span>${esc(ui.note.text)}</span><button class="x"${act('note-x', null)}${tip('Close')}>&#10005;</button></div>`);
  return out.join('');
}

// ---------------------------------------------------------------- the status bar at the bottom
function footHTML() {
  const b = S.m.bar;
  if (!b) return `<span class="st grey">${dot('grey')}WAITING FOR THE GAME</span>${radioFoot()}`;
  const chips = arr(b.chips).map(c => `<i class="${c.state === 'grey' ? '' : stc(c.state) === 'ok' ? 'green' : stc(c.state)}${c.flash ? ' flash' : ''}">${esc(c.text)}</i>`).join('');
  const where = arr(b.right).map((r, i) => i === 0 ? `<b>${esc(r)}</b>` : esc(r)).join('<s>|</s>');
  return `<span class="st ${stc(b.sumState || b.state)}">${dot(b.sumState || b.state)}${esc(b.summary || '')}</span><span class="warn">${chips}</span>${radioFoot()}<span class="where">${where}</span>`;
}

// ---------------------------------------------------------------- boxes you type in (kept while the page redraws)
// (to-do 73: the same boxes for a FRIEND code: 8 letters, split 4-4, Enter / SEND = a friend request)
const CODE_KIND = {
  code: { n: 6, split: 3, label: 'Party code', head: 'PARTY CODE', go: 'JOIN', send: c => send('soc', { act: 'join', code: c }) },
  fcode: { n: 8, split: 4, label: 'Friend code', head: 'FRIEND CODE', go: 'SEND', send: c => send('fadd', { code: c }) },
};
function makeKeep(name) {
  if (CODE_KIND[name]) {
    const K = CODE_KIND[name], last = K.n - 1;
    const box = document.createElement('div');
    box.className = 'codebox' + (name === 'fcode' ? ' fcodebox' : '');
    const ins = [];
    for (let i = 0; i < K.n; i++) {
      if (i === K.split) { const d = document.createElement('i'); d.className = 'dash'; d.textContent = '–'; box.appendChild(d); }
      const inp = document.createElement('input');
      inp.maxLength = 1; inp.spellcheck = false; inp.autocomplete = 'off';
      inp.setAttribute('aria-label', K.label + ', letter ' + (i + 1));
      ins.push(inp); box.appendChild(inp);
    }
    const fill = (from, text) => { const t = text.toUpperCase().replace(/[^A-Z0-9]/g, ''); let k = from; for (const ch of t) { if (k > last) break; ins[k++].value = ch; } ins[Math.min(k, last)].focus(); };
    ins.forEach((inp, i) => {
      inp.addEventListener('input', () => { const v = inp.value; inp.value = ''; if (v) fill(i, v); });
      inp.addEventListener('keydown', e => {
        if (e.key === 'Backspace' && !inp.value && i > 0) { ins[i - 1].value = ''; ins[i - 1].focus(); e.preventDefault(); }
        else if (e.key === 'ArrowLeft' && i > 0) ins[i - 1].focus();
        else if (e.key === 'ArrowRight' && i < last) ins[i + 1].focus();
        else if (e.key === 'Enter') K.send(box.read());
      });
      inp.addEventListener('paste', e => { e.preventDefault(); fill(i, (e.clipboardData && e.clipboardData.getData('text')) || ''); });
      inp.addEventListener('focus', () => send('typing', true));
      inp.addEventListener('blur', () => setTimeout(() => { if (!box.contains(document.activeElement)) send('typing', false); }, 0));
    });
    box.read = () => ins.map(x => x.value).join('');
    box.clear = () => ins.forEach(x => { x.value = ''; });
    // (to-do 49: on the XENEON EDGE a finger on these boxes opens the app's own keys: the game keeps the keyboard)
    const padOpen = e => {
      if (e.pointerType && e.pointerType !== 'touch') return false;
      if (!document.body.classList.contains('xeneon') || S.ui.locked) return false;
      e.preventDefault(); e.stopPropagation();
      codePad(ins, name);
      return true;
    };
    box.addEventListener('pointerdown', padOpen, true);
    box.addEventListener('touchstart', e => { if (document.body.classList.contains('xeneon')) e.preventDefault(); }, { passive: false, capture: true });
    return kept(name, () => box);
  }
  if (name === 'linkcode') {
    const inp = document.createElement('input');
    inp.className = 'lcode'; inp.maxLength = 14; inp.spellcheck = false; inp.autocomplete = 'off'; inp.placeholder = 'PASTE YOUR CODE';
    inp.setAttribute('aria-label', 'Your link code');
    inp.addEventListener('input', () => { const v = inp.value.toUpperCase(); if (v !== inp.value) inp.value = v; send('linktype', v); });
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') send('btn', 'BDoLink'); });
    inp.addEventListener('focus', () => send('typing', true));
    inp.addEventListener('blur', () => send('typing', false));
    return kept('linkcode', () => inp);
  }
  if (name === 'gnote') {   // (item 61: a group's note, 50 letters; it takes your group's note again each time that is posted)
    const inp = document.createElement('input');
    inp.className = 'gnote-in'; inp.maxLength = 50; inp.spellcheck = false; inp.autocomplete = 'off'; inp.placeholder = 'A NOTE (OPTIONAL)';
    inp.setAttribute('aria-label', 'A note for your group, 50 letters at most');
    inp.addEventListener('focus', () => send('typing', true));
    inp.addEventListener('blur', () => send('typing', false));
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') { const b = document.querySelector('[data-act="gpost"]'); if (b && !b.disabled) b.click(); } });
    inp.sync = d => { if (d.nfor !== inp.dataset.nfor) { inp.dataset.nfor = d.nfor; inp.value = d.note || ''; } };
    return kept('gnote', () => inp);
  }
  return null;
}
const typedCode = () => { const b = kept('code', () => makeKeep('code')); return b.read ? b.read() : ''; };
// (to-do 49) the code keys: the party code's 32 letters and numbers, DELETE, JOIN, CLOSE; nothing takes the keyboard
const CODE_KEYS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const pads = {};
function codePad(ins, kind = 'code') {
  const K = CODE_KIND[kind] || CODE_KIND.code;
  for (const k in pads) if (k !== kind) pads[k].el.hidden = true;
  if (pads[kind]) { pads[kind].show(); return; }
  const el = document.createElement('div');
  el.className = 'cpad' + (kind === 'fcode' ? ' cp-f' : '');
  el.innerHTML = `<div class="cp-hd"><span>${K.head}</span><b class="cp-code"></b></div>`
    + `<div class="cp-keys">${[...CODE_KEYS].map(c => `<button type="button" data-k="${c}">${c}</button>`).join('')}</div>`
    + `<div class="cp-side"><button type="button" data-k="del">DELETE</button><button type="button" class="main" data-k="join">${K.go}</button><button type="button" data-k="close">CLOSE</button></div>`;
  const show = () => {
    const v = ins.map(x => x.value || '·');
    el.querySelector('.cp-code').textContent = v.slice(0, K.split).join(' ') + '  –  ' + v.slice(K.split).join(' ');
    el.querySelector('[data-k="join"]').disabled = ins.some(x => !x.value);
    el.hidden = false;
  };
  el.addEventListener('pointerdown', e => e.preventDefault());
  el.addEventListener('click', e => {
    const b = e.target.closest('button[data-k]');
    if (!b || b.disabled) return;
    const k = b.dataset.k;
    if (k === 'close') { el.hidden = true; return; }
    if (k === 'del') { const i = ins.map(x => !!x.value).lastIndexOf(true); if (i >= 0) ins[i].value = ''; }
    else if (k === 'join') { K.send(ins.map(x => x.value).join('')); el.hidden = true; return; }
    else { const i = ins.findIndex(x => !x.value); if (i >= 0) ins[i].value = k; }
    show();
  });
  document.body.appendChild(el);
  // (the boxes gone from the screen - another page, or joined - = the keys go too)
  setInterval(() => { if (!el.hidden && !ins[0].isConnected) el.hidden = true; }, 1000);
  pads[kind] = { el, show };
  show();
}
// (a code the app found on the clipboard goes in even while the box has the keyboard)
function setLinkCode(c, force) { const i = kept('linkcode', () => makeKeep('linkcode')); if ((force || document.activeElement !== i) && i.value !== c) i.value = c; }

// ---------------------------------------------------------------- presses
document.addEventListener('click', e => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const a = el.dataset.act;
  let arg = null;
  if (el.dataset.arg !== undefined) { try { arg = JSON.parse(el.dataset.arg); } catch { arg = el.dataset.arg; } }
  if (a === 'tool' && arg === 'BLock' && S.ui.locked) return;   // (unlock = hold or right-click)
  if (a === 'soc' && arg && arg.act === 'join') arg = Object.assign({}, arg, { code: typedCode() });
  // (to-do 73: SEND REQUEST takes the typed friend code; NEW CODE and a friend's ✕ need a second press within 4 s)
  if (a === 'fadd' && !S.ui.locked) { const b = kept('fcode', () => makeKeep('fcode')); arg = { code: b && b.read ? b.read() : '' }; }
  // (item 61: POST IT takes the typed note; CLOSE your group needs a second press within 4 s, like NEW CODE)
  if (a === 'gpost' && !S.ui.locked) { const n = kept('gnote', () => makeKeep('gnote')); arg = { note: n ? n.value.trim().slice(0, 50) : '' }; }
  if ((a === 'fnew' || a === 'fremove' || a === 'gclose') && arg && arg.sure && !S.ui.locked) {
    const k = a + ':' + (arg.ref || ''), s = window.__fSure;
    if (!(s && s.k === k && s.t > Date.now())) { window.__fSure = { k, t: Date.now() + 4000 }; queue(); setTimeout(queue, 4100); return; }
    window.__fSure = null; arg = Object.assign({}, arg, { sure: 'yes' });
  }
  // (the strip has no HELP CALLS page: a press that would go there opens this page's HELP CALLS blade instead)
  if (!S.ui.locked && S.strip && a === 'page' && arg === 'calls') {
    let pg = S.ui.page || 'cockpit';
    if (pg === 'calls') pg = 'cockpit';
    if (pg === 'ops' && !(S.m.ops && S.m.ops.on)) pg = 'social';
    LOCAL.socPop = pg === 'social' ? 'calls' : pg + ':calls';
    queue(); return;
  }
  // (to-do 49: on the strip the party's boxes are cards on the page, pressable by touch while the game keeps the front:
  //  INVITE = the FRIENDS card (each friend's Invite), SQUADS & LEAD = the PARTY card (a member's tools under their row),
  //  LEAVE = SURE? LEAVE, a second press within 4 s)
  if (S.strip && !S.ui.locked && a === 'soc' && arg && (arg.act === 'invite' || arg.act === 'tools')) {
    if ((S.ui.page || '') !== 'social') send('page', 'social');
    LOCAL.socPop = arg.act === 'invite' ? 'friends' : 'party';
    queue(); return;
  }
  if (S.strip && !S.ui.locked && a === 'soc' && arg && arg.act === 'leave') {
    if ((window.__leaveSure || 0) > Date.now()) { window.__leaveSure = 0; send('soc', { act: 'leave', sure: 'yes' }); queue(); return; }
    window.__leaveSure = Date.now() + 4000;
    queue(); setTimeout(queue, 4100); return;
  }
  // (to-do 70: END PARTY asks on the page on every screen: SURE? END PARTY, a second press within 4 s)
  if (!S.ui.locked && a === 'soc' && arg && arg.act === 'end') {
    if ((window.__endSure || 0) > Date.now()) { window.__endSure = 0; send('soc', { act: 'end', sure: 'yes' }); queue(); return; }
    window.__endSure = Date.now() + 4000;
    queue(); setTimeout(queue, 4100); return;
  }
  if (!S.ui.locked && localAct(a, arg)) { queue(); return; }
  send(a, arg);
});
// (to-do 71) the party leader drags a name onto a squad: with the mouse press and move; with a finger hold it a
// moment first (a quick swipe still scrolls the list). While dragging, a bar of every squad (A-F with a server that
// takes six, and NONE) sits over the top of that panel; the squads in the list take a drop too. A drop on their own
// squad, or anywhere else, does nothing. Then the same squad change as the squad keys under a picked name.
{
  const HOLD = 350, SLOP = 8;
  let d = null, swallow = 0;
  const letters = () => P.sqLetters(S.m.squads && S.m.squads.party);
  const target = (x, y) => { const el = document.elementFromPoint(x, y); const t = el && el.closest && el.closest('[data-sqdrop]'); return t ? t.dataset.sqdrop : null; };
  const lit = t => { for (const el of document.querySelectorAll('[data-sqdrop]')) el.classList.toggle('over', t !== null && el.dataset.sqdrop === t); };
  function start(row, x, y, touch) {
    if (S.ui.locked) return;
    let info = null;
    try { info = JSON.parse(row.dataset.drag); } catch { return; }
    if (!info || !info.ref) return;
    const pan = row.closest('.panel');
    d = { info, row, rect: (pan || row).getBoundingClientRect(), x0: x, y0: y, x, y, on: false, touch, timer: null };
    if (touch) { row.classList.add('holding'); d.timer = setTimeout(begin, HOLD); }
  }
  function begin() {
    if (!d || d.on) return;
    clearTimeout(d.timer); d.timer = null;
    d.on = true;
    d.row.classList.remove('holding'); d.row.classList.add('dragging');
    const g = document.createElement('div');
    g.className = 'sqghost'; g.textContent = d.info.who || '';
    document.body.appendChild(g); d.ghost = g;
    const cur = d.info.sq || '-';
    const b = document.createElement('div');
    b.className = 'sqdropbar';
    b.innerHTML = `<span class="sub">MOVE ${esc(String(d.info.who || '').toUpperCase())} TO</span>` + letters().concat('-').map(s =>
      `<b data-sqdrop="${s}"${s === cur ? ' class="cur"' : ''}>${s === '-' ? 'NONE' : `<i>SQUAD</i>${s}`}</b>`).join('');
    b.style.left = d.rect.left + 'px'; b.style.top = Math.max(0, d.rect.top) + 'px'; b.style.width = d.rect.width + 'px';
    document.body.appendChild(b); d.bar = b;
    move(d.x, d.y);
  }
  function move(x, y) {
    d.x = x; d.y = y;
    if (!d.on) return;
    d.ghost.style.transform = `translate(${x}px, ${y}px)`;
    lit(target(x, y));
  }
  function finish(drop) {
    if (!d) return;
    const k = d;
    d = null;
    clearTimeout(k.timer);
    k.row.classList.remove('holding', 'dragging');
    if (!k.on) return;
    const t = drop ? target(k.x, k.y) : null;
    k.ghost.remove(); k.bar.remove(); lit(null);
    swallow = Date.now() + 500;   // (the click that ends a drag doesn't also pick the name)
    if (t === null) return;
    const sq = t === '-' ? '' : t;
    if (sq !== (k.info.sq || '') && (sq === '' || letters().includes(sq))) send('sq', { tool: 'squad', ref: k.info.ref, who: k.info.who, sq });
  }
  document.addEventListener('click', e => { if (Date.now() < swallow) { swallow = 0; e.stopPropagation(); e.preventDefault(); } }, true);
  // mouse and pen
  document.addEventListener('pointerdown', e => {
    if (e.pointerType === 'touch' || e.button !== 0 || d) return;
    const row = e.target.closest && e.target.closest('[data-drag]');
    if (row && !e.target.closest('button')) start(row, e.clientX, e.clientY, false);
  });
  document.addEventListener('pointermove', e => {
    if (!d || d.touch) return;
    if (!d.on && Math.hypot(e.clientX - d.x0, e.clientY - d.y0) > SLOP) begin();
    move(e.clientX, e.clientY);
  });
  document.addEventListener('pointerup', e => { if (d && !d.touch) finish(true); });
  document.addEventListener('pointercancel', e => { if (d && !d.touch) finish(false); });
  // a finger (touch events: once the drag is on they keep the list from scrolling)
  document.addEventListener('touchstart', e => {
    if (d || e.touches.length !== 1) { if (d) finish(false); return; }
    const row = e.target.closest && e.target.closest('[data-drag]');
    const p = e.touches[0];
    if (row && !e.target.closest('button')) start(row, p.clientX, p.clientY, true);
  }, { passive: true });
  document.addEventListener('touchmove', e => {
    if (!d || !d.touch) return;
    const p = e.touches[0];
    if (!d.on) { if (Math.hypot(p.clientX - d.x0, p.clientY - d.y0) > SLOP) finish(false); return; }
    if (e.cancelable) e.preventDefault();
    move(p.clientX, p.clientY);
  }, { passive: false });
  document.addEventListener('touchend', e => { if (d && d.touch) finish(true); });
  document.addEventListener('touchcancel', e => { if (d && d.touch) finish(false); });
}
// the cockpit lock: every button does nothing; hold the lock key a second (or right-click it) to unlock
let lockT = null, ring = null;
function lockedPress() {
  const t = [...$top.querySelectorAll('.tool[data-act="tool"]')].find(b => b.dataset.arg === '"BLock"');
  if (t) { t.classList.remove('flash'); void t.offsetWidth; t.classList.add('flash'); setTimeout(() => t.classList.remove('flash'), 1200); }
  // (the app says how to unlock, at most every 4 seconds)
  send('lockpress');
}
// boxes you type in while Star Citizen runs: the app lets this window take the keyboard on the press (before
// the box gets it), and the box clicked last gets it back when the window does
let lastInput = null, lastInputAt = 0;
document.addEventListener('pointerdown', e => {
  const t = e.target.closest && e.target.closest('input');
  if (!t || S.ui.locked) return;
  // (to-do 49: a finger on the code boxes on the XENEON EDGE = the app's own keys, the game keeps the keyboard)
  if (e.pointerType === 'touch' && document.body.classList.contains('xeneon') && t.closest('.codebox')) return;
  lastInput = t; lastInputAt = Date.now();
  send('typing', true);
}, true);
window.addEventListener('focus', () => {
  if (lastInput && lastInput.isConnected && Date.now() - lastInputAt < 3000 && document.activeElement !== lastInput) lastInput.focus({ preventScroll: true });
});
document.addEventListener('pointerdown', e => {
  const el = e.target.closest('.tool[data-act="tool"]');
  if (!el || !S.ui.locked || JSON.parse(el.dataset.arg || 'null') !== 'BLock' || e.button !== 0) return;
  ring = document.createElement('div');
  ring.innerHTML = '<svg class="lockring" viewBox="0 0 40 40"><circle cx="20" cy="20" r="18"/></svg>';
  ring = ring.firstElementChild;
  ring.style.left = e.clientX + 'px'; ring.style.top = e.clientY + 'px';
  document.body.appendChild(ring);
  lockT = setTimeout(() => { endHold(); send('unlock'); }, 1000);
});
function endHold() { clearTimeout(lockT); lockT = null; if (ring) { ring.remove(); ring = null; } }
document.addEventListener('pointerup', endHold);
document.addEventListener('pointercancel', endHold);
document.addEventListener('contextmenu', e => {
  e.preventDefault();
  const el = e.target.closest('.tool[data-act="tool"]');
  if (el && S.ui.locked && JSON.parse(el.dataset.arg || 'null') === 'BLock') send('unlock');
});
// (no text picking, no dragging pictures, no browser keys that would leave the screen)
document.addEventListener('dragstart', e => e.preventDefault());
document.addEventListener('keydown', e => {
  if ((e.ctrlKey && ['r', 'p', 's', 'f', 'g', 'u'].includes(e.key.toLowerCase())) || e.key === 'F5' || (e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight'))) e.preventDefault();
});

// ---------------------------------------------------------------- draw
const pageNow = () => (linkOn() ? 'link' : (S.ui.page || 'cockpit'));
let queued = false, lastDrawn = '';
export function queue() { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; render(); }); } }
// CONTRACTS opening / shutting (to-do 4b, owner 2026-12-08): the column grows or shrinks over DRW_MS while the page
// makes room; opening, the panel fades in at its full width, so it slides in from the right; shutting, the old panel
// slides out to the right and fades over the page while the rail comes in. No move with "reduce motion" on.
// (window.__drwPause = true holds each move at its start and window.__drwAt(k) puts it k of the way, for pictures)
const DRW_MS = 180, DRW_EASE = 'cubic-bezier(.2,.75,.25,1)';
function drwBefore() {
  const d = $page.querySelector(':scope > .drw');
  return d ? { open: d.classList.contains('open'), w: d.offsetWidth, el: d } : null;
}
function drwAfter(b) {
  const d = $page.querySelector(':scope > .drw');
  if (!b || !d) return;
  const open = d.classList.contains('open');
  if (open === b.open || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const w = d.offsetWidth, opt = { duration: DRW_MS, easing: DRW_EASE };
  for (const g of $page.querySelectorAll(':scope > .drwghost')) g.remove();
  const runs = [d.animate([{ width: b.w + 'px' }, { width: w + 'px' }], opt)];
  if (open) {
    const lf = d.firstElementChild;
    if (lf) { lf.style.flex = `0 0 ${w}px`; runs.push(lf.animate([{ opacity: 0 }, { opacity: 1 }], opt)); }
  } else {
    const g = b.el;                      // (the old panel, no longer on the page: it slides out over the page)
    g.className = 'drwghost';
    g.style.width = b.w + 'px';
    $page.appendChild(g);
    runs.push(g.animate([{ transform: 'translateX(0)', opacity: 1 }, { transform: `translateX(${b.w - w}px)`, opacity: 0 }], opt));
    runs.push(d.animate([{ opacity: 0 }, { opacity: 0, offset: 0.4 }, { opacity: 1 }], opt));
  }
  if (window.__drwPause) runs.forEach(a => a.pause());
  window.__drwRuns = runs;
  Promise.all(runs.map(a => a.finished)).then(() => {
    if (!open && b.el.parentNode === $page) b.el.remove();
    const lf = d.firstElementChild; if (lf) lf.style.flex = '';
    queue();
  }, () => {});
}
window.__drwAt = k => { for (const a of window.__drwRuns || []) a.currentTime = k * DRW_MS; };

function render() {
  const page = pageNow();
  radioUi();
  const fe = document.activeElement;
  document.body.classList.toggle('locked', !!S.ui.locked);
  document.body.classList.toggle('busy', !!S.ui.busy);
  document.body.classList.toggle('cardwin', !!S.ui.card);
  document.body.classList.toggle('xeneon', !!S.ui.xeneon && !S.ui.pop);   // (to-do 14: filling the XENEON EDGE touch strip: xeneon.css)
  if (!!S.ui.card !== !!S.cardScaled) { S.cardScaled = !!S.ui.card; scaleRoot(); }
  if (!!(S.ui.xeneon && !S.ui.pop && !S.ui.card) !== !!S.strip) scaleRoot();
  setHTML($top, headerHTML());
  fitHeader();
  setHTML($strips, stripsHTML(page));
  const ctx = { m: S.m, ui: S.ui, page, wide: S.wide, strip: !!S.strip, scale: S.scale, send, modelUrl, picUrl, figureItems, posedFigure, makeKeep };
  const drwB = drwBefore();
  // (the XENEON EDGE's sliding row of panels keeps where it was slid to while the page is redrawn)
  const slid = $page.querySelector(':scope > .pg.xrow');
  const slidX = slid && lastDrawn === page ? slid.scrollLeft : 0;
  renderPage($page, ctx);
  const slidNow = $page.querySelector(':scope > .pg.xrow');
  if (slidNow && slidX && slidNow.scrollLeft !== slidX) slidNow.scrollLeft = slidX;
  drwAfter(drwB);
  setHTML($foot, S.ui.card ? '' : footHTML());
  afterLayout($page, ctx);
  if (fe && fe !== document.activeElement && fe.isConnected && fe.tagName === 'INPUT') fe.focus({ preventScroll: true });
  if (S.ui.linkPage && S.ui.linkPage.code !== undefined) setLinkCode(S.ui.linkPage.code);
  // (the link page opening: an empty code box gets the keyboard, as on the old screen)
  if (page === 'link' && lastDrawn !== 'link') {
    const i = kept('linkcode', () => makeKeep('linkcode'));
    if (i && i.isConnected && !i.value) i.focus({ preventScroll: true });
  }
  lastDrawn = page;
  window.__ready = true;
}
window.addEventListener('resize', () => { scaleRoot(); queue(); });
// (the XENEON EDGE's sliding row: a mouse wheel slides it sideways, unless the panel under the pointer scrolls itself)
$page.addEventListener('wheel', e => {
  const row = e.target.closest && e.target.closest('.pg.xrow');
  if (!row || !e.deltaY || e.deltaX || e.ctrlKey) return;
  for (let p = e.target; p && p !== row; p = p.parentElement) if (p.scrollHeight > p.clientHeight + 1 && /(auto|scroll)/.test(getComputedStyle(p).overflowY)) return;
  row.scrollLeft += e.deltaY;
  e.preventDefault();
}, { passive: false });
scaleRoot();
initRadio({ S, send, queue });
// (the system font can arrive after the first draw: measure again then)
if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => queue());
if (document.fonts && document.fonts.addEventListener) document.fonts.addEventListener('loadingdone', () => queue());

// ---------------------------------------------------------------- start: tell the app we're here (it sends everything), or the dev pictures
if (S.dev) {
  import('./dev.js').then(d => d.start({ S, queue, setUrls: o => { if (o.modelUrl) modelUrl = o.modelUrl; if (o.picUrl) picUrl = o.picUrl; if (o.figureItems) figureItems = o.figureItems; if (o.posedFigure) posedFigure = o.posedFigure; }, setAct: f => { devAct = f; } }))
    .catch(e => console.error('dev: ' + e.message));
} else {
  send('ready', { w: window.innerWidth, h: window.innerHeight });
  queue();
  settleWatch();
}
// the app takes its pictures and runs its tests once everything is drawn, the 3D pictures too ("settled": the
// app's state came, the letters are in, no 3D model is still loading; at most 20 seconds)
function settleWatch() {
  const t0 = performance.now();
  let calm = 0;
  const look = () => {
    const fontsIn = !document.fonts || document.fonts.status === 'loaded';
    const still = S.got && fontsIn && !queued && busyHolos() === 0;
    calm = still ? calm + 1 : 0;
    if (calm >= 3 || performance.now() - t0 > 20000) { requestAnimationFrame(() => requestAnimationFrame(() => send('settled'))); return; }
    setTimeout(look, 120);
  };
  look();
}
