// Toad Uplink screen: the MFD tab's four ship screens drawn the way the game's own MFDs look (owner 2026-12-09:
// "theirs look exactly like the game and yours dont" + "use the same font sizes ... for every scenario"; the other
// dashboard's maker OK'd using its look). Each screen: a dark bezel, the screen with its warning lights on top, the
// page in the middle, < NAME > under it. Sizes are the reference's own pixels on a 2560x720 screen (mfdgame.css --u).
// Every press is one of ours (the same ids as mfdctl.js): 'tg:<system>', 'pip:<wpn|thr|shd|cool>:<up|down|max>',
// 'pip:reset', 'repair', 'tl:<control>', 'wg:<1-4>'; a control with no keyboard key yet is drawn and says so.
import { esc, act, tip } from './util.js';

const NAMES = { power: 'POWER MANAGEMENT', self: 'SELF STATUS', config: 'CONFIGURATION', weapons: 'WEAPON CONFIG', diag: 'DIAGNOSTICS' };
// (the lights on top: the even screens the systems, the odd ones the rest, as on the reference)
const ANN = [[['PWR', 'PWR'], ['WPN', 'WPN'], ['THR', 'THR'], ['SHLD', 'SHLD'], ['COOL', 'COOL']],
  [['QDRV', 'QTM'], ['RADR', 'RADR'], ['PROX', 'PROX'], ['HIT', 'HIT'], ['MISL', 'MISL']]];
const NOKEY = 'no keyboard key for it yet: SETTINGS > ADD MISSING KEYS (with Star Citizen closed)';
const WORD = { wait: 'PRESSED…', fail: "DIDN'T TAKE" };
const arr = a => Array.isArray(a) ? a : [];
const has = (o, k) => !!o && Object.prototype.hasOwnProperty.call(o, k);
const pct = f => (f == null || !isFinite(+f)) ? 0 : Math.max(0, Math.min(100, +f * 100));

// a press of ours: live when MFD CONTROLS is on and the game has a keyboard key for it
function pk(o, id, inner, t, cls = '') {
  const k = o.keys && o.keys[id];
  const s = o.press && o.press[id];
  const can = !!(o.on && k);
  return `<button class="${cls}${s ? ' ' + s : ''}${can ? '' : ' na'}"${can ? act('mfdk', id) : ' disabled'}${tip(k ? `${t} (${k})` : `${t}: ${NOKEY}`)}>${inner}</button>`;
}

// the systems' pictures (the reference's drawings)
const ic = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const ICON = {
  'power-weapons': ic('<path d="M6 21V9l1.5-5L9 9v12M11 21V9l1.5-5L14 9v12M16 21V9l1.5-5L19 9v12"/>'),
  'power-engines': ic('<path d="M3 6l6 6-6 6M10 6l6 6-6 6M17 6l4 6-4 6"/>'),
  'power-shields': ic('<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M12 8v8M8 12h8"/>'),
  'power-life': ic('<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/><path d="M6 12h3l1.5-2.5 2 5 1.5-2.5h4"/>'),
  'power-sensors': ic('<path d="M5 19a10 10 0 0 1 14 0M8 16a6 6 0 0 1 8 0"/><circle cx="12" cy="19" r="1.2"/><path d="M12 19L19 6"/>'),
  'power-coolers': ic('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="1.6"/><path d="M12 10.4c0-3 1-5 3.5-5.5M13.6 12c3 0 5 1 5.5 3.5M12 13.6c0 3-1 5-3.5 5.5M10.4 12c-3 0-5-1-5.5-3.5"/>'),
};
// [model key, name, pip keys]
const SYS = [['power-weapons', 'WEAPONS', 'wpn'], ['power-engines', 'THRUSTERS', 'thr'], ['power-shields', 'SHIELDS', 'shd'],
  ['power-life', 'LIFE SUPPORT', ''], ['power-sensors', 'RADAR', ''], ['power-coolers', 'COOLERS', 'cool']];
const knob = c => !c ? 'unk' : c.knob === 'on' ? 'on' : c.knob === 'off' ? 'off' : 'unk';
const empty = (t, s = '') => `<div class="mfd-empty">${esc(t)}${s ? `<small>${esc(s)}</small>` : ''}</div>`;

function power(m, o) {
  const by = Object.fromEntries(arr(m.cells).map(c => [c.key, c]));
  const press = o.press || {};
  const plant = by['power-plant'];
  const ps = press['tg:power-plant'];
  const st = knob(plant);
  const word = WORD[ps] || (st === 'on' ? 'ONLINE' : st === 'off' ? 'OFFLINE' : 'UNKNOWN');
  const out = pk(o, 'tg:power-plant', `<small>POWER PLANT</small><b>${word}</b><small>OUTPUT</small><b class="mfd-out">— / —</b>`,
    'ALL POWER: tap to switch the ship\'s power on or off', `mfd-output ${st === 'on' ? 'on' : st === 'off' ? 'off' : ''}`);
  const cols = SYS.filter(([k]) => by[k]).map(([k, lab, g]) => {
    const s = press['tg:' + k] ? 'caution' : knob(by[k]);
    // (the game gives apps on / off only, never the pip count: four lit = on, as the reference draws it)
    const pips = Array.from({ length: 4 }, () => `<i class="${s === 'on' ? 'u' : ''}"></i>`).join('');
    const tg = pk(o, 'tg:' + k, pips, `${lab}: tap to switch it ${s === 'on' ? 'off' : s === 'off' ? 'on' : 'on or off'}`, 'mfd-pips');
    const what = g === 'cool' ? 'step of cooler rate' : 'pip';
    const pri = g
      ? `<div class="mfd-pri">${pk(o, `pip:${g}:down`, '−', `${lab}: one ${what} less`)}${pk(o, `pip:${g}:up`, '+', `${lab}: one ${what} more`)}${pk(o, `pip:${g}:max`, 'MAX', `${lab}: all power in`, 'max')}</div>`
      : `<div class="mfd-pri na">${['−', '+', 'MAX'].map(t => `<button class="${t === 'MAX' ? 'max ' : ''}na" disabled${tip(`${lab}: the game has no key for these pips; use the ship's own power screen`)}>${t}</button>`).join('')}</div>`;
    return `<div class="mfd-col ${s}">${tg}<span class="mfd-ico">${ICON[k] || ''}</span><small>${esc(lab)}</small>${pri}</div>`;
  }).join('');
  const foot = o.set === false
    ? `<button class="mfd-turnon"${act('mfdon')}${tip('Turns on MFD CONTROLS, the same switch as in SETTINGS')}>TURN ON CONTROLS<small>TAP = ONE KEY IN THE GAME</small></button>`
    : `<div class="mfd-note">NO PIP LEVELS FROM THE GAME: LIT = ON · TAP A COLUMN TO SWITCH IT · + / − SET PRIORITY ${pk(o, 'pip:reset', 'RESET', 'Pips back to the ship\'s own default share (the game\'s Reset Assignments)', 'mfd-reset')}</div>`;
  return `<div class="mfd-power">${out}<div class="mfd-cols">${cols}</div></div>${foot}`;
}

// SELF STATUS: fuel and speed bars at the sides, the ring for hull and shields (the game doesn't send them yet)
function self(m) {
  const rows = Object.fromEntries(arr(m.rows).map(r => [r.label, r]));
  const bar = (b, cls) => {
    if (!b) return '';
    const v = b.frac == null ? '—' : String(b.value ?? '—');
    const st = b.state === 'red' ? 'bad' : b.state === 'amber' ? 'low' : '';
    return `<div class="mfd-vbar ${st} ${cls || ''}"><b>${esc(v)}</b><div><i style="height:${pct(b.frac)}%"></i></div><small>${esc(b.label)}</small></div>`;
  };
  const bars = Object.fromEntries(arr(m.bars).map(b => [b.label, b]));
  const box = (lab, r) => `<div><small>${esc(lab)}</small><b>${esc(r ? r.value : '—')}</b></div>`;
  const ring = `<svg class="mfd-ring" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet">${[0, 1, 2, 3].map(i => {
    const a0 = -Math.PI / 2 + i / 4 * Math.PI * 2 - Math.PI / 4 + 0.09, a1 = a0 + Math.PI / 2 - 0.18;
    const p = a => `${(50 + Math.cos(a) * 46).toFixed(2)} ${(50 + Math.sin(a) * 46).toFixed(2)}`;
    return `<path class="na" d="M${p(a0)} A46 46 0 0 1 ${p(a1)}"/>`; }).join('')}</svg>`;
  const wr = rows['WEAPONS READY'];
  return `<div class="mfd-self withsides"><div class="mfd-side left">${bar(bars.H2)}${bar(bars.QT)}</div>
    <div class="mfd-side right">${bar(bars.SPD)}${bar(bars.BST || bars.BOOST)}</div>
    <div class="mfd-boxes">${box('GIMBAL', rows.GIMBAL)}${box('GROUP', rows.GROUP)}</div>
    <div class="mfd-holo-wrap">${ring}<div class="mfd-hp"><b>—</b><small>HULL</small></div><div class="mfd-sp"><b>—</b><small>SHIELDS</small></div>
      <div class="mfd-holo-note">HULL AND SHIELDS: NOT SENT BY THE GAME YET</div></div>
    <div class="mfd-boxes cms">${box('DECOY', rows.DECOYS)}${box('NOISE', rows.NOISE)}${box('WEAPONS READY', wr)}</div></div>`;
}

// CONFIGURATION: FLIGHT / GUNNERY / HUD tabs, the game's switch rows (the whole row is the press)
function config(m, o, ui) {
  const tabs = m.tabs || {};
  const cur = (ui.mfd && ui.mfd.cfg) || 'flight';
  const tb = `<div class="mfd-tabs">${[['flight', 'FLIGHT'], ['gunnery', 'GUNNERY'], ['hud', 'HUD']].map(([k, n]) =>
    `<button class="${k === cur ? 'on' : ''}"${act('mfdcfg', k)}>${n}</button>`).join('')}</div>`;
  const r = rowsOf(arr(tabs[cur]), o);
  return tb + `<div class="mfd-list">${r.html}</div><div class="mfd-note">${r.nokey ? 'SOME SWITCHES HAVE NO KEYBOARD KEY · SETTINGS > ADD MISSING KEYS' : 'TAP A SWITCH TO FLIP IT IN GAME'}</div>`;
}
// the game's switch rows for a list of the app's controls ({ key, label, value, state, push }); the whole row is the press
function rowsOf(list, o) {
  const keys = o.keys || {};
  let nokey = false;
  const html = list.map(c => {
    const id = 'tl:' + c.key;
    const ctl = has(keys, id), k = keys[id], ps = o.press && o.press[id];
    const can = !!(o.on && k);
    if (ctl && !k) nokey = true;
    const v = String(c.value ?? '').toUpperCase();
    let right;
    if (ps) right = `<em class="stick">${WORD[ps]}</em>`;
    // (a word the game says, LOCKED, UP, NAV...: shown, with NO KEY next to it when it has no key; a TAP-only row
    //  without a key just says NO KEY)
    else if (c.push || (v && !['ON', 'OFF', '—', '', 'NONE'].includes(v) && !['DECOUPLED', 'COUPLED'].includes(v))) {
      const nk = ctl && !k ? '<em class="unbound">NO KEY</em>' : '';
      right = (v && v !== 'TAP') || !nk ? `${nk}<em>${esc(v || 'TAP')}</em>` : nk;
    }
    else {
      const on = v === 'ON' || v === 'COUPLED';
      const off = v === 'OFF' || v === 'DECOUPLED';
      right = `${ctl && !k ? '<em class="unbound">NO KEY</em>' : ''}<i class="sw ${on ? 'on' : off ? 'off' : 'na'}"></i>`;
    }
    const t = !ctl ? `${c.label}: the game shows this, the app can't press it` : k ? `${c.label}: press ${k} in the game` : `${c.label}: ${NOKEY}`;
    return `<button class="mfd-row${can ? ' live' : ''}"${can ? act('mfdk', id) : ' disabled'}${tip(t)}><span>${esc(c.label)}</span>${right}</button>`;
  }).join('');
  return { html, nokey };
}
// the FLIGHT and GROUND pages' CONTROLS card: the same switch rows
export function gameRows(list, o = {}) {
  return `<div class="gmp"><div class="mfd-list">${rowsOf(arr(list), o).html}</div></div>`;
}

// WEAPON CONFIG: the group, each gun, decoys and noise
function weapons(m, o) {
  const guns = arr(m.guns);
  if (!guns.length) return empty('NO WEAPONS REPORTED', m.empty || '');
  const gk = o.keys && has(o.keys, 'wg:1')
    ? `<div class="mfd-setgrp"><span>SET GROUP</span>${[1, 2, 3, 4].map(n => pk(o, `wg:${n}`, String(n), `Guns group ${n}: fire with the guns you put in group ${n} on the ship's WEAPON CONFIG screen`)).join('')}</div>` : '';
  const list = guns.map(g => {
    const st = g.state === 'green' ? 'ready' : g.state === 'grey' ? 'unpowered' : '';
    return `<div class="mfd-wrow ${st}"><span class="nm">&#8250; ${esc(g.label)}</span><span class="st">${esc(g.value)}</span></div>`;
  }).join('');
  const cnt = r => r ? esc(r.value ?? '—') : '—';
  const launch = (k, n, r) => pk(o, 'tl:' + k, `<small>LAUNCH</small><b>${n}</b>`, `${n === 'DECOY' ? 'Decoys' : 'Noise'}: launch one`);
  return `<div class="mfd-group">${esc(m.group || '—')}${m.groupSub ? `<small>${esc(m.groupSub)}</small>` : ''}</div>${gk}
    <div class="mfd-list">${list}</div>
    <div class="mfd-boxes small"><div><small>DECOY</small><b>${cnt(m.decoys)}</b></div><div><small>NOISE</small><b>${cnt(m.noise)}</b></div>${launch('decoy', 'DECOY', m.decoys)}${launch('noise', 'NOISE', m.noise)}</div>`;
}

// DIAGNOSTICS: REPAIR ALL and each part (the game doesn't report part health yet)
function diag(m, o) {
  const have = new Set(arr(m.cells).map(c => c.key));
  const parts = [['power-plant', 'POWER PLANT'], ...SYS].filter(([k]) => have.has(k))
    .map(([, lab]) => `<div class="mfd-wpn"><span>${esc(lab)}</span><small>HEALTH —</small><i></i></div>`).join('');
  const r = o.press && o.press.repair;
  const btn = pk(o, 'repair', r === 'wait' ? 'PRESSED…' : 'REPAIR ALL', 'Repair everything', 'mfd-repair');
  return `<div class="mfd-soon">${btn}${parts ? `<div class="mfd-list">${parts}</div>` : ''}<small>COMPONENT HEALTH AND WEAR ARE NOT IN THE TELEMETRY YET</small></div>`;
}

// the FLIGHT and GROUND pages' POWER card: the same pip columns (in a .gmp box inside the card)
export function gamePower(m, o = {}) {
  return `<div class="gmp">${o.seated === false ? empty('SIT IN A SHIP SEAT', 'its power shows here') : power(m || {}, o)}</div>`;
}

// one screen: o.chips = the status bar's lights; ui.mfdctl = the presses (mfdctl.js)
export function gameMfd(slot, screen, m, ui = {}, o = {}) {
  m = m || {};
  const c = ui.mfdctl || {};
  const lit = Object.fromEntries(arr(o.chips).map(x => [x.text, x]));
  const ann = `<div class="mfd-ann">${ANN[slot % 2].map(([k, n]) => {
    const x = lit[k], s = x ? x.state : 'grey';
    return `<span class="${s === 'red' ? 'major' : s === 'amber' ? 'minor' : s === 'green' ? 'nominal' : ''}${x && x.flash ? ' flash' : ''}">${n}</span>`; }).join('')}</div>`;
  let body;
  if (c.seated === false && screen !== 'diag') body = empty('NOT IN A VEHICLE');
  else if (screen === 'power') body = power(m, c);
  else if (screen === 'self') body = self(m);
  else if (screen === 'config') body = config(m, c, ui);
  else if (screen === 'weapons') body = weapons(m, c);
  else body = diag(m, c);
  const name = NAMES[screen] || String(screen || '').toUpperCase();
  const foot = `<div class="mfd-foot"><button${act('mfd', { slot, dir: -1 })}${tip('Show the screen before this one')}>&#8249;</button>`
    + `<button class="mfd-name"${act('mfd', { slot, dir: 1 })}${tip('Show the next screen')}>${esc(name)}</button>`
    + `<button${act('mfd', { slot, dir: 1 })}${tip('Show the next screen')}>&#8250;</button></div>`;
  return `<div class="mfd-screen">${ann}<div class="mfd-body scr-${screen}">${body}</div></div>${foot}`;
}
