// Toad Uplink: flight numbers that glide (owner 2026-12-09: "scrap the guages ... i need the numbers to go up and down
// more smoothly. currently it moves jittery. Also the most important reading for me as the pilot are speed, boost,
// g forces and hydrogen fuel"). Our own code.
//
// The game's feed gives the app a new reading about once a second, so a number that is simply written in jumps once
// a second. Here every flight number, bar, speed arc and heading tape is drawn with its TARGET in data-to, and after
// each draw the screen shows the value it had a moment ago and glides it to the new target, in a straight line, over
// about as long as the last reading took to come (0.3 to 1.2 s). A steady climb therefore reads as a steady count; a
// value at rest is exactly the app's own number (no flicker between two digits); nothing is drawn while nothing moves
// (the loop stops), and while something moves a text is only rewritten when its digits change, at most 30 times a
// second. A reading that comes back after more than 3 s, or "reduce motion" on, jumps straight to the new value.
//
// Markup (the panels make it, runTweens() reads it after each draw):
//   <b data-tw="key" data-to="123.4" data-d="1" [data-s="1" sign] [data-p="3" pad] [data-g="1" thousands]
//      [data-deg="1" wraps at 360] [data-u="°" after]>...</b>          a number
//   <i data-tw="key" data-to="0.41" data-k="p"></i>                        a bar's fill (--p, 0..1)
//   <path data-tw="key" data-to="0.41" data-k="arc"/>                      the speed arc (pathLength 100)
//   <div data-tw="key" data-to="110" data-k="hdg" data-deg="1"></div>      the heading tape (--h, degrees)
import { esc } from './util.js';

const ST = new Map();      // key -> { to, from, shown, t0, dur, at }
let EL = new Map();        // key -> [elements] (made again after each draw)
let raf = 0, lastTick = 0;
const MIN_MS = 300, MAX_MS = 1200, STALE_MS = 3000, FRAME_MS = 33;
const now = () => performance.now();
const reduced = () => { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch { return false; } };

// ---------------------------------------------------------------- numbers from the app's own words
// "1,234" -> 1234 (thousands), "+12.3" -> 12.3 (sign, 1 decimal), "0.0" -> 0 (1 decimal); null when it isn't a number
export function parseNum(s) {
  const t = String(s ?? '').trim();
  const m = /^([+\-−]?)([\d,]*\.?\d+)$/.exec(t.replace('−', '-'));
  if (!m) return null;
  const v = parseFloat(m[2].replace(/,/g, '')) * (m[1] === '-' ? -1 : 1);
  if (!Number.isFinite(v)) return null;
  const dot = m[2].indexOf('.');
  return { v, d: dot < 0 ? 0 : m[2].length - dot - 1, s: m[1] === '+', g: m[2].includes(',') || Math.abs(v) >= 1000 };
}
function fmt(v, o) {
  const d = o.d || 0;
  let x = Math.abs(v) < 0.5 * Math.pow(10, -d) ? 0 : v;
  let s = o.g ? Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : Math.abs(x).toFixed(d);
  if (o.p) s = s.padStart(o.p, '0');
  const neg = x < 0 && Number(s.replace(/,/g, '')) !== 0;
  return (neg ? '−' : (o.s ? '+' : '')) + s + (o.u || '');
}
const optsOf = el => ({ d: +el.dataset.d || 0, s: el.dataset.s === '1', p: +el.dataset.p || 0, g: el.dataset.g === '1', u: el.dataset.u || '' });

// a number that glides: key = where it is (panel + reading), str = the app's own words for it ("1,234", "+0.0", "41")
export function num(key, str, o = {}) {
  const p = o.v !== undefined ? (o.v === null ? null : { v: o.v, d: o.d || 0, s: !!o.s, g: Math.abs(o.v) >= 1000 }) : parseNum(str);
  if (!p) return `<b>${esc(str ?? '—')}</b>`;
  const op = { d: p.d, s: p.s || /^\+/.test(String(str || '')), p: o.p || 0, g: p.g, u: o.u || '' };
  return `<b data-tw="${esc(key)}" data-to="${p.v}" data-d="${op.d}"${op.s ? ' data-s="1"' : ''}${op.p ? ` data-p="${op.p}"` : ''}${op.g ? ' data-g="1"' : ''}`
    + `${o.deg ? ' data-deg="1"' : ''}${op.u ? ` data-u="${esc(op.u)}"` : ''}>${esc(fmt(p.v, op))}</b>`;
}
// a slanted-cell bar (n cells) whose fill glides: f = 0..1 (null = empty)
export function bar(key, f, n = 20, cls = '') {
  const v = f === null || f === undefined || !Number.isFinite(+f) ? null : Math.max(0, Math.min(1, +f));
  return `<div class="fsg ${cls}" style="--n:${n}"><i${v === null ? '' : ` data-tw="${esc(key)}" data-to="${v}" data-k="p"`} style="--p:${v ?? 0}"></i></div>`;
}
// the speed arc: 24 ticks round 270°, its fill glides with the speed (f = 0..1 of the mode's top speed)
export function arc(key, f) {
  const v = f === null || f === undefined || !Number.isFinite(+f) ? null : Math.max(0, Math.min(1, +f));
  const A0 = Math.PI * 0.75, SW = Math.PI * 1.5, R = 60, C = 75;
  const pt = (a, r) => `${(C + Math.cos(a) * r).toFixed(1)} ${(C + Math.sin(a) * r).toFixed(1)}`;
  let t = '';
  for (let i = 0; i <= 24; i++) { const a = A0 + SW * i / 24; t += `<path d="M${pt(a, 66)}L${pt(a, i % 6 ? 70 : 74)}" class="${i % 6 ? 'mn' : 'mj'}"/>`; }
  const d = `M${pt(A0, R)}A${R} ${R} 0 1 1 ${pt(A0 + SW, R)}`;
  return `<svg class="farc" viewBox="0 0 150 150" aria-hidden="true"><path d="${d}" class="bg"/>${t}`
    + `<path d="${d}" class="fill" pathLength="100"${v === null ? '' : ` data-tw="${esc(key)}" data-to="${v}" data-k="arc"`} style="stroke-dasharray:${((v ?? 0) * 100).toFixed(2)} 100"/></svg>`;
}
// the heading tape: a mark every 10°, letters and numbers every 30°, the caret in the middle; it slides with the heading
let TAPE = '';
export function tape(key, deg) {
  if (!TAPE) {
    const NM = { 0: 'N', 90: 'E', 180: 'S', 270: 'W' };
    for (let a = -180; a <= 540; a += 10) {
      const n = ((a % 360) + 360) % 360, big = n % 30 === 0;
      TAPE += `<i class="tk${big ? ' big' : ''}" style="left:${((a + 180) * 0.2).toFixed(1)}rem"></i>`;
      if (big) TAPE += `<span class="lb${n % 90 ? '' : ' card'}" style="left:${((a + 180) * 0.2).toFixed(1)}rem">${NM[n] ?? n / 10}</span>`;
    }
  }
  const v = deg === null || deg === undefined || !Number.isFinite(+deg) ? null : ((+deg % 360) + 360) % 360;
  return `<div class="ftape"><div class="marks"${v === null ? '' : ` data-tw="${esc(key)}" data-to="${v}" data-k="hdg" data-deg="1"`} style="--h:${v ?? 0}">${TAPE}</div><i class="caret"></i></div>`;
}

// ---------------------------------------------------------------- g-force: a single wild reading is held back
// (the 12-09 records: 52.6 g for one second against a 15.5 g limit, the seconds round it 6-14 g) - a reading over 1.6x
// the ship's limit is shown only when the next one is up there too; the same reading drawn twice keeps its answer
const GH = new Map();
export function gClean(key, g, lim) {
  if (g === null || !Number.isFinite(g)) return g;
  const h = GH.get(key) || { raw: null, out: null };
  if (h.raw === g) return h.out;
  let out = g;
  if (lim > 0 && Math.abs(g) > 1.6 * lim && !(h.raw !== null && Math.abs(h.raw) > 1.6 * lim) && h.out !== null) out = h.out;
  GH.set(key, { raw: g, out });
  return out;
}

// ---------------------------------------------------------------- the glide
function shownOf(st, t) {
  if (t >= st.t0 + st.dur) return st.to;
  const k = (t - st.t0) / st.dur;
  return st.from + (st.to - st.from) * k;
}
function write(el, v) {
  const k = el.dataset.k;
  if (k === 'p') { const s = v.toFixed(4); if (el.__tw !== s) { el.__tw = s; el.style.setProperty('--p', s); } }
  else if (k === 'arc') { const s = (v * 100).toFixed(2); if (el.__tw !== s) { el.__tw = s; el.style.strokeDasharray = s + ' 100'; } }
  else if (k === 'hdg') { const s = (((v % 360) + 360) % 360).toFixed(2); if (el.__tw !== s) { el.__tw = s; el.style.setProperty('--h', s); } }
  else { let x = v; if (el.dataset.deg === '1') x = ((Math.round(x) % 360) + 360) % 360; const s = fmt(x, optsOf(el)); if (el.__tw !== s) { el.__tw = s; el.textContent = s; } }
}
function tick() {
  raf = 0;
  const t = now();
  if (t - lastTick < FRAME_MS) { raf = requestAnimationFrame(tick); return; }
  lastTick = t;
  let moving = false;
  for (const [key, list] of EL) {
    const st = ST.get(key);
    if (!st) continue;
    const v = shownOf(st, t);
    st.shown = v;
    if (t < st.t0 + st.dur) moving = true;
    for (const el of list) write(el, v);
  }
  if (moving) raf = requestAnimationFrame(tick);
}
// after every draw: new targets start gliding from what is on screen now; what didn't change keeps going
export function runTweens(root = document) {
  const t = now(), jump = reduced();
  EL = new Map();
  for (const el of root.querySelectorAll('[data-tw]')) {
    const key = el.dataset.tw, to = +el.dataset.to;
    if (!Number.isFinite(to)) continue;
    let l = EL.get(key); if (!l) EL.set(key, l = []); l.push(el);
    let st = ST.get(key);
    if (!st) { ST.set(key, st = { to, from: to, shown: to, t0: t, dur: 0, at: t }); continue; }
    if (st.to === to) continue;
    const cur = shownOf(st, t);
    const gap = t - st.at;
    st.at = t;
    if (jump) { st.from = st.shown = st.to = to; st.t0 = t; st.dur = 0; continue; }
    let from = cur;
    // (a heading goes the short way round: 350 -> 10 is 20° on, not 340° back)
    if (el.dataset.deg === '1') { const dd = ((to - cur) % 360 + 540) % 360 - 180; from = to - dd; }
    // (a value that sat still for a while (a parked ship, then a throttle-up) glides over one ordinary reading's time,
    //  never jumps: the time since its last change is not the time between readings then)
    st.from = from; st.to = to; st.t0 = t; st.dur = gap > STALE_MS ? 1000 : Math.max(MIN_MS, Math.min(MAX_MS, gap * 0.95));
  }
  // (every element shows its glide's value now, before the page is painted: a fresh element never flashes the target)
  for (const [key, list] of EL) { const st = ST.get(key); if (st) { const v = shownOf(st, t); st.shown = v; for (const el of list) { el.__tw = undefined; write(el, v); } } }
  if (!raf) { lastTick = 0; raf = requestAnimationFrame(tick); }
}
