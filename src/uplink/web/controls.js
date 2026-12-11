// Toad Uplink screen: ONE set of controls for every page, shaped like the game's own MFD controls (to-do 29; our own
// drawing, measured from the owner's Super Hornet screenshots 2026-12-07). Looks only: what a press does in the game is
// to-do 2's job. Colours come only from app.css's variables (to-do 13), so a new palette recolours them all.
//
// The same states on every control (a word or shape too, never colour alone):
//   on       the game says on            knob right, filled in the meaning colour, word ON
//   off      the game says off           knob left, grey (amber when off is worth watching), word OFF
//   unknown  the game hasn't said        knob in the middle, dim, word —
//   nopower  the system has no power     striped slot, no knob
//   cant     no key / wrong seat / none  dashed slot, word NO KEY / NONE ...
//   wait     pressed, not seen yet       amber, blinking edge (CSS only, at most ~1 s)
//   fail     pressed, game never changed red edge, word DIDN'T TAKE
//   set      set by you, not reported by the game (levels, shield sides): small SET BY YOU tag
import { esc, act, tip, stc } from './util.js';

const WORD = { on: 'ON', off: 'OFF', unknown: '—', nopower: 'NO POWER', cant: 'NO KEY', wait: 'PRESSED…', fail: "DIDN'T TAKE" };
const KNOWN = new Set(Object.keys(WORD));

// the app's on/off words -> a control state (ON, OFF, — , NONE; anything else is a word, not a switch)
export function stateOf(value, st) {
  const v = String(value ?? '').trim().toUpperCase();
  if (v === 'ON') return 'on';
  if (v === 'OFF') return 'off';
  if (v === 'NONE') return 'cant';
  if (v === '' || v === '—' || v === '-') return 'unknown';
  return null;
}

// the switch itself: a square slot with a square knob (the game's shape, not a phone pill)
// o: { state, st (meaning colour of ON/OFF: green/amber/red/cyan), a, arg (makes it a button), tip, label (for screen readers) }
export function toggle(o = {}) {
  const s = KNOWN.has(o.state) ? o.state : 'unknown';
  const cls = `ct-tg ${s} ${stc(o.st || (s === 'off' ? 'grey' : 'green'))}`;
  const aria = ` role="switch" aria-checked="${s === 'on'}"${o.label ? ` aria-label="${esc(o.label)}"` : ''}`;
  if (o.a && s !== 'cant' && s !== 'nopower') return `<button class="${cls}"${aria}${act(o.a, o.arg)}${tip(o.tip)}><i></i></button>`;
  return `<span class="${cls}"${aria} aria-disabled="${s === 'cant' || s === 'nopower' || !o.a}"${tip(o.tip)}><i></i></span>`;
}

// a setting row like the game's CONFIGURATION screen: amber bullet, label, state word, switch at the right end.
// c: { label, value, state (green/amber/grey from the app), ctl (a control state, overrides value), word, set, a, arg, tip, flash }
export function row(c = {}) {
  const st = c.state || 'green';
  let s = c.ctl || stateOf(c.value, st);
  if (!s) return `<div class="ct-row word ${stc(st)}"><span class="l">${esc(c.label)}</span><span class="v">${esc(c.value)}</span></div>`;
  const word = c.word || WORD[s];
  const colour = s === 'on' ? st : (s === 'off' && (st === 'amber' || st === 'red')) ? st : (s === 'wait' ? 'amber' : s === 'fail' ? 'red' : 'grey');
  return `<div class="ct-row ${s} ${stc(colour)}${c.flash ? ' flash' : ''}"><span class="l">${esc(c.label)}</span>`
    + `${c.set ? '<span class="ct-set">SET BY YOU</span>' : ''}<span class="w">${esc(word)}</span>`
    + toggle({ state: s, st: colour, a: c.a, arg: c.arg, tip: c.tip, label: c.label }) + `</div>`;
}

// pick one of 2-4 (flight mode, HUD mode, a screen's tabs): boxed words, the chosen one filled
// opts: [[key, label], ...]; cur = the chosen key (none = nothing filled: the game hasn't said)
export function mode(opts, cur, o = {}) {
  const b = opts.map(([k, l]) => {
    const on = k === cur;
    const at = o.a ? act(o.a, k) : '';
    return o.a ? `<button class="${on ? 'on' : ''}"${at} aria-pressed="${on}">${esc(l)}</button>` : `<span class="${on ? 'on' : ''}">${esc(l)}</span>`;
  }).join('');
  return `<div class="ct-mode ${stc(o.st || 'green')}${o.cls ? ' ' + o.cls : ''}" role="group">${b}</div>`;
}

// a tab row (the game's FLIGHT / GUNNERY / HUD): same as a mode selector, drawn as tabs
export const tabs = (opts, cur, o = {}) => mode(opts, cur, { ...o, cls: 'tabs' + (o.cls ? ' ' + o.cls : '') });

// a one-press button (HAIL, REPAIR ALL). o.hold = it asks again: "HOLD TO ..." with a fill (o.fill 0-1 while held)
export function push(text, a, arg, o = {}) {
  const st = o.state === 'wait' ? 'amber' : o.state === 'fail' ? 'red' : (o.st || 'green');
  const fill = o.hold && o.fill ? ` style="--f:${Math.max(0, Math.min(1, o.fill)) * 100}%"` : '';
  const dis = o.off || o.state === 'cant' ? ' disabled' : '';
  return `<button class="ct-push ${stc(st)}${o.hold ? ' hold' : ''}${o.state ? ' ' + o.state : ''}"${act(a, arg)}${tip(o.tip)}${fill}${dis}>`
    + `${o.icon || ''}<span>${esc(text)}</span></button>`;
}

// the round power key at a row's end (the game's DIAGNOSTICS screen): on / off / cant
export function power(state, a, arg, o = {}) {
  const s = KNOWN.has(state) ? state : 'unknown';
  const svg = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/></svg>';
  const lab = ` aria-label="${esc(o.label || 'power')} ${WORD[s]}"`;
  return a && s !== 'cant' ? `<button class="ct-pwr ${s}"${act(a, arg)}${tip(o.tip)}${lab}>${svg}</button>` : `<span class="ct-pwr ${s}"${lab}>${svg}</span>`;
}

// "pick several" boxes (fire groups): sel = list of 0/1/2 per box (2 = in another group)
export function boxes(sel, o = {}) {
  return `<span class="ct-box" role="group"${o.label ? ` aria-label="${esc(o.label)}"` : ''}>${sel.map(v => `<i class="${v === 1 ? 'on' : v === 2 ? 'on2' : ''}"></i>`).join('')}</span>`;
}

// a pip column (power levels): filled from the bottom. ONLY where the game reports real levels (owner 12-04 + 12-07:
// toggles until then); o.set = set by you, not reported
export function pips(n, max, o = {}) {
  let p = '';
  for (let i = 0; i < max; i++) p += `<i class="${i < n ? 'on' : ''}"></i>`;
  return `<span class="ct-pips ${stc(o.st || 'green')}${o.over ? ' over' : ''}" role="meter" aria-valuemin="0" aria-valuemax="${max}" aria-valuenow="${n}">${p}${o.label ? `<b>${esc(o.label)}</b>` : ''}${o.set ? '<span class="ct-set">SET</span>' : ''}</span>`;
}

// a round knob (the radio's TUNING, 2026-12-09; any page may use it): ridged rim, dark cap, a pointer line in the meaning
// colour at o.angle degrees (0 = straight up, -150..150). For screen readers it is a slider whose value is o.text. Looks
// only: the page that uses it does the turning (drag, wheel, arrow keys); o.data = its data-* hooks ({ radio: 'knob' })
export function knob(o = {}) {
  const a = Math.max(-150, Math.min(150, Number(o.angle) || 0));
  const data = Object.entries(o.data || {}).map(([k, v]) => ` data-${esc(k)}="${esc(v)}"`).join('');
  return `<span class="ct-knob ${stc(o.st || 'green')}${o.cls ? ' ' + o.cls : ''}" role="slider" tabindex="0" aria-label="${esc(o.label || 'Knob')}"`
    + ` aria-valuemin="${Number(o.min) || 0}" aria-valuemax="${Number(o.max) || 100}" aria-valuenow="${Number(o.now) || 0}" aria-valuetext="${esc(o.text || '')}"`
    + `${data}${tip(o.tip)} style="--a:${a.toFixed(1)}deg"><b><i></i></b></span>`;
}

// a stepped slider (volume, the tuner): the game has no slider on an MFD, so ours is boxes like its pips, side by side
export function slider(f, steps = 10, o = {}) {
  const n = Math.round(Math.max(0, Math.min(1, Number(f) || 0)) * steps);
  let p = '';
  for (let i = 1; i <= steps; i++) p += o.a ? `<button class="${i <= n ? 'on' : ''}"${act(o.a, i / steps)} aria-label="${i * (100 / steps)}%"></button>` : `<i class="${i <= n ? 'on' : ''}"></i>`;
  return `<span class="ct-slide ${stc(o.st || 'green')}" role="slider" aria-valuemin="0" aria-valuemax="${steps}" aria-valuenow="${n}">${p}</span>`;
}
