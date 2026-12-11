// Toad Uplink screen: the MFD controls you can press (to-do 2 + 5; the owner OK'd this look 2026-12-08). Our own code.
//   POWER       a narrow column of pips for EVERY system, side by side: ▲ on top / ▼ under it = one pip more / less,
//               the system's picture under it (lit = on, dimmed = off) = tap to switch it, MAX = all in, RESET = even
//   FLIGHT      the flight controls as the game's switch rows (the CONFIGURATION screen's FLIGHT tab and the FLIGHT
//               page's CONTROLS; owner 2026-12-08: "the toggles should look like toggles look in the game")
//   DIAGNOSTICS REPAIR ALL and each system
// One click = one key in the game (never chains, timers or repeats): the app puts Star Citizen back in front if the
// click took it away, presses the key, then watches the game's feed for the change ("PRESSED..." -> done, or DIDN'T TAKE).
// The game reports power on/off per system but NOT pip levels (checked 2026-12-08: the feed has only on/off), so
// since the owner's "or match" (2026-12-08 night) no pips are drawn at all: the ▲ ▼ are the column, the levels stay
// on the ship's own power screen.
// ui.mfdctl from the app: { on (MFD CONTROLS in SETTINGS), keys { id: key words } (only the ones bound on the keyboard),
//   press { id: 'wait'|'fail' } }
// Ids: 'tg:<system>' (switch), 'pip:<wpn|thr|shd>:<up|down|max|min>', 'pip:reset', 'repair', 'tl:<control>',
//   'wg:<1-4>' (WEAPONS: the game's Set Guns Group 1-4, 2026-12-09)
// Pack 21 (owner 2026-12-08, "All of them"): keys has EVERY control the app can press: its key words, or '' = no
// keyboard key for it yet (NO KEY; SETTINGS > ADD MISSING KEYS gives one); an id that isn't there is only a reading.
import { esc, act, tip, stc } from './util.js';
import { row } from './controls.js';

// a system in the app's POWER model -> [label, pip group (only these three have pip keys in the game)]
const SYS = [['power-weapons', 'WEAPONS', 'wpn'], ['power-engines', 'THRUSTERS', 'thr'], ['power-shields', 'SHIELDS', 'shd'],
  ['power-life', 'LIFE SUPPORT', ''], ['power-sensors', 'RADAR', ''], ['power-coolers', 'COOLERS', '', 'cool']];
const WORD = { wait: 'PRESSED…', fail: "DIDN'T TAKE" };
const NOKEY = 'no keyboard key for it yet: SETTINGS > ADD MISSING KEYS (with Star Citizen closed)';
const isOn = c => !!c && c.knob === 'on';
const known = c => !!c && (c.knob === 'on' || c.knob === 'off');

// a key of ours: pressable when MFD CONTROLS is on and the game has a keyboard key for it
function key(o, id, txt, t, cls = '') {
  const k = o.keys && o.keys[id];
  const s = o.press && o.press[id];
  const can = o.on && k;
  const tt = k ? `${t} (${k})` : `${t}: ${NOKEY}`;
  return `<button class="${cls}${s ? ' ' + s : ''}"${can ? act('mfdk', id) : ' disabled'}${tip(tt)}>${txt}</button>`;
}

// each system's own picture (our own simple drawings, the kind of symbol the game's power screen uses);
// lit = on, dimmed = off (owner 2026-12-08: "use the symbol / icon ... lit for on and dimmed for off")
const PIC = {
  'power-plant': '<path d="M13 2 5 13h6l-1 9 8-11h-6z"/>',
  'power-weapons': '<circle cx="12" cy="12" r="7"/><path d="M12 2v5M12 17v5M2 12h5M17 12h5"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/>',
  'power-engines': '<path d="M6 4h12l-2 8H8z"/><path d="M9 15c0 3 3 6 3 6s3-3 3-6"/><path d="M10.5 15c0 1.6 1.5 3.2 1.5 3.2s1.5-1.6 1.5-3.2"/>',
  'power-shields': '<path d="M12 2 4 5v6c0 5 3.5 9 8 11 4.5-2 8-6 8-11V5z"/><path d="M12 6v12"/>',
  'power-life': '<path d="M12 4v7"/><path d="M12 9c-2-1-5 0-6 3-1 4-1 8 2 8 2 0 3-2 3-5V9.5"/><path d="M12 9c2-1 5 0 6 3 1 4 1 8-2 8-2 0-3-2-3-5V9.5"/>',
  'power-sensors': '<path d="M3 12a9 9 0 0 1 18 0"/><path d="M6.5 12a5.5 5.5 0 0 1 11 0"/><path d="M12 12 18 6"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/><path d="M4 16h16M7 20h10"/>',
  'power-coolers': '<path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7"/><path d="m9 3 3 3 3-3M9 21l3-3 3 3"/>',
};
// the picture as a button: tap = that system's power key (one key), when MFD CONTROLS is on and it has a key
// (owner 2026-12-08: everything easy to press on a touch screen: the picture carries the system's name, finger-sized)
function sw(o, id, s, lab, name = '', cls = '', word = '') {
  const k = o.keys && o.keys[id];
  const can = o.on && k;
  // (to-do 5: 'unknown' = the app can't tell yet (dashed), never drawn like OFF)
  const t = (s === 'unknown' ? `${lab}: the app can't tell yet whether it's on. ` : '')
    + (k ? `${lab}: tap to switch it ${s === 'on' ? 'off' : s === 'off' ? 'on' : 'on or off'} (${k})`
      // (LIFE SUPPORT, RADAR, COOLERS: the game has no on / off key for them at all, so ADD MISSING KEYS can't help)
      : o.keys && !Object.prototype.hasOwnProperty.call(o.keys, id) ? `${lab}: the game has no key to switch it; use the ship's own power screen`
      : `${lab}: ${NOKEY}`);
  const svg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PIC[id.slice(3)] || ''}</svg>`;
  return `<button class="pc-ic ${s}${cls ? ' ' + cls : ''}" aria-label="${esc(lab)}" aria-pressed="${s === 'on'}"${can ? act('mfdk', id) : ' disabled'}${tip(t)}>${svg}${name ? `<span>${esc(name)}</span>` : ''}${word ? `<em>${esc(word)}</em>` : ''}</button>`;
}

// MFD CONTROLS off in SETTINGS: one big switch right on the card (owner 2026-12-08: "ON switch on the card")
const turnOn = () => `<button class="pc-turnon"${act('mfdon')}${tip('Turns on MFD CONTROLS, the same switch as in SETTINGS')}><b>TURN ON CONTROLS</b><span>tap = one key in the game</span></button>`;

// POWER (owner 2026-12-08 for pack 21: "we're no longer showing all of the ship mfd's and pips ... the pips don't need
// to be so wide ... they can all be displayed at once and we don't need it to say on or off everywhere ... centering
// of the arrows and centering of almost everything matters a lot"): EVERY system is a narrow pip column, side by side
// like the game's own power screen. Each column, all centred on one line (the same on every tab): ▲, the count (once
// RESET has counted it), the pips, ▼, the system's picture + name (lit = on, dimmed = off; tap = switch it).
// Every column has its ▲ ▼ (owner 2026-12-08 night: "why are the arrows not on the other columns?"): WEAPONS,
// THRUSTERS and SHIELDS press the game's pip keys (and RESET counts them), COOLERS its "Cooler Rate" keys (4th
// value in SYS; not counted). The game has no key at all for RADAR and LIFE SUPPORT: their arrows are drawn too,
// greyed, and say so. No ON / OFF words anywhere: the picture says it.
// No pips since 2026-12-08 night (owner: "or match"): the game gives apps no pip levels, so the arrows fill the column.
// The power plant (tap = all power) and RESET (or TURN ON CONTROLS): right of the columns on the MFD tab, under
// them (as wide as they are) on the FLIGHT page.
// o.set = MFD CONTROLS in SETTINGS (false: TURN ON CONTROLS where RESET goes); o.seated false = nothing to show yet.
const SHORT = { 'LIFE SUPPORT': 'LIFE' };
// (the strip's MFD screens, four side by side: the status bar's own short names)
const TINY = { WEAPONS: 'WPN', THRUSTERS: 'THR', SHIELDS: 'SHLD', 'LIFE SUPPORT': 'LIFE', RADAR: 'RADR', COOLERS: 'COOL' };
const tri = (up) => `<svg class="pc-tri" viewBox="0 0 12 8" aria-hidden="true"><path d="${up ? 'M6 0 12 8H0z' : 'M6 8 0 0h12z'}" fill="currentColor"/></svg>`;
export function powerCols(m, o = {}, compact = false) {
  const by = Object.fromEntries((m.cells || []).map(c => [c.key, c]));
  const press = o.press || {};
  const cls = `pc${compact ? ' compact' : ''}${compact === 'mfd' ? ' tiny' : ''}`;
  if (o.seated === false) {
    return `<div class="${cls} pc-none"><div class="pc-empty"><b>SIT IN A SHIP SEAT</b><span>its power shows here</span></div>${o.set === false ? turnOn() : ''}</div>`;
  }
  const stOf = (k) => press['tg:' + k] || (!known(by[k]) ? 'unknown' : isOn(by[k]) ? 'on' : 'off');
  const shown = SYS.filter(([k]) => by[k]);
  const n = Math.max(1, shown.length);
  const LV = ' (the levels show on the ship\'s own power screen: the game doesn\'t share them)';
  const noKey = (lab, up) => `<button class="ar none" disabled${tip(`${lab}: the game has no key for these pips; change them on the ship's own power screen`)}>${tri(up)}</button>`;
  // (owner 2026-12-08 night, "or match": no pips drawn, the game never says how many there are; each column is
  // ▲, what the arrows change (PIPS, or RATE for the coolers), ▼, the system's picture)
  const cols = shown.map(([k, lab, g, kg]) => {
    const id = 'tg:' + k;
    const s = stOf(k);
    const ak = g || kg;
    const what = kg ? 'step of cooler rate' : 'pip';
    const up = ak ? key(o, `pip:${ak}:up`, tri(true), `${lab}: one ${what} more${LV}`, 'ar') : noKey(lab, true);
    const dn = ak ? key(o, `pip:${ak}:down`, tri(false), `${lab}: one ${what} less${LV}`, 'ar') : noKey(lab, false);
    const mid = compact === 'mfd' ? '' : `<span class="pc-mid${ak ? '' : ' none'}" aria-hidden="true">${kg ? 'RATE' : 'PIPS'}</span>`;
    return `<div class="pc-col ${s}">${up}${mid}${dn}${sw(o, id, s, lab, (compact === 'mfd' ? TINY[lab] : SHORT[lab]) || lab)}</div>`;
  }).join('');
  const plant = by['power-plant'];
  const pid = 'tg:power-plant';
  const ps = press[pid] || (!known(plant) ? 'unknown' : isOn(plant) ? 'on' : 'off');
  const reset = o.set === false ? turnOn()
    : key(o, 'pip:reset', 'RESET<span>DEFAULT PIPS</span>', 'Pips back to the ship\'s own default share (the game\'s Reset Assignments)', 'rs');
  const hint = (o.set !== false && !o.on) ? '<div class="pc-note">These work while Star Citizen runs.</div>' : '';
  const plantBtn = sw(o, pid, ps, 'ALL POWER', 'POWER', 'plant');
  // (MFD tab: the card is wide and short, so RESET (level with ▲) and POWER (level with the pictures) stand in one
  // narrow block right of the columns and the pips get the height; the FLIGHT page's card has them underneath)
  if (!compact) {
    return `<div class="${cls}"><div class="pc-grid side" style="--n:${n}">${cols}`
      + `<div class="pc-end">${reset}${plantBtn}</div></div>${hint}</div>`;
  }
  const a = Math.max(1, Math.floor(n / 2));
  return `<div class="${cls}"><div class="pc-grid" style="--n:${n}">${cols}`
    + `<div class="pc-foot" style="grid-column:1 / span ${a}">${plantBtn}</div>`
    + `<div class="pc-foot" style="grid-column:${a + 1} / span ${n - a || 1}">${reset}</div></div>${hint}</div>`;
}

// the controls as the game's CONFIGURATION rows (item 29's row: label, word, square switch)
// list = the app's rows ({ key, label, value, state, push }); push = one press, no switch (FLIGHT READY, DOORS,
// DECOYS, the PIP settings ...): its word is what the game says (or TAP)
const OFFW = new Set(['OFF', 'DECOUPLED', 'UP', 'SCM']);
export function tiles(list, o = {}) {
  const keys = o.keys || {};
  return `<div class="tl-rows">${(list || []).map(c => {
    const id = 'tl:' + c.key;
    const v = String(c.value ?? '').toUpperCase();
    const ctl = Object.prototype.hasOwnProperty.call(keys, id);
    const k = keys[id];
    const ps = o.press && o.press[id];
    let r = '';
    let can = false;
    if (c.push) {
      const word = WORD[ps] || String(c.value ?? '') || '—';
      const st = ps === 'wait' ? 'amber' : ps === 'fail' ? 'red' : (c.state || 'green');
      r = `<div class="ct-row word push ${stc(st)}"><span class="l">${esc(c.label)}</span><span class="v">${esc(ctl && !k ? `${word} · NO KEY` : word)}</span></div>`;
      can = !!(o.on && k);
    } else {
      const base = OFFW.has(v) ? 'off' : v === 'NONE' ? 'cant' : (v === '' || v === '—') ? 'unknown' : 'on';
      const s = ps || base;
      const word = WORD[s] || (v && v !== 'ON' && v !== 'OFF' ? v : '') || undefined;
      can = !!(o.on && k && s !== 'cant');
      r = row({ label: c.label, ctl: s, state: c.state || 'green', word: ctl && !k ? `${word || (s === 'on' ? 'ON' : s === 'off' ? 'OFF' : '—')} · NO KEY` : word });
    }
    // (touch: the WHOLE row is the button, not only its small switch)
    const t = !ctl ? '' : k ? `${c.label}: press ${k} in the game` : `${c.label}: ${NOKEY}`;
    return `<div class="tl-hit${can ? '' : ' off'}"${can ? act('mfdk', id) + ' role="button"' : ''}${tip(t)}>${r}</div>`;
  }).join('')}</div>`;
}

// WEAPONS: GROUP 1-4 (owner 2026-12-09, "Yes, add them"): each = the game's "Set Guns Group N", one key. They pick
// which group fires; they can't put a gun into a group (the game has no key for that, only its WEAPON CONFIG screen).
// None is lit: the line above them is the group the game says it is on (no guessing which button that is).
export function groupKeys(o = {}) {
  const btns = [1, 2, 3, 4].map(n => key(o, `wg:${n}`, String(n), `Guns group ${n}: fire with the guns you put in group ${n} on the ship's WEAPON CONFIG screen`, 'wg-k')).join('');
  return `<div class="wg"><span class="wg-l">SET GROUP</span>${btns}</div>`;
}

// DIAGNOSTICS: REPAIR ALL + each system (the game doesn't report part health yet)
export function diag(m, o = {}, narrow = false) {
  const have = new Set((m.cells || []).map(c => c.key));
  const rows = [['power-plant', 'POWER PLANT'], ...SYS].filter(([k]) => have.has(k))
    .map(([, lab]) => `<div class="dg-row"${tip(`${lab}: the game doesn't report part health yet`)}><span>${esc(narrow ? (TINY[lab] || (lab === 'POWER PLANT' ? 'PWR' : lab)) : lab)}</span><em>${narrow ? '—' : 'HEALTH —'}</em></div>`);
  const k = o.keys && o.keys.repair;
  const r = o.press && o.press.repair;
  const btn = `<button class="ct-push red dg-rep${r ? ' ' + r : ''}"${o.on && k ? act('mfdk', 'repair') : ' disabled'}${tip(k ? `Repair everything (${k})` : `REPAIR ALL: ${NOKEY}`)}><span>${r === 'wait' ? 'PRESSED…' : 'REPAIR ALL'}</span></button>`;
  const note = k ? '' : narrow ? '<div class="dg-note">NO KEY YET · SEE SETTINGS</div>' : '<div class="dg-note">No keyboard key for it yet: SETTINGS &gt; ADD MISSING KEYS (with Star Citizen closed)</div>';
  return `<div class="dg${narrow ? ' nar' : ''}">${btn}${note}<div class="dg-rows" style="--r:${Math.max(1, Math.ceil(rows.length / (narrow ? 4 : 2)))}">${rows.join('')}</div>${narrow ? '<div class="dg-foot">PART HEALTH: NOT SENT BY THE GAME YET</div>' : ''}</div>`;
}
