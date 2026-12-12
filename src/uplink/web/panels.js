// Toad Uplink pack 14 screen: what each panel shows, from the model the app sends (the same models its old
// screen drew). Our own code. Colours only for real states: mint OK, amber watch it, red danger / help,
// cyan allies, grey off.
import { esc, stc, act, frac, seg, thin, chip, dot, tip, btn, ph, icon, arr } from './util.js';
import * as ctl from './controls.js';   // the shared MFD-style controls (to-do 29)
import { powerCols, tiles, diag, groupKeys } from './mfdctl.js';   // the MFD controls you can press (to-do 2 + 5)
import * as FN from './flightnum.js';   // (owner 2026-12-09: flight numbers, not dials, and they glide)

const pctOf = f => ((frac(f) ?? 0) * 100).toFixed(1) + '%';
const has = v => v !== null && v !== undefined && v !== '';
const KIND_VERB = { medic: 'needs a medic', backup: 'needs backup', fuel: 'needs fuel', mining: 'needs mining help' };
const SEP = ' · ';
// (to-do 71: the squads a server takes: six with a new one, A-D with an older one)
export const sqLetters = pa => (pa && pa.sqMax >= 6 ? ['A', 'B', 'C', 'D', 'E', 'F'] : ['A', 'B', 'C', 'D']);
// a member's health and fuel colour (as the app's own: health red under 30, amber under 60; fuel red under 15, amber under 30)
export const pctState = (v, red, amber) => (v < 0 ? 'grey' : v < red ? 'red' : v < amber ? 'amber' : 'ok');
// "Fleet 919" -> "F919" (a short ally tag on the map)
const shortOrg = o => { const w = String(o || '').trim().split(/\s+/); return w.length > 1 ? w.map(x => /^\d+$/.test(x) ? x : x[0]).join('').toUpperCase() : String(o || '').toUpperCase(); };

// a panel: its frame (the worst state inside colours it), header band and body
export function frame(id, m, body, o = {}) {
  m = m || {};
  const st = o.state || m.state || 'green';
  const head = o.noHead ? '' : ph(o.title ?? m.title ?? '', o.sub ?? m.sub ?? '', o.right ?? m.right ?? '');
  return `<section class="panel ${stc(st)} ${o.cls || ''}" data-id="${esc(id)}">${head}<div class="pb ${o.pb || ''}">${body}</div></section>`;
}
const empty = t => `<div class="empty">${esc(t)}</div>`;

// ---------------------------------------------------------------- gauges as number tiles
function tape(deg) {
  // the compass tape: 120 degrees across the tile, the marker in the middle at the heading
  let s = '';
  const d0 = Number(deg) || 0;
  const NAMES = { 0: 'N', 90: 'E', 180: 'S', 270: 'W' };
  for (let a = Math.ceil((d0 - 60) / 10) * 10; a <= d0 + 60; a += 10) {
    const x = 50 + (a - d0) / 120 * 100;
    const n = ((a % 360) + 360) % 360;
    const big = n % 30 === 0;
    s += `<i class="tk${big ? ' big' : ''}" style="left:${x.toFixed(2)}%"></i>`;
    if (big && x > 6 && x < 94) s += `<span class="lb" style="left:${x.toFixed(2)}%">${NAMES[n] ?? n}</span>`;
  }
  return `<div class="tape"><div class="ticks">${s}</div><i class="mk"></i></div>`;
}
function cells10(f, st) {
  const n = Math.round((frac(f) ?? 0) * 10);
  let s = '';
  for (let i = 0; i < 10; i++) s += `<i${i < n ? ' class="on"' : ''}></i>`;
  return `<div class="cells10 ${stc(st)}">${s}</div>`;
}
function scaleBar(g) {
  const z = arr(g.zones);
  if (!z.length) return seg(g.frac);
  const tot = z.reduce((a, q) => a + Math.max(0.01, Number(q.to ?? q.b ?? 1) - Number(q.from ?? q.a ?? 0)), 0) || 1;
  const parts = z.map(q => `<i class="${stc(q.state)}" style="flex:${(Math.max(0.01, Number(q.to ?? q.b ?? 1) - Number(q.from ?? q.a ?? 0)) / tot).toFixed(3)} 1 0"></i>`).join('');
  return `<div class="scale">${parts}${has(g.frac) ? `<b style="--v:${pctOf(g.frac)}"></b>` : ''}</div>`;
}
const isWord = v => /[A-Za-z]{3,}/.test(String(v ?? ''));

// ---------------------------------------------------------------- ROUND GAUGES (owner 2026-12-08: "make any gauge
// like speed, boost, altitude, fuel ... any of them that would make sense to be a gauge. and make sure that the gauge
// makes sense for what its tracking"). Each kind of reading gets the dial that kind has in a real cockpit or car (our
// own drawings): a TANK (hydrogen, quantum) reads E ½ F; a LEVEL in % (boost, health, oxygen, hunger, thirst) 0 50
// 100; both with their own low end marked amber and red (the same points the app turns the tile amber / red at).
// SPEED is a speedometer to the mode's top speed (SCM 300, NAV 1,200 m/s; a ground vehicle 60 m/s); G-FORCE 0 to the
// ship's limit, the hard end marked; VERTICAL SPEED a climb-and-sink dial (0 at the top, right = climbing, the scale
// tighter near 0); ALTITUDE an altimeter (0-9 round the face: long hand = hundreds of metres, short hand = thousands,
// the mark on the rim = ten-thousands); HEADING a compass card that turns under a fixed mark; BODY TEMP, HEART,
// OUTSIDE, PRESSURE and GRAVITY their own range with the healthy band green. Words (AIR, ZONE, WHERE, COUPLED, IN
// SPACE ...) stay words. The numbers round the face are page text (never under 0.75rem), the drawing is SVG.
const gp = (a, r) => { const t = a * Math.PI / 180; return [100 + r * Math.cos(t), 100 + r * Math.sin(t)]; };
const g1 = n => String(Math.round(n * 10) / 10);
function garc(a1, a2, r) {
  if (a2 < a1) [a1, a2] = [a2, a1];
  if (a2 - a1 < 0.05) return '';
  if (a2 - a1 > 359.8) a2 = a1 + 359.8;
  const [x1, y1] = gp(a1, r), [x2, y2] = gp(a2, r);
  return `M${g1(x1)} ${g1(y1)}A${r} ${r} 0 ${a2 - a1 > 180 ? 1 : 0} 1 ${g1(x2)} ${g1(y2)}`;
}
const gnum = v => { const n = parseFloat(String(v ?? '').replace(/,/g, '').replace(/[^0-9.+\-]/g, '')); return Number.isFinite(n) ? n : null; };
const g01 = x => Math.max(0, Math.min(1, x));
const glab = (x, y, vb, t, c = '') => `<i class="lb${c ? ' ' + c : ''}" style="left:${g1(x / 2)}%;top:${g1(y / vb * 100)}%">${esc(t)}</i>`;
const gline = (a, r1, r2, c) => { const [x1, y1] = gp(a, r1), [x2, y2] = gp(a, r2); return `<line x1="${g1(x1)}" y1="${g1(y1)}" x2="${g1(x2)}" y2="${g1(y2)}" class="${c}"/>`; };
// (owner 2026-12-09: "redesign the gauges based on how gauges actually look for flight and all that in planes in real
//  life and make them a bit larger to fill the space better", in our own colours) every dial is a round cockpit
//  instrument, drawn in a SQUARE 200 x 200 box (so it fills its card: the old 200 x 150 arc left part of the card
//  empty): a bezel ring, a dark face, the scale's ticks and numbers INSIDE the rim, white on the face as on a real
//  aircraft's gauges, the green / amber / red arcs painted along the rim where the app turns the reading amber or red,
//  a white needle with a counterweight turning on a hub in the middle, and the exact reading in a small window (the
//  counter window real instruments have) where the needle never goes. The instruments: AIRSPEED (VELOCITY, SPEED),
//  the ALTIMETER (three hands), the HEADING INDICATOR (the card turns under a fixed ship and the lubber mark), the
//  VERTICAL SPEED indicator (0 at 9 o'clock, UP round the top, DOWN round the bottom), the G-METER, the tanks (E to F)
//  and the levels (0 to 100); body temperature, heart, outside, pressure, gravity the same way. The numbers are page
//  text (never under 0.75rem); the state colour (green, amber, red) shows on the hub cap, the window's number and the
//  card, the needle stays white.
const VB = 200, TK = 86, LR = 55;
// a point `al` along the direction a from the middle and `ac` across it
const pa = (a, al, ac) => { const t = a * Math.PI / 180, c = Math.cos(t), s = Math.sin(t); return [100 + al * c - ac * s, 100 + al * s + ac * c]; };
const pts = l => l.map(q => g1(q[0]) + ',' + g1(q[1])).join(' ');
const face = () => '<circle cx="100" cy="100" r="98" class="bz"/><circle cx="100" cy="100" r="90" class="fc"/>';
const needle = (a, len = 80) => `<polygon points="${pts([pa(a, len, 0), pa(a, len - 12, 2.1), pa(a, 6, 3.4), pa(a, -15, 4.6), pa(a, -21, 0), pa(a, -15, -4.6), pa(a, 6, -3.4), pa(a, len - 12, -2.1)])}" class="ndl"/>`;
const hub = () => '<circle cx="100" cy="100" r="8" class="hub"/><circle cx="100" cy="100" r="3" class="hub2"/>';
const tick = (a, big) => gline(a, big ? 72 : 79, TK, big ? 'mj' : 'mn');
// a sweep instrument: k = where the needle points (0..1, null = no reading), bands = [from, to, colour] along the rim,
// labs = [k, words] (the numbers), tk = [k, big] ticks (or n ticks with every m-th big); 270° from 7:30 round to 4:30,
// the reading's window in the gap at the bottom (cy = its middle, % of the box); extra = drawn under the needle
function sweep(o) {
  const A0 = o.a0 ?? 135, SW = o.sw ?? 270;
  const at = k => A0 + SW * k;
  let s = face();
  for (const z of o.bands || []) { const d = garc(at(g01(z[0])), at(g01(z[1])), 82.5); if (d) s += `<path d="${d}" class="bd ${z[2]}"/>`; }
  const tk = o.tk || Array.from({ length: (o.n || 20) + 1 }, (_, i) => [i / (o.n || 20), i % (o.m || 5) === 0]);
  for (const [k, big] of tk) s += tick(at(k), big);
  s += o.extra || '';
  if (o.k != null) s += needle(at(o.k));
  s += hub();
  const labs = (o.labs || []).map(([k, t]) => { const [x, y] = gp(at(k), o.lr || LR); return glab(x, y, VB, t); }).join('') + (o.words || '');
  return { svg: s, labs, vb: VB, cy: o.cy ?? 82, cx: o.cx };
}
// n + 1 evenly spread numbers from lo to hi, as [k, words]
const spread = (lo, hi, n, f = x => String(Math.round(x * 100) / 100)) => Array.from({ length: n + 1 }, (_, i) => [i / n, f(lo + (hi - lo) * i / n)]);
const minus = s => s.replace(/^-/, '−');
const lowBands = (ok, warn) => [[0, warn / 100, 'red'], [warn / 100, ok / 100, 'amber']];
const TANKS = new Set(['HYDROGEN', 'HYDROGEN FUEL', 'QUANTUM', 'QUANTUM FUEL', 'FUEL']);
const PCT = { BOOST: [30, 10], HEALTH: [60, 30], OXYGEN: [50, 25], HUNGER: [40, 15], THIRST: [40, 15], HYDRATION: [40, 15], NUTRITION: [40, 15], HULL: null, SHIELDS: null };
const fmtN = n => (Math.round(n * 10) / 10).toLocaleString('en-US');
// a range with a healthy middle: bands from the points where the app turns amber and red
const midBands = (lo, hi, redLo, ambLo, ambHi, redHi) => {
  const k = v => (v - lo) / (hi - lo);
  return [[0, k(redLo), 'red'], [k(redLo), k(ambLo), 'amber'], [k(ambLo), k(ambHi), 'green'], [k(ambHi), k(redHi), 'amber'], [k(redHi), 1, 'red']];
};
const OUT_ZONES = [[0, 0.125, 'red'], [0.125, 0.375, 'amber'], [0.375, 0.75, 'green'], [0.75, 0.875, 'amber'], [0.875, 1, 'red']];
// (owner 2026-12-09, ~13:55: "scrap the guages and decode the way that the reference does all of these numbers and make
//  them the same way": every FLIGHT reading is a plain number with a slanted-cell bar or a tape under it, and it glides
//  (flightnum.js). The ON FOOT levels keep their dials.)
const FLY = new Set(['SPEED', 'VELOCITY', 'G-FORCE', 'G-LOAD', 'VERTICAL SPEED', 'VERTICAL', 'ALTITUDE', 'HEADING', 'HYDROGEN', 'HYDROGEN FUEL',
  'QUANTUM', 'QUANTUM FUEL', 'FUEL', 'BOOST']);
const isFly = g => FLY.has(String(g && g.label || '').toUpperCase().trim());
// which dial a reading gets (null = it stays a number tile or words)
function dialOf(g) {
  const L = String(g.label || '').toUpperCase().trim(), kind = g.kind || '';
  if (FLY.has(L)) return null;
  const raw = has(g.value) ? String(g.value) : '', v = gnum(raw), f = frac(g.frac), none = !raw || raw === '—';
  const word = !none && isWord(raw);
  if (TANKS.has(L)) {
    if (word) return null;
    // (a fuel quantity gauge: E ½ F, a big tick every quarter, the low end red and amber)
    return sweep({ k: none ? null : f ?? (v !== null ? g01(v / 100) : null), n: 16, m: 4, bands: lowBands(30, 15),
      labs: [[0, 'E'], [0.5, '1/2'], [1, 'F']] });
  }
  if (Object.prototype.hasOwnProperty.call(PCT, L)) {
    const lo = PCT[L];
    const k = none ? null : f ?? (v !== null ? g01(v / 100) : null);
    if (word && k === null) return null;
    return sweep({ k, n: 20, m: 4, bands: lo ? lowBands(lo[0], lo[1]) : [], labs: spread(0, 100, 5) });
  }
  if (L === 'SPEED' || L === 'VELOCITY') {
    if (word) return null;
    const right = String(g.right || '').toUpperCase();
    const top = /KM\/H/.test(right) ? 60 : (right === 'NAV' || (right !== 'SCM' && v !== null && Math.abs(v) > 300)) ? 1200 : 300;
    const k = none || v === null ? null : g01(Math.abs(v) / top);
    return airspeed(k, top);
  }
  if (L === 'G-FORCE' || L === 'G-LOAD') {
    if (word) return null;
    let lim = 9;
    if (v !== null && f !== null && f > 0.02 && f < 0.999) lim = Math.abs(v) / f;
    lim = Math.max(1, Math.round(lim * 10) / 10);
    const deflt = Math.abs(lim - 9) < 0.15;
    const bands = deflt ? [[5 / 9, 8 / 9, 'amber'], [8 / 9, 1, 'red']] : [[0.8, 0.95, 'amber'], [0.95, 1, 'red']];
    // (a g-meter: a tick every whole g (half g under 5) up to the ship's limit, whole numbers at a round step, the hard
    //  end amber and red)
    const step = [1, 2, 3, 5, 10, 20].find(s => lim / s <= 5) || 50, sub = lim < 5 ? 0.5 : 1;
    const tk = [];
    for (let x = 0; x <= lim + 1e-6; x += sub) tk.push([x / lim, Math.abs(x / step - Math.round(x / step)) < 1e-6]);
    tk.push([1, true]);
    const labs = [];
    for (let x = 0; x <= lim + 1e-6; x += step) labs.push([x / lim, String(x)]);
    return sweep({ k: none || v === null ? null : g01(Math.abs(v) / lim), bands, tk, labs });
  }
  if (L === 'VERTICAL SPEED' || L === 'VERTICAL') {
    if (word) return null;
    return vsi(none || v === null ? null : v);
  }
  if (L === 'BODY' || L === 'BODY TEMP') {
    if (word) return null;
    return sweep({ k: none || v === null ? null : g01((v - 30) / 12), bands: midBands(30, 42, 35, 36, 38, 39.5), n: 12, m: 3, labs: spread(30, 42, 4) });
  }
  if (L === 'HEART') {
    if (word) return null;
    return sweep({ k: none || v === null ? null : g01(v / 200), bands: midBands(0, 200, 35, 45, 120, 160), n: 20, m: 5, labs: spread(0, 200, 4) });
  }
  if (L === 'OUTSIDE') {
    if (word) return null;
    const zs = arr(g.zones).map(z => Array.isArray(z) ? z : [z.from ?? z.a, z.to ?? z.b, z.state]).filter(z => z.length === 3);
    return sweep({ k: none || v === null ? null : g01((v + 80) / 160), bands: (zs.length ? zs : OUT_ZONES).map(z => [Number(z[0]), Number(z[1]), stc(z[2]) === 'ok' ? 'green' : stc(z[2])]),
      n: 16, m: 4, labs: spread(-80, 80, 4, x => minus(String(x))) });
  }
  if (L === 'PRESSURE' || L === 'GRAVITY') {
    if (word) return null;
    return sweep({ k: none || v === null ? null : g01(v / 2), n: 20, m: 5, labs: spread(0, 2, 4) });
  }
  if (L === 'ALTITUDE') {
    if (word) return null;
    const unit = String(g.unit || '').toLowerCase();
    return altimeter(none || v === null ? null : Math.abs(v) * (unit === 'km' ? 1000 : 1));
  }
  if (L === 'HEADING') {
    if (word) return null;
    const d = gnum(g.deg) ?? v;
    return compass(none || d === null ? null : d);
  }
  return null;
}
// VELOCITY: an airspeed indicator from 0 to the mode's top speed (SCM 300, NAV 1,200 m/s, a ground vehicle 60 km/h),
// a number every sixth of it, a tick every thirtieth
function airspeed(k, top, o = {}) {
  return sweep(Object.assign({ k, n: 30, m: 5, labs: spread(0, top, 6, x => String(Math.round(x))) }, o));
}
// VERTICAL SPEED: as an aircraft's VSI. 0 at 9 o'clock; climbing turns the needle up round the top, sinking down round
// the bottom, to 100 m/s at 3 o'clock either way; the scale tighter near 0 (a square root), so a gentle climb still
// shows and a dive stays on the face. UP and DN on the left; the reading in a window on the right, where the needle
// only goes at a full climb or dive
function vsi(v) {
  const kv = x => Math.sign(x) * Math.sqrt(Math.min(Math.abs(x), 100) / 100);
  const at = x => 180 + 165 * kv(x);
  let s = face();
  for (const x of [0, 1, 2, 3, 5, 10, 15, 20, 30, 40, 50, 75, 100]) { const big = [0, 5, 20, 50, 100].includes(x); s += tick(at(x), big); if (x) s += tick(at(-x), big); }
  if (v !== null) s += needle(at(v));
  s += hub();
  let labs = glab(...gp(180, LR), VB, '0');
  for (const x of [20, 50]) labs += glab(...gp(at(x), LR), VB, String(x)) + glab(...gp(at(-x), LR), VB, String(x));
  labs += glab(...gp(212, 31), VB, 'UP', 'w') + glab(...gp(148, 31), VB, 'DN', 'w');
  return { svg: s, labs, vb: VB, cy: 50, cx: 71, cls: 'vsi' };
}
// ALTITUDE: an altimeter. 0-9 round the face; the long needle goes round once per 1,000 m (hundreds), the short wide
// hand once per 10,000 m (thousands), the thin pointer with the triangle at the rim once per 100,000 m (ten-thousands);
// the exact height in the window under the hub
function altimeter(m) {
  let s = face();
  for (let i = 0; i < 50; i++) s += tick(-90 + i * 7.2, i % 5 === 0);
  let labs = '';
  for (let i = 0; i < 10; i++) labs += glab(...gp(-90 + i * 36, LR), VB, String(i));
  if (m !== null) {
    const ten = -90 + (m % 100000) / 100000 * 360, th = -90 + (m % 10000) / 10000 * 360, hu = -90 + (m % 1000) / 1000 * 360;
    s += `<polygon points="${pts([pa(ten, 88, 0), pa(ten, 75, 5.5), pa(ten, 75, 1), pa(ten, 0, 1), pa(ten, 0, -1), pa(ten, 75, -1), pa(ten, 75, -5.5)])}" class="hand t"/>`;
    s += `<polygon points="${pts([pa(th, 52, 0), pa(th, 42, 6.5), pa(th, 8, 4.5), pa(th, -10, 4.5), pa(th, -10, -4.5), pa(th, 8, -4.5), pa(th, 42, -6.5)])}" class="hand"/>`;
    s += needle(hu, 80);
  }
  s += hub();
  return { svg: s, labs, vb: VB, cy: 67, cls: 'alt' };
}
// HEADING: a heading indicator. The card (N 3 6 E 12 15 S 21 24 W 30 33) turns under the fixed ship in the middle and
// the lubber mark at the top, so the way you face is always up; a mark every 45° on the bezel; the exact heading in
// the window at the bottom
function compass(deg) {
  const d = deg === null ? 0 : ((Number(deg) % 360) + 360) % 360;
  let s = face();
  for (let b = 0; b < 360; b += 5) s += gline(-90 + b - d, b % 30 === 0 ? 72 : b % 10 === 0 ? 76 : 80, TK, b % 10 === 0 ? 'mj' : 'mn');
  for (const a of [45, 135, 225, 315]) s += `<polygon points="${pts([pa(-90 + a, 88, 0), pa(-90 + a, 96.5, 3.5), pa(-90 + a, 96.5, -3.5)])}" class="mk"/>`;
  s += `<polygon points="${pts([pa(-90, 70, 0), pa(-90, 89, 5.5), pa(-90, 89, -5.5)])}" class="lub"/>`;
  s += '<path d="M100 74L104 93L125 100.5L125 106L104 103.5L102.5 118L110.5 122.5L110.5 126L100 124L89.5 126L89.5 122.5L97.5 118L96 103.5L75 106L75 100.5L96 93Z" class="pln"/>';
  let labs = '';
  // (the card's letters and numbers, except the one passing behind the window at the bottom)
  if (deg !== null) for (let b = 0; b < 360; b += 30) {
    const a = ((-90 + b - d) % 360 + 360) % 360;
    if (Math.abs(a - 90) < 24) continue;
    const t = { 0: 'N', 90: 'E', 180: 'S', 270: 'W' }[b] || String(b / 10);
    labs += glab(...gp(a, LR), VB, t, b === 0 ? 'n' : b % 90 ? 'mi' : '');
  }
  return { svg: s, labs, vb: VB, cy: 83, cls: 'cmp' };
}
function dialHTML(dl, val, unit, cls = dl.cls || '') {
  const cx = dl.cx != null ? `;--cx:${g1(dl.cx)}%` : '';
  return `<div class="dial${cls ? ' ' + cls : ''}" style="--vb:${dl.vb};--cy:${g1(dl.cy)}%${cx}"><svg viewBox="0 0 200 ${dl.vb}" aria-hidden="true">${dl.svg}</svg>${dl.labs}`
    + `<div class="in num box"><b>${esc(val)}</b>${unit ? `<small>${esc(unit)}</small>` : ''}</div></div>`;
}

export function tile(g, o = {}) {
  const st = g.state || 'green';
  const kind = g.kind || '';
  const val = has(g.value) ? g.value : '—';
  const right = g.right ? `<em class="${stc(g.rightState || st)}">${esc(g.right)}</em>` : '';
  // (o.nodial: COCKPIT's ship row, owner 2026-12-09 "completely rework the cockpit screen": numbers, never a dial)
  const dl = o.wide || o.nodial ? null : dialOf(g);
  if (dl) {
    const words = g.note || g.sub || '';
    const ttl0 = g.note ? `${g.label}: ${g.note}` : (g.sub ? `${g.label}: ${g.sub}` : '');
    return `<div class="tile dg ${stc(st)}"${tip(ttl0)}><div class="t"><span>${esc(g.label)}</span>${right}</div><div class="dw">${dialHTML(dl, val, g.unit || '')}</div>`
      + `${words ? `<div class="s dgs">${esc(words)}</div>` : ''}</div>`;
  }
  const v2 = has(g.value2) ? `<span class="v2 ${stc(g.state2 || st)}"><b>${esc(g.value2)}</b>${g.unit2 ? `<small>${esc(g.unit2)}</small>` : ''}</span>` : '';
  // (a flight reading: its number glides; o.key = the panel it is on, so the same reading on two panels glides apart)
  const fly = !!(o.key && (isFly(g) || (o.nodial && gnum(String(val)) !== null))), key = (o.key || '') + ':' + String(g.label || '');
  let vb = `<b>${esc(val)}</b>`, gfr = null;
  if (fly) {
    const L = String(g.label).toUpperCase().trim();
    if (L === 'HEADING') { if (has(g.deg) && Number.isFinite(+g.deg) && !isWord(val)) vb = FN.num(key, null, { v: Math.round(+g.deg), p: 3, deg: true, u: '°' }); }
    else if (/^G-/.test(L)) { const gi = gInfo(key, g); if (gi.p) { vb = FN.num(key, val, { v: gi.v, d: gi.p.d }); gfr = gi.f; } }
    else vb = FN.num(key, val);
  }
  const v = `<div class="v${isWord(val) && !g.unit ? ' word' : ''} num">${vb}${g.unit ? `<small>${esc(g.unit)}</small>` : ''}${v2}</div>`;
  let bar = '';
  if (fly) {
    // (the reference way: slanted cells, thin for a rate, fat for a tank; the heading a sliding tape; none on a plain row)
    if (o.plain) bar = '';
    else if (kind === 'tape') bar = has(g.deg) && !isWord(val) ? FN.tape(key + ':tape', +g.deg) : '';
    else if (kind !== 'text' && (has(g.frac) || gfr !== null)) bar = FN.bar(key + ':bar', gfr ?? frac(g.frac), kind === 'seg' || kind === 'segbar' ? 14 : 20, kind === 'segbar' ? 'fat' : kind === 'seg' ? '' : 'thin');
  }
  else if (kind === 'tape') bar = tape(g.deg);
  else if (kind === 'seg') bar = has(g.frac) ? cells10(g.frac, st) : '';
  else if (kind === 'scale') bar = scaleBar(g);
  else if (kind !== 'text' && has(g.frac)) bar = seg(g.frac, kind === 'segbar' ? 'fat' : '');
  const t = `<div class="t"><span>${esc(g.label)}</span>${right}</div>`;
  const ttl = g.note ? `${g.label}: ${g.note}` : (g.sub ? `${g.label}: ${g.sub}` : '');
  if (o.wide && kind === 'segbar') {
    return `<div class="tile wide ${stc(st)}"${tip(ttl)}><div class="lt">${t}${v}</div><div class="rt">${g.note ? `<div class="s">${esc(g.note)}</div>` : `${seg(g.frac, 'fat')}${g.sub ? `<div class="s">${esc(g.sub)}</div>` : ''}`}</div></div>`;
  }
  let foot = '';
  if (g.note) foot = `<div class="note">${esc(g.note)}</div>`;
  else if (bar) foot = (g.sub && kind !== 'tape' ? `<div class="s">${esc(g.sub)}</div>` : '') + `<div class="foot1">${bar}</div>`;
  else if (g.sub) foot = `<div class="s">${esc(g.sub)}</div>`;
  return `<div class="tile ${stc(st)}"${tip(ttl)}>${t}${v}${foot}</div>`;
}
// a panel of gauges: bare (the tiles stand on the page like panels) or inside a panel (no corner ticks)
export function gauges(id, m, cols, o = {}) {
  let gl = arr(m && m.gauges);
  // (owner 2026-12-09, "the guages dont work": in open space the game freezes the heading (the 12-08 records: it moved
  //  once in 13 minutes of flying) and sends 0 for vertical speed, so both say IN SPACE there, as ALTITUDE does)
  const inSpace = gl.some(g => /^ALTITUDE$/i.test(String(g.label || '').trim()) && /IN SPACE/i.test(String(g.value || '')));
  if (inSpace) gl = gl.map(g => /^(HEADING|VERTICAL SPEED|VERTICAL)$/i.test(String(g.label || '').trim())
    ? { ...g, value: 'IN SPACE', unit: '', kind: 'text', deg: null, frac: null, right: '', note: '', sub: /^HEADING$/i.test(g.label) ? 'no heading in open space' : 'no up or down in space' } : g);
  if (o.skip) gl = gl.filter(g => !o.skip.test(String(g.label || '').trim()));
  const wide = cols === 1;
  const t = gl.map(g => tile(g, { wide, key: id, plain: id === 'mfdbar', nodial: !!o.nodial })).join('');
  const grid = `<div class="tiles" style="--cols:${Math.max(1, Math.min(cols || 4, gl.length || 1))}" data-cols="${cols || 4}" data-n="${gl.length}">${t}</div>`;
  if (o.bare) return grid;
  return frame(id, m, grid, { cls: 'gp' });
}

// ---------------------------------------------------------------- VELOCITY, BOOST, G-FORCE, HYDROGEN as numbers
// (owner 2026-12-09 ~13:55: "scrap the guages ... the most important reading for me as the pilot are speed, boost,
//  g forces and hydrogen fuel"; then "decode the way that the reference does all of these numbers and make them the
//  same way"). As the reference reads them: the speed a big number under a thin arc of 24 ticks (its share of the
//  mode's top speed: NAV 1,200, else SCM 300 m/s), the boost and the g-force big numbers over slanted-cell bars, the
//  hydrogen a big % over a fat cell bar; every number and bar glides between the feed's readings (flightnum.js).
//  Our own code, in our own colours: mint, amber when low or near the limit, red when empty or over it.
// the ship's g limit (the app sends the value and its share of the limit), and a wild single reading held back
const LIM = new Map();
function gInfo(key, g) {
  const p = FN.parseNum(g && g.value), f = frac(g && g.frac);
  let lim = LIM.get(key) || 0;
  if (p && f !== null && f > 0.02 && f < 0.999) { lim = Math.round(Math.abs(p.v) / f * 2) / 2; LIM.set(key, lim); }
  if (!p) return { p: null, v: null, f: null, lim };
  const v = FN.gClean(key, p.v, lim || 9);
  const L = lim || 9, a = Math.abs(v);
  return { p, v, f: Math.min(1, a / L), lim, st: a >= 0.95 * L ? 'red' : a >= 0.8 * L ? 'amber' : 'ok' };
}
const gOf = fm => arr(fm && fm.gauges).find(g => /^G-(FORCE|LOAD)$/i.test(String(g.label || '').trim()));
const numOr = (key, val) => (has(val) && FN.parseNum(val)) ? FN.num(key, val) : `<b>${esc(has(val) ? val : '—')}</b>`;
function speedBlk(k, m) {
  const ln = String(m.line || ''), sv = gnum(m.value), none = sv === null || !has(m.value) || m.value === '—';
  const nav = /\bNAV mode\b/.test(ln) || (!/\bSCM mode\b/.test(ln) && sv !== null && Math.abs(sv) > 300);
  const unit = String(m.unit || '').toUpperCase() || (nav ? 'NAV' : '');
  return `<div class="fspd"><div class="fring">${FN.arc(k + ':arc', none ? null : g01(Math.abs(sv) / (nav ? 1200 : 300)))}`
    + `<div class="fbig num">${numOr(k + ':spd', m.value)}${unit ? `<small>${esc(unit)}</small>` : ''}</div></div>`
    + `${m.line ? `<div class="ln sub">${esc(m.line)}</div>` : ''}</div>`;
}
function boostBlk(k, m) {
  const bf = frac(m.boost), st = bf === null ? 'grey' : stc(m.bstate || 'green');
  const word = /\bboosting\b/i.test(String(m.sub || '')) ? 'BOOSTING' : bf === null ? '' : st === 'ok' ? 'READY' : 'LOW';
  return `<div class="fblk ${st}"><div class="t"><span>BOOST</span>${word ? `<em>${word}</em>` : ''}</div>`
    + `<div class="v num">${numOr(k + ':bo', m.bval)}${bf === null ? '' : '<small>%</small>'}</div>${FN.bar(k + ':bob', bf, 20)}</div>`;
}
function gBlk(k, g) {
  const i = gInfo(k + ':g', g || {});
  const st = i.v === null ? 'grey' : i.st;
  return `<div class="fblk ${st}"><div class="t"><span>G-FORCE</span>${i.lim ? `<em>LIMIT ${esc(String(i.lim))} G</em>` : ''}</div>`
    + `<div class="v num">${i.p ? FN.num(k + ':g', g.value, { v: i.v, d: i.p.d }) : `<b>${esc(g && has(g.value) ? g.value : '—')}</b>`}${i.p ? '<small>g</small>' : ''}</div>`
    + `${FN.bar(k + ':gb', i.f, 12)}</div>`;
}
function fuelBlk(k, g, big) {
  g = g || {};
  const st = stc(g.state || 'green'), f = frac(g.frac);
  return `<div class="fblk ${st}${big ? ' tank' : ''}">${big ? '' : `<div class="t"><span>HYDROGEN</span>${g.right ? `<em>${esc(g.right)}</em>` : ''}</div>`}`
    + `<div class="v num">${numOr(k + ':h2', g.value)}${g.unit ? `<small>${esc(g.unit)}</small>` : ''}</div>${FN.bar(k + ':h2b', f, 14, 'fat')}`
    + `${big && (g.note || g.sub) ? `<div class="s">${esc(g.note || g.sub)}</div>` : ''}</div>`;
}
// VELOCITY (the big window's FLIGHT): the speed big on the left; BOOST and G-FORCE stacked on the right
export function velocity(id, m, fm) {
  const body = `<div class="fly">${speedBlk(id, m)}<div class="fside">${boostBlk(id, m)}${gBlk(id, gOf(fm))}</div></div>`;
  return frame(id, m, body, { cls: 'vel fv' });
}
// HYDROGEN FUEL: the tank's % big over its fat cell bar, what the tanks are for under it
export function fuelDial(id, m) {
  const g = arr(m && m.gauges)[0] || {};
  return frame(id, { title: g.label || 'HYDROGEN FUEL', state: g.state || 'green', sub: '', right: '' },
    `<div class="ffuel">${fuelBlk(id, { ...g, right: g.right || '' }, true)}</div>`, { cls: 'fuel ff' });
}

// SPEED + BOOST + G-FORCE + HYDROGEN on one card (the XENEON EDGE's FLIGHT; owner 2026-12-09: these four are the
// pilot's most important readings, so all four sit together): the speed big on the left, the other three stacked
export function speedFuel(id, m, fm, flm) {
  const g = arr(fm && fm.gauges)[0] || {};
  const body = `<div class="fly">${speedBlk(id, m)}<div class="fside">${boostBlk(id, m)}${gBlk(id, gOf(flm))}${fuelBlk(id, g, false)}</div></div>`;
  return frame(id, m, body, { cls: 'vel fv sf' });
}

// ---------------------------------------------------------------- YOUR SHIP (FLIGHT, GROUND)
function vrow(r) {
  const st = r.state || 'green';
  const mid = r.chip ? `<div>${chip(r.chip, st, st !== 'green' && st !== 'ok')}</div>` : seg(r.frac);
  return `<div class="vr ${stc(st)}"><span class="l">${esc(r.label)}</span>${mid}<span class="r num">${esc(has(r.value) ? r.value : '—')}</span></div>`;
}
export function vehicle(id, m) {
  const chips = arr(m.chips).map(c => chip(c.text, c.state, c.fill)).join('');
  const nm = `<div class="nm"><h1 class="fit">${esc(m.name || '')}</h1><div class="chips">${chips}</div></div>`;
  const mk = m.line ? `<div class="mk sub">${esc(m.line)}</div>` : '';
  const stg = `<div class="stg"><div data-holo="vehicle" class="holo-slot"></div>${m.heading ? `<div class="hdg">${esc(m.heading)}</div>` : ''}</div>`;
  const ship = arr(m.ship).map(vrow).join('');
  const you = arr(m.you).map(vrow).join('');
  // (one column across when there is only one: a ground vehicle has no SHIP rows)
  const colsH = [ship && `<div><div class="sub colh">${esc(m.shipCap || 'SHIP')}</div>${ship}</div>`, you && `<div><div class="sub colh">YOU</div>${you}</div>`].filter(Boolean);
  const rows = colsH.length ? `<div class="rows${colsH.length === 1 ? ' one' : ''}">${colsH.join('')}</div>` : '';
  const why = (!m.on && m.why) ? `<div class="why">${esc(m.why)}</div>` : '';
  return frame(id, m, `${nm}${mk}${why}${stg}${rows}${m.credit ? `<div class="credit">${esc(m.credit)}</div>` : ''}`, { cls: 'veh' });
}

// ---------------------------------------------------------------- CONTROLS and POWER (what the game says)
const twoLines = s => { const t = String(s || ''); const i = t.indexOf(' '); return (t.length > 8 && i > 0) ? `${esc(t.slice(0, i))}<br>${esc(t.slice(i + 1))}` : esc(t); };
// a power cell's short name, for narrow cells (the same short names as the bar at the bottom)
const SHORT = { 'POWER PLANT': 'PWR', WEAPONS: 'WPN', THRUSTERS: 'THR', SHIELDS: 'SHLD', QUANTUM: 'QDRV', 'QUANTUM DRIVE': 'QDRV', 'LIFE SUPPORT': 'LIFE',
  RADAR: 'RADR', COOLERS: 'COOL', COOLER: 'COOL', GRAVITY: 'GRAV', 'TRACTOR BEAM': 'TRAC', MINING: 'MINE', SALVAGE: 'SALV' };
const shortName = s => { const t = String(s || '').toUpperCase().trim(); return SHORT[t] || t.split(/\s+/)[0].slice(0, 4); };
export function cells(id, m, o = {}) {
  const cl = arr(m.cells);
  let inner;
  if (cl.length && cl[0].style === 'toggle') {
    inner = cl.map(c => {
      const st = c.state || 'green';
      const on = c.knob !== 'off' && st !== 'grey';
      let bars = '';
      for (let i = 0; i < 8; i++) bars += `<i${on ? ' class="on"' : ''}></i>`;
      return `<div class="pw ${stc(st)}"${tip(`${c.label}: ${c.value}`)}><span class="l"><span class="full">${twoLines(c.label)}</span><span class="sh">${esc(shortName(c.label))}</span></span><div class="bars">${bars}</div><span class="w${c.flash ? ' flash' : ''}">${esc(c.value)}</span></div>`;
    }).join('');
  } else {
    inner = cl.map(c => {
      const st = c.state || 'green';
      return `<div class="cw ${stc(st)}"${tip(`${c.label}: ${c.value}`)}><span class="l">${esc(c.label)}</span><div class="w${c.flash ? ' flash' : ''}">${dot(st)}<span>${esc(c.value)}</span></div><i class="u"></i></div>`;
    }).join('');
  }
  const body = cl.length ? `<div class="cells" style="--n:${cl.length}" data-n="${cl.length}">${inner}</div>` : empty(m.why || 'Nothing from the game yet.');
  if (o.bodyOnly) return body;
  return frame(id, m, body, { cls: 'cel' });
}

// ---------------------------------------------------------------- PERSONAL SYSTEMS (ON FOOT)
function healthRing(m) {
  const C = 2 * Math.PI * 80;
  const f = frac(m.health) ?? 0;
  // (2026-12-09: dead = grey, the word DEAD)
  const st = m.dead ? 'grey' : m.down ? 'red' : (m.healthState || 'green');
  return `<div class="ring ${stc(st)}" style="color:var(--c)"><svg viewBox="0 0 204 204">
    <circle cx="102" cy="102" r="94" fill="none" stroke="currentColor" stroke-opacity=".40" stroke-width="5" stroke-dasharray="0.8 9.04"/>
    <circle cx="102" cy="102" r="80" fill="none" stroke="currentColor" stroke-opacity=".12" stroke-width="8"/>
    <circle cx="102" cy="102" r="80" fill="none" stroke="currentColor" stroke-width="8" stroke-dasharray="${(C * f).toFixed(1)} ${(C * (1 - f) + 0.01).toFixed(1)}" transform="rotate(-90 102 102)" style="filter:drop-shadow(0 0 4px currentColor)"/>
    <circle cx="102" cy="102" r="66" fill="none" stroke="currentColor" stroke-opacity=".18"/></svg>
    <div class="in"><b class="num">${esc(has(m.healthValue) ? m.healthValue : '—')}</b><i>${m.dead ? 'DEAD' : m.down ? 'DOWN' : 'HEALTH'}</i></div></div>`;
}
function ecg(m) {
  // a heart line: flat when down, else beats across the box (more when the heart races)
  if (m.down || m.dead || !has(m.heart)) return `<div class="ecg"><svg viewBox="0 0 244 74" preserveAspectRatio="none"><polyline fill="none" stroke="currentColor" stroke-width="1.6" points="0,44 244,44"/></svg></div>`;
  const n = Math.max(1, Math.min(4, Number(m.beats) || 2));
  const w = 244 / n;
  const flat = [];
  for (let i = 0; i < n; i++) {
    const x = i * w, k = w / 122;
    for (const [a, b] of [[0, 44], [22, 44], [28, 40], [34, 44], [46, 44], [50, 52], [56, 10], [62, 62], [67, 44], [80, 44], [88, 37], [98, 44], [122, 44]]) flat.push(`${(x + a * k).toFixed(1)},${b}`);
  }
  return `<div class="ecg"><svg viewBox="0 0 244 74" preserveAspectRatio="none"><defs><pattern id="ecgGrid" width="12.2" height="12.2" patternUnits="userSpaceOnUse"><path d="M 12.2 0 L 0 0 0 12.2" fill="none" stroke="#8fd14f" stroke-opacity=".08"/></pattern></defs>
    <rect x="0" y="0" width="244" height="74" fill="url(#ecgGrid)"/><polyline fill="none" stroke="currentColor" stroke-width="1.6" style="filter:drop-shadow(0 0 2px currentColor)" points="${flat.join(' ')}"/></svg></div>`;
}
function rws(rows) { return `<div class="rws">${arr(rows).map(r => `<div class="rw ${stc(r.state)}"><span class="l">${esc(r.label)}</span><span class="r">${esc(r.value)}</span></div>`).join('')}</div>`; }
export function personal(id, m, ui = {}) {
  const hs = m.heartState || 'green';
  const heart = `<div class="heart ${stc(hs)}" style="color:var(--c)"><div class="hh sub"><span>HEART RATE</span><span class="tc">${esc(m.heartWord || '')}</span></div>
    <div class="hv num"><b>${esc(has(m.heart) ? m.heart : '—')}</b><small>BPM</small></div>${ecg(m)}</div>`;
  const ds = m.drugState || 'green';
  const drug = `<div class="drug ${stc(ds)}"><div class="dh sub"><span>DRUG LEVEL</span><b>${esc(m.drug || '')}</b></div>${seg((Number(m.drugLit) || 0) / 10)}${m.drugNote ? `<div class="dn">${esc(m.drugNote)}</div>` : ''}</div>`;
  // YOUR HELP CALL: what your Ctrl+Alt+H call asks for, and the way to change it
  const open = m.call && m.call !== 'none';
  let cb;
  if (!m.linked && !ui.demo) {
    cb = `<p>Sign in to ASOP first (SETTINGS), then hold <kbd>Ctrl+Alt+H</kbd> in the game to call for help.</p>${btn('Open settings', 'page', 'settings', { st: 'red' })}`;
  } else {
    cb = `<p>${open ? 'Your help call is open: your party and Spacetoads can see it.' : 'Hold <kbd>Ctrl+Alt+H</kbd> in the game to call for help.'}</p>
      <div class="ask"><span class="sub">Your calls ask for</span>${chip(m.kind || 'ANY HELP', 'red')}</div>
      <div class="hint">Change it with the HELP buttons on HELP CALLS</div>${btn('Open help calls', 'page', 'calls', { st: 'red' })}`;
  }
  const mycall = `<div class="mycall"><div class="box red">${ph('YOUR HELP CALL', open ? String(m.call) : 'none open')}${cb}</div></div>`;
  const where = (m.sys && m.place) ? `${m.sys} › ${m.place}` : (m.right || '');
  const body = `<div class="top2">${healthRing(m)}${heart}</div>${drug}${rws(m.rows)}${mycall}`;
  return frame(id, m, body, { cls: 'pers', right: where });
}
export function rowsPanel(id, m) { return frame(id, m, rws(m.rows), { cls: 'rwp', pb: 'scroll' }); }

// ---------------------------------------------------------------- EVENT LOG
export function log(id, m) {
  const rows = arr(m.rows).map(r => {
    const tx = r.key ? `${esc(r.pre)}<em>${esc(r.key)}</em>${esc(r.post)}` : esc(r.text);
    return `<div class="lr ${stc(r.state)}"><span class="tm">${esc(r.time)}</span>${dot(r.state)}<span class="tx">${tx}</span></div>`;
  }).join('');
  return frame(id, m, rows || empty(m.empty || 'Nothing yet.'), { cls: 'log' });
}

// ---------------------------------------------------------------- CHARACTER
function gi(it, picUrl) {
  const p = it.pic && picUrl ? ` style="background-image:url('${esc(picUrl(it.pic))}')"` : '';
  const q = Number(it.qty) > 1 ? ` x${it.qty}` : '';
  return `<div class="gi"${tip([it.name, it.l1, it.line].filter(Boolean).join(SEP))}><span class="pic"${p}></span><div class="nm">${esc(it.name)}${esc(q)}<small>${esc(it.slot ? it.slot + SEP + (it.l1 || '') : it.l1 || '')}</small></div></div>`;
}
export function person(id, m, ui = {}) {
  const k = m._kit || {};
  const ar = k.armor || {};
  const facts = [];
  // (owner 2026-12-09, the Xeneon's ON FOOT: health and heart sit beside the figure there (PERSONAL SYSTEMS is in a
  //  blade); class xo = shown only on the strip (xeneon.css), as the normal window has PERSONAL SYSTEMS next to it)
  if (k.known && k.any) {
    const hs = m.dead ? 'grey' : m.down ? 'red' : (m.healthState || 'green');
    facts.push(`<div class="fact xo hp ${stc(hs)}"><span class="sub">HEALTH</span><b>${esc(m.dead ? 'DEAD' : m.down ? 'DOWN' : has(m.healthValue) ? m.healthValue : '—')}</b>${seg(m.health)}</div>`);
    facts.push(`<div class="fact xo ${stc(m.heartState)}"><span class="sub">HEART</span><b>${esc(has(m.heart) ? m.heart + ' bpm' : '—')}</b></div>`);
    facts.push(`<div class="fact"><span class="sub">ARMOR</span><b>${esc(ar.word || '—')}</b></div>`);
    facts.push(`<div class="fact"><span class="sub">PROTECTION</span><b>${esc(ar.cut || '—')}</b>${seg((Number(ar.pct) || 0) / 100)}</div>`);
    facts.push(`<div class="fact ${stc(ar.tempState)}"><span class="sub">SUIT TEMP</span><b>${esc(ar.temp || '—')}</b></div>`);
  } else {
    facts.push(`<div class="fact hp ${stc(m.healthState)}"><span class="sub">HEALTH</span><b>${esc(has(m.healthValue) ? m.healthValue : '—')}</b>${seg(m.health)}</div>`);
    facts.push(`<div class="fact ${stc(m.heartState)}"><span class="sub">HEART</span><b>${esc(has(m.heart) ? m.heart + ' bpm' : '—')}</b></div>`);
  }
  // (WATCH IT: why the kit is amber, in words: the suit's temperature, else the first piece that needs a look)
  if (k.warn === 'amber' || k.warn === 'red') {
    const bad = arr(k.wear).find(it => it.state === 'amber' || it.state === 'red');
    const why = ar.tempState === 'amber' ? 'too hot or cold for your suit' : bad ? (bad.line || bad.name || 'check your kit') : 'check your kit';
    facts.push(`<div class="fact ${stc(k.warn)}"><span class="sub">WATCH IT</span><b>${esc(why)}</b></div>`);
  }
  // (owner 2026-12-08: the kit's list is gone: point at a body part (or tap it) and its card shows what's on it,
  //  with the details: hurt.js. The figure has the whole card; a line on it says how)
  const why = k.known && k.any ? '' : (m.gearWhy || m.why || '');
  const hint = k.known && k.any ? 'Point at a body part (or tap it) to see what\'s on it' : why;
  // (.fwhere: where you are, in the figure's top right corner; only on the Xeneon strip, where the card's title bar makes way)
  const body = `<div class="figcol"><div class="fig">${m.sub ? `<div class="fwhere">${esc(m.sub)}</div>` : ''}<div data-holo="person" class="holo-slot"></div>${hint ? `<div class="fhint">${esc(hint)}</div>` : ''}</div><div class="facts">${facts.join('')}</div></div>`;
  return frame(id, m, body, { cls: 'chr' });
}

// ---------------------------------------------------------------- lists: CONTRACTS, LATEST POP-UPS
// to-do 4: each contract a card that opens into every step (MORE / LESS; on it = open, finished = shut until
// pressed; your choice is kept while the app runs), then this game's totals, blueprints and rewards waiting at home.
// A model without cards (an older app) still gets the one-line rows.
const ctOpen = new Map();
document.addEventListener('click', e => {
  const t = e.target.closest('[data-ctog]');
  if (!t) return;
  const card = t.closest('.li.contract');
  const k = t.dataset.ctog;
  const open = !card.classList.contains('open');
  ctOpen.set(k, open);
  document.querySelectorAll('.li.contract').forEach(c => { if (c.dataset.k === k) c.classList.toggle('open', open); });
});
function ctCard(r) {
  if (!r.key) return `<div class="li contract ${stc(r.state)}"><h3>${esc(r.head)}</h3>${r.line ? `<p>${esc(r.line)}</p>` : ''}</div>`;
  const active = r.state === 'green';
  const open = ctOpen.has(r.key) ? ctOpen.get(r.key) : active;
  const steps = arr(r.steps), got = arr(r.got);
  const chips = arr(r.chips).map(c => chip(c.t, c.st)).join('');
  const tl = steps.length ? `<div class="tl">${steps.map(s => `<div class="${esc(s.st)}"><span>${esc(s.t)}</span><time>${esc(s.when || '')}</time></div>`).join('')}</div>` : '';
  const gt = got.map(g => `<div class="got ${g.k === 'earn' ? 'earn' : ''}">${esc(g.t)}</div>`).join('');
  const tog = steps.length ? `<button class="tog" data-ctog="${esc(r.key)}"${tip('Show or hide every step')}><span class="m">MORE</span><span class="l">LESS</span></button>` : '';
  const next = r.next ? `<p class="nx">Next: ${esc(r.next)}</p>` : '';
  return `<div class="li contract ct ${stc(r.state)}${open ? ' open' : ''}" data-k="${esc(r.key)}">${tog}<h3>${esc(r.head)}</h3>` +
    `${chips ? `<div class="chips">${chips}</div>` : ''}${next}${r.meta ? `<p class="meta">${esc(r.meta)}</p>` : ''}<div class="ctmore">${tl}</div>${gt}</div>`;
}
export function list(id, m, o = {}) {
  const rows = arr(m.rows).map(ctCard).join('');
  let top = '', bottom = '';
  const t = m.totals;
  if (t) {
    top = `<div class="ctot"><div><b>${esc(t.done)}</b><span>done</span></div><div class="${t.failed ? 'red' : ''}"><b>${esc(t.failed)}</b><span>failed</span></div>` +
      `<div${tip('The rep your finished contracts paid, as written on each contract (an estimate)')}><b>${esc(t.rep)}</b><span>rep (est.)</span></div><div><b>${esc(t.bps)}</b><span>blueprints</span></div></div>`;
  }
  const bl = arr(m.blueprints), pl = arr(m.pickup);
  if (bl.length) bottom += `<div class="csect">BLUEPRINTS THIS GAME<span>${bl.length}</span></div><div class="cbl">${bl.map(b =>
    `<div class="${b.unknown ? 'unk' : ''}"><b>${esc(b.name)}</b><em>${esc(b.from)}${b.when ? SEP + esc(b.when) : ''}</em></div>`).join('')}</div>`;
  if (pl.length) bottom += `<div class="csect">TO PICK UP AT HOME<span>${pl.length}</span></div><div class="cbl">${pl.map(b =>
    `<div><b>${esc(b.name)}</b><em>${esc(b.from || 'contract unknown')}${b.when ? SEP + esc(b.when) : ''}</em></div>`).join('')}</div>`;
  if (rows && m.note) bottom += `<p class="cnote">${esc(m.note)}</p>`;
  return frame(id, m, rows ? top + rows + bottom : empty(m.empty || 'No contracts yet.'), { cls: 'lst ' + (o.cls || '') });
}
export function latest(id, m, ui = {}) {
  const rows = arr(m.items).map(r => `<div class="li ${stc(r.state)}"><h3>${esc(r.head)}</h3>${r.line ? `<p>${esc(r.line)}</p>` : ''}<span class="when">${esc(r.when || '')}</span></div>`).join('');
  const none = m.empty || (ui.linked === false ? 'Nothing yet. Sign in to ASOP (SETTINGS), and help calls show up here too.' : 'Nothing yet. Help calls show up here too, with their time.');
  return frame(id, m, rows || empty(none), { cls: 'lst' });
}

// ---------------------------------------------------------------- HELP CALLS (the page, the strip, SOCIAL's column)
export function callWhat(c) { return (c.down ? 'is down and ' : '') + (KIND_VERB[c.kind] || 'needs help'); }
export function callLine(c, name) {
  const b = [];
  if (c.where) b.push(c.where);
  if (c.ship) b.push(c.ship);
  if (c.same === true) b.push('same server as you'); else if (c.same === false) b.push('another server');
  if (name || !b.length) b.push('in-game name ' + (c.handle || ''));
  return b.join(SEP);
}
// (item 59: who a call went to, as a chip; ACCEPT = into their party too, ON MY WAY when you're in it or can't join it)
const TO_CHIP = { friends: 'TO FRIENDS', server: 'MY SERVER' };
const callTags = c => `${c.down ? chip('DOWN', 'red', true) : ''}${c.org ? chip(c.org, 'cyan') : ''}${TO_CHIP[c.to] ? chip(TO_CHIP[c.to], 'green') : ''}`;
function callAns(c, cls) {
  if (c.answered) return `<span class="ans">ON YOUR WAY</span>`;
  if (c.party === 'join') return btn('Accept', 'onway', c.id, { cls: cls + 'main', st: 'red', tip: `Joins ${c.name}'s party, copies ${c.handle || 'their game name'}, opens Spectrum and tells them you're on your way` });
  return btn('On my way', 'onway', c.id, { cls: cls + 'main', st: 'red', tip: `Copies ${c.handle || 'their game name'}, opens Spectrum and tells ${c.name} you're on your way` });
}
function callRow(c, big) {
  const say = (KIND_VERB[c.kind] || 'needs help');
  return `<div class="callrow ${big ? 'big' : ''} ${c.down ? 'red' : ''}"><div class="who"><div class="nmr"><b>${esc(c.name)}</b>${callTags(c)}<span class="say">${esc(say)}</span></div><p>${esc(callLine(c, big))}</p></div>${callAns(c, big ? 'lg ' : '')}</div>`;
}
// item 59: the card's tabs (CALLS / SEND TO / POP-UPS); m.ht = null (not linked) = the calls only, as before
const HTO = [['org', 'ORG', 'Every linked toad in the game'], ['friends', 'FRIENDS', 'Only your friends (FRIENDS card, + ADD)'], ['server', 'MY SERVER', 'Only toads on your game server']];
const HPOP = { backup: 'BACKUP CALLS', fuel: 'FUEL CALLS', mining: 'MINING CALLS', server: 'FROM MY SERVER' };
function helpBody(m, list) {
  const h = m.ht;
  if (!h) return list;
  const n = arr(m.calls).length;
  const tabs = ctl.mode([['calls', n ? `CALLS ${n}` : 'CALLS'], ['to', 'SEND TO'], ['pop', h.off ? `POP-UPS · ${h.off} OFF` : 'POP-UPS']], h.view, { a: 'hview', cls: 'ftabs htabs' });
  let body = list;
  if (h.view === 'to') {
    body = `<div class="hto">${HTO.map(([k, l, s]) => `<button class="hto-b${h.to === k ? ' on' : ''}"${act('hto', k)} aria-pressed="${h.to === k}"><b>${l}</b><span>${esc(s)}</span></button>`).join('')}</div>`
      + `<p class="why">Your help calls go to them. A call makes you a party if you have none, so ACCEPT puts helpers in it. One call per 30 seconds.</p>`;
  } else if (h.view === 'pop') {
    body = `<div class="fsw hpop">${ctl.row({ label: 'MEDIC, DOWN, ANY HELP', ctl: 'on', word: 'ALWAYS', tip: 'These always pop up' })}`
      + arr(h.pop).map(p => ctl.row({ label: HPOP[p.key] || p.key, ctl: p.on ? 'on' : 'off', a: 'hpop', arg: p.key,
        tip: p.key === 'server' ? 'Calls a toad sends to everyone on your game server' : (p.on ? 'Stops these popping up in the game' : 'Lets these pop up in the game') })).join('')
      + `</div><p class="why">Calls that don't pop up still show on CALLS.</p>`;
  }
  return tabs + `<div class="hbody">${body}</div>`;
}
export function calls(id, m) {
  const cl = arr(m.calls);
  const list = cl.length ? cl.map(c => callRow(c, true)).join('') : empty(m.empty || m.why || 'No open help calls right now.');
  return frame(id, m, helpBody(m, list), { cls: 'lst cls' + (m.ht ? ' h59' : '') });
}
export function beacons(id, m) {
  const cl = arr(m.calls);
  const list = cl.length ? cl.map(c => callRow(c, false)).join('') : empty(m.why || 'No open help calls right now.');
  return frame(id, m, helpBody(m, list), { cls: 'bcn' + (m.ht ? ' h59' : ''), pb: 'scroll' });
}
export function callsStrip(cl, more) {
  const head = `<span class="sh">${dot('red')}${cl.length + (more || 0)} HELP CALL${cl.length + (more || 0) === 1 ? '' : 'S'}</span>`;
  const items = cl.map(c => {
    const tags = callTags(c);
    const b = [c.where, c.ship, c.same === true ? 'same server' : c.same === false ? 'another server' : ''].filter(Boolean).join(SEP);
    const ans = callAns(c, 'sm ');
    return `<div class="call"><b>${esc(c.name)}</b>${tags}<span class="say">${esc(KIND_VERB[c.kind] || 'needs help')}</span>${b ? `<small class="ell">${esc(b)}</small>` : ''}${ans}</div>`;
  }).join('');
  return `<div class="strip calls red">${head}${items}</div>`;
}

// ---------------------------------------------------------------- the HELP keys (HELP CALLS)
const KEYS = [
  ['call', 'HELP CALL', 'sos', 'red', 'Calls C.R.O.A.K. for help, the same as holding Ctrl+Alt+H (press again to close your call)'],
  ['onmyway', 'ON MY WAY', 'onmyway', 'green', "Answers the newest help call: tells them you're on your way"],
  ['medic', 'MEDIC', 'medic', 'green', 'Your help calls ask for a medic (press again: any help)'],
  ['backup', 'BACKUP', 'backup', 'green', 'Your help calls ask for backup (press again: any help)'],
  ['fuel', 'FUEL', 'fuel', 'green', 'Your help calls ask for fuel (press again: any help)'],
  ['mining', 'MINING', 'mining', 'green', 'Your help calls ask for mining help (press again: any help)'],
];
export function keys(id, k = {}) {
  const off = k.state === 'grey';
  const body = KEYS.map(([key, label, ic, st, says]) => {
    const on = (key === 'call' && k.open) || (key === k.kind);
    return `<button class="key ${off ? 'grey' : st}${on ? ' on' : ''}"${act('key', key)}${tip(says)}>${icon(ic)}<b>${label}</b></button>`;
  }).join('') + `<div class="foot2">Hold <kbd>Ctrl+Alt+H</kbd> in the game for a help call</div>`;
  return frame(id, { title: k.title || 'HELP', sub: k.sub || '', state: k.state || 'green' }, body, { cls: 'keys' });
}

// ---------------------------------------------------------------- SETTINGS: the groups of tiles
const PIC_ICON = { link: 'link', unlink: 'link', help: 'help', name: 'name', stream: 'stream', check: 'check', apply: 'apply', tab: 'tab', readme: 'readme',
  live: 'live', radio: 'radio', demo: 'demo', socials: 'social', seen: 'seen', invites: 'invites', 'kind-any': 'sos', 'kind-medic': 'medic',
  'kind-backup': 'backup', 'kind-fuel': 'fuel', 'kind-mining': 'mining', update: 'update', back: 'onmyway', done: 'check', tray: 'tray', support: 'heart', mfdkeys: 'mfd' };
export const picIcon = p => { const s = String(p || '').replace(/-(off|shown)$/, ''); return PIC_ICON[s] || PIC_ICON[s.replace(/^kind-.*/, 'kind-any')] || 'dot'; };
export function setGroup(id, g) {
  const tiles = arr(g.tiles).map(t => {
    const st = t.state || (/-off$/.test(t.pic || '') ? 'grey' : 'green');
    return `<button class="stt ${stc(st)}${t.on ? ' on' : ''}"${act('btn', t.key)}${tip(t.tip)}${t.off ? ' disabled' : ''}>${icon(t.icon || picIcon(t.pic))}<b>${esc(t.label)}</b>${t.sub ? `<span>${esc(t.sub)}</span>` : ''}</button>`;
  }).join('');
  return frame(id, { title: g.title, sub: g.sub, state: 'green' }, `<div class="st-tiles">${tiles}</div>`, { cls: 'setp' });
}

// ---------------------------------------------------------------- MFD: four ship screens
function mbar(b) { return `<div class="mbar ${stc(b.state)}"><span class="l">${esc(b.label)}</span>${seg(b.frac)}<span class="r num">${esc(b.value)}</span></div>`; }
// a CONFIGURATION switch: the shared MFD-style setting row (to-do 29; was a rounded pill, .sw)
const sw = c => ctl.row(c);
export const screenName = k => SCREEN_NAMES[k] || String(k || '').toUpperCase();
const SCREEN_NAMES = { self: 'SELF STATUS', power: 'POWER', config: 'CONFIGURATION', weapons: 'WEAPONS', diag: 'DIAGNOSTICS' };
// (strip, owner 2026-12-09: a cockpit screen each) the warning lights that belong to each screen, lit from the status
// bar's own lights
// (POWER has none: its own pictures are those lights, and its columns need the height)
const MFD_CHIPS = { weapons: ['WPN', 'MISL', 'HIT'], config: ['PROX', 'QDRV', 'RADR'],
  diag: ['PWR', 'THR', 'SHLD', 'COOL', 'QDRV'] };
export function mfd(id, slot, screen, m, ui = {}, o = {}) {
  m = m || { title: SCREEN_NAMES[screen] || '', state: 'grey' };
  let body = '';
  if (screen === 'self') {
    const chips = arr(m.chips).map(c => `<span class="chip ${stc(c.state)}${c.flash ? ' flash' : ''}${c.state && c.state !== 'green' && c.state !== 'grey' ? ' fill' : ''}">${esc(c.text)}</span>`).join('');
    body = `<div class="chiprow">${chips}</div><div class="grid2"><div>${arr(m.bars).map(mbar).join('')}</div><div>${rws([...arr(m.rows), ...arr(m.rows2)]).replace('class="rws"', 'class="rws sm"')}</div></div>`;
  } else if (screen === 'power') {
    // (to-do 2 + 5: pip columns you can press; was the read-only cells)
    body = powerCols(m, ui.mfdctl || {}, o.narrow ? 'mfd' : false);
    m = { ...m, sub: '' };
  } else if (screen === 'diag') {
    body = diag(m, ui.mfdctl || {}, !!o.narrow);
    m = { ...m, title: 'DIAGNOSTICS', sub: '', right: '' };
  } else if (screen === 'config') {
    const tabs = m.tabs || {};
    const cfg = (ui.mfd && ui.mfd.cfg) || 'flight';
    const names = { flight: 'FLIGHT', gunnery: 'GUNNERY', hud: 'HUD' };
    const tb = ctl.tabs(Object.entries(names), cfg, { a: 'mfdcfg' });
    const list = arr(tabs[cfg]);

    // (to-do 2 + pack 21: every tab's rows can be pressed, FLIGHT, GUNNERY and HUD alike)
    body = `<div class="tabsw">${tb}</div>${tiles(list, ui.mfdctl || {})}`;
  } else if (screen === 'weapons') {
    const guns = arr(m.guns).map(g => `<div class="gun ${stc(g.state)}">${dot(g.state)}<span class="n">${esc(g.label)}</span><span class="r">${esc(g.value)}</span></div>`).join('');
    // (pack 21: DECOYS / NOISE are one-press rows: tap = launch, while MFD CONTROLS is on)
    const cm = [m.decoys && { ...m.decoys, key: 'decoy', push: true }, m.noise && { ...m.noise, key: 'noise', push: true }].filter(Boolean);
    const tail = cm.length ? tiles(cm, ui.mfdctl || {}) : '';
    // (owner 2026-12-09: GROUP 1-4 right of the group line, while there are guns and MFD CONTROLS has the keys)
    const gk = guns && ui.mfdctl && ui.mfdctl.keys && Object.prototype.hasOwnProperty.call(ui.mfdctl.keys, 'wg:1') ? groupKeys(ui.mfdctl) : '';
    // (the guns in one block: the card's gap goes between the group line, the guns and DECOYS / NOISE, not between
    // every gun, and on a short card the gun rows share what is left)
    body = `${m.group ? `<div class="whd${gk ? ' has-wg' : ''}"><b>${esc(m.group)}</b>${m.groupSub ? `<span class="sub">${esc(m.groupSub)}</span>` : ''}${gk}</div>` : ''}${guns ? `<div class="wguns" style="--n:${arr(m.guns).length}">${guns}</div>` : empty(m.empty || 'No guns sent for this ship.')}${tail}`;
  }
  if (o.narrow) {
    const have = Object.fromEntries(arr(o.chips).map(c => [c.text, c]));
    const crow = (MFD_CHIPS[screen] || []).map(t => { const c = have[t], s = c ? c.state : 'grey';
      return `<span class="mch${s === 'grey' ? '' : ' ' + stc(s)}${c && c.flash ? ' flash' : ''}">${esc(t)}</span>`; }).join('');
    const name = m.title || SCREEN_NAMES[screen];
    const pick = `<div class="mfdpick"><button class="btn"${act('mfd', { slot, dir: -1 })}${tip('Show the screen before this one')}>&#9664;</button>`
      + `<b>${esc(name)}</b><button class="btn"${act('mfd', { slot, dir: 1 })}${tip('Show the next screen')}>&#9654;</button></div>`;
    return frame(id, m, body, { cls: `mfd nar scr-${screen}`, noHead: true, state: 'green' })
      .replace('<div class="pb', `${crow ? `<div class="mchips">${crow}</div>` : ''}<div class="pb`).replace(/<\/section>$/, pick + '</section>');
  }
  const arrows = `<span class="mfdnav"><button class="btn sm"${act('mfd', { slot, dir: -1 })}${tip('Show the screen before this one')}>&#9664;</button><button class="btn sm"${act('mfd', { slot, dir: 1 })}${tip('Show the next screen')}>&#9654;</button></span>`;
  return frame(id, m, body, { cls: 'mfd', title: m.title || SCREEN_NAMES[screen], right: '' }).replace('</header>', arrows + '</header>');
}

// ---------------------------------------------------------------- members (SQUADS, the small SOCIAL panel)
function hv(v, red, amber, pct, lab) {
  const st = pctState(v, red, amber);
  const t = v < 0 ? '–' : `${v}${pct ? '%' : ''}`;
  return `<div class="hv ${st}"><span>${lab ? `<i>${esc(lab)}</i>` : ''}${t}</span>${thin(v < 0 ? 0 : v / 100, st)}</div>`;
}
// pack 17 (to-do 25): with a server that sends it (o.nd), the second line starts ON FOOT / IN SPACE SUIT / <SHIP> . PILOT,
// the second bar is FUEL in a seat and O2 on foot or in a suit (both labelled), and 30 s with no news = grey + how long;
// a squad lead (not the party leader, who has the star) gets a LEAD chip (to-do 8)
export function mrow(mb, o = {}) {
  const st = mb.state || 'green';
  const lead = (mb.slead && !mb.lead) ? `<span class="chip ok fill lead"${tip(`Squad ${mb.sq} lead: sends callouts to squad ${mb.sq}`)}>LEAD</span>` : '';
  // (item 1: with the GAME PARTY column the name has less room: a tag that isn't red goes to the second line)
  // (to-do 72: IN QUANTUM / SPOOLING already lead the second line, so their tag isn't repeated by the name)
  const tag = (mb.wq && (mb.tag === 'QUANTUM' || mb.tag === 'SPOOLING')) ? '' : mb.tag;
  const tagDown = !!(o.gp && tag && mb.tagState !== 'red');
  const tags = `${lead}${mb.you ? chip('YOU', 'green') : ''}${tag && !tagDown ? chip(tag, mb.tagState || 'amber', mb.tagState === 'red') : ''}${mb.ally ? chip(mb.ally, 'cyan') : ''}`;
  const star = mb.lead ? `<span class="star"${tip('Party leader')}>&#9733;</span>` : '';
  const stale = !!(o.nd && mb.stale && !mb.gone);
  const cls = `mrow ${stc(st)}${mb.ally && st !== 'grey' ? ' cyan' : ''}${o.sel ? ' sel' : ''}${mb.gone ? ' gone' : ''}${stale ? ' stale' : ''}`;
  let second = esc(mb.sline || mb.line || '');
  if (o.nd && !mb.gone && (mb.mv || stale)) {
    const bits = [];
    if (stale && mb.ago) bits.push(`<i class="ago">${esc(mb.ago)}</i>`);
    if (mb.mv) bits.push(`<b class="mv">${esc(mb.mv)}</b>`);
    if (mb.sline) bits.push(esc(mb.sline));
    second = bits.join(SEP);
  }
  // (to-do 72: the roster's "where" leads the second line: IN QUANTUM -> PYRO IV first, and DIFFERENT SERVER before
  //  anything, so a narrow row cuts the ship or the path, never these)
  if (mb.wq && !mb.gone) { const q = esc(mb.wq); second = second.split(SEP).filter(x => x !== q).join(SEP); second = `<b class="wq">${q}</b>${second ? SEP + second : ''}`; }
  if (mb.other && !mb.gone) second = `<b class="tg amber">DIFFERENT SERVER</b>${second ? SEP + second : ''}`;
  if (tagDown) second = `<b class="tg ${stc(mb.tagState || 'amber')}">${esc(tag)}</b>${second ? SEP + second : ''}`;
  const k2 = o.nd ? (mb.b2k || '') : '';
  const v2 = k2 ? Number(mb.b2 ?? -1) : Number(mb.fu ?? -1);
  const bar2 = k2 === 'O2' ? hv(v2, 25, 50, true, 'O2') : hv(v2, 15, 30, true, o.nd ? 'FUEL' : '');
  // (to-do 71: the leader drags a name onto a squad; app.js reads data-drag)
  const drag = o.drag ? ` data-drag="${esc(JSON.stringify({ ref: mb.ref, who: mb.name, sq: mb.sq || '' }))}"` : '';
  const sb = sayBubble(mb);
  return `<div class="${cls}${o.gp ? ' g4' : ''}${sb ? ' says' : ''}"${drag}${o.pick ? act('sel', mb.ref) : ''}${tip([mb.line, mb.path].filter(Boolean).join(SEP))}><div class="w"><div class="nm">${star}<b>${esc(mb.name)}</b>${tags}</div><small>${second}</small></div>${hv(Number(mb.hp ?? -1), 30, 60, false, o.nd ? 'HP' : '')}${bar2}${o.gp ? gpCell(mb, o.gpLead) : ''}${sb}</div>`;
}
// item 74: what someone SAID, as a bubble on their row for 7 s (its fade runs from when this PC got it: a redraw keeps the
// time it has left); "TO YOU" when they said it to you alone, "TO <NAME>" on your own when you said it to one person
export function sayBubble(mb) {
  const s = mb && mb.say;
  if (!s || !s.text) return '';
  const left = Math.min(7, Math.max(0, (Number(s.until) - Date.now()) / 1000));
  if (!(left > 0.2)) return '';
  const to = s.toYou ? '<i>TO YOU</i>' : s.to ? `<i>TO ${esc(String(s.to).toUpperCase())}</i>` : '';
  return `<span class="sayb${s.toYou ? ' you' : ''}${s.text === 'NEED A HAND' ? ' red' : ''}" style="animation-delay:-${(7 - left).toFixed(1)}s"${tip(s.toYou ? `${mb.name} said this to you alone` : '')}><b>${esc(s.text)}</b>${to}</span>`;
}

// item 1: the GAME PARTY column (the game's own party, read from each member's game): IN (+ LEADER), ASKED after the
// toad party leader's COPY NAME, COPY NAME (leader only: the member shares their in-game name), NO NAME (they don't),
// NOT YET, or a dash (not known: the game closed, an older app). Allies' ticks in cyan.
function gpCell(mb, gpLead) {
  const g = mb.game || '';
  if (g === 'in' || g === 'lead') {
    return `<div class="gp"${tip(g === 'lead' ? `${mb.name} leads the party in the game` : `${mb.name} is in the party in the game too`)}><b class="${mb.ally ? 'cyan' : ''}">&#10003; IN</b>${g === 'lead' ? '<i>LEADER</i>' : ''}</div>`;
  }
  if (!g) return `<div class="gp"${tip(`${mb.name}'s game has not said (game closed, or an older Toad Uplink)`)}><b class="grey">&ndash;</b></div>`;
  const ask = Number(mb.gpAsk ?? -1);
  if (ask >= 0) return `<div class="gp"${tip(`You copied ${mb.name}'s in-game name: invite them from F11 Contacts. Their tick comes when they accept.`)}><b class="amber">ASKED</b><i>${ask < 1 ? 'copied just now' : `copied ${ask} min ago`}</i></div>`;
  if (gpLead && mb.gameName) {
    return `<div class="gp">${btn('Copy name', 'soc', { act: 'gpcopy', ref: mb.ref }, { cls: 'gpc main', tip: `Copies ${mb.name}'s in-game name: then in the game, F11 Contacts, find them, invite` })}</div>`;
  }
  if (gpLead && !mb.you) return `<div class="gp"${tip(`${mb.name} doesn't share their in-game name (MY GAME NAME is off): ask them for it in Discord`)}><b class="grey">NO NAME</b><i>ask in Discord</i></div>`;
  return `<div class="gp"${tip(g === 'other' ? `${mb.name}'s game says they are in a game party, but not this one` : `${mb.name} is not in the party in the game yet`)}><b class="grey">NOT YET</b>${mb.you ? '<i>that\'s you</i>' : ''}</div>`;
}

// to-do 35: what contracts the party is on, one line per giver ("ON CONTRACT · FOXWELL · SHIP AMBUSH · 3 OF 4");
// only members who share it (MY PARTY SEES = FULL) count. Plain green: a contract is news, not a warning.
function ctLines(pa) {
  return arr(pa && pa.doing).map(d => `<div class="ctline"${tip(`${d.n} of ${pa.count} in your party ${d.n === 1 ? 'is' : 'are'} on a ${d.giver} contract`)}><span class="sub">ON CONTRACT</span><b>${esc(String(d.giver).toUpperCase())}${d.kind ? SEP + esc(String(d.kind).toUpperCase()) : ''}</b><span class="n num">${esc(d.n)} OF ${esc(pa.count)}</span></div>`).join('');
}

// ---------------------------------------------------------------- the small SOCIAL panel (COCKPIT, GROUND)
export function social(id, m) {
  const pa = m.party;
  let body = '';
  if (pa) {
    body += `<div class="pc"><span class="sub">PARTY</span><span class="code num">${esc(pa.code)}</span><span class="sub">${pa.private ? 'PRIVATE' : 'OPEN'}${SEP}${pa.count} OF ${pa.max}</span>${btn('Copy', 'soc', { act: 'copy' }, { cls: 'sm', tip: 'Copies your party code: friends type it in their Toad Uplink to join' })}</div>`;
    body += ctLines(pa);
    for (const sq of arr(m.squads)) {
      body += `<div class="grp sub">${esc(sq.name)}${sq.where ? SEP + esc(String(sq.where).toUpperCase()) : ''}</div>`;
      body += arr(sq.members).map(mb => mrow(mb)).join('');
    }
  } else if (m.can) {
    body += `<div class="why">${esc(m.hint || 'Make a party, or join a friend\'s with their code.')}</div>`;
  }
  for (const ak of arr(m.asks)) body += askRow(ak);
  if (!m.can && m.why) body += `<div class="why">${esc(m.why)}</div>`;
  const acts = [];
  if (m.can) {
    if (pa) {
      if (pa.canInvite) acts.push(btn('Invite', 'soc', { act: 'invite' }, { cls: 'sm' }));
      acts.push(btn('Party tools', 'soc', { act: 'tools' }, { cls: 'sm' }));
      acts.push(btn('Social page', 'page', 'social', { cls: 'sm' }));
    } else {
      acts.push(btn('New party', 'soc', { act: 'new' }, { cls: 'sm main' }));
      acts.push(btn('Join', 'page', 'social', { cls: 'sm', tip: 'Type a code on the SOCIAL page' }));
    }
  }
  if (acts.length) body += `<div class="acts">${acts.join('')}</div>`;
  return frame(id, m, body, { cls: 'soc' });
}
export function askRow(ak) {
  const inv = ak.kind === 'invite';
  const who = ak.from || '';
  const what = inv ? 'invites you to their party' : 'asks to join your party';
  const yes = btn(inv ? 'Join' : 'Let in', 'ask', { askId: ak.id, ans: 'yes', from: who, askKind: ak.kind }, { cls: 'sm main', tip: inv ? `Join ${who}'s party` : `Let ${who} in` });
  const no = btn('No', 'ask', { askId: ak.id, ans: 'no', from: who, askKind: ak.kind }, { cls: 'sm', st: 'grey', tip: inv ? `No to ${who}'s invite` : `Don't let ${who} in` });
  // (to-do 33: BLOCK says no too: the server drops what was waiting between the two of you)
  const blk = (ak.ref && (inv || ak.kind === 'request')) ? btn('Block', 'pblock', { ref: ak.ref, who }, { cls: 'sm', st: 'amber', tip: `No, and block ${who}: you stop seeing each other in Toad Uplink` }) : '';
  return `<div class="askrow"><div class="tx"><b>${esc(who)}</b> ${esc(what)}</div>${yes}${no}${blk}</div>`;
}
// to-do 33: a player's own tools (anyone in the party, about anyone else; a friend online): BLOCK, and REPORT
// once the server takes reports (rep)
export function ptools(p, lead, rep) {
  const bt = lead ? `Block ${p.name}: they are taken out of your party, and you stop seeing each other in Toad Uplink`
    : `Block ${p.name}: you stop seeing each other in Toad Uplink`;
  const rp = rep ? btn('Report', 'preport', { ref: p.ref, who: p.name }, { cls: 'sm', st: 'amber', tip: `Tell the Spacetoads owner about ${p.name} (only the owner sees it; they are not told)` }) : '';
  return `<div class="ptools"><span class="sub">PLAYER</span>${btn('Block', 'pblock', { ref: p.ref, who: p.name }, { cls: 'sm', st: 'amber', tip: bt })}${rp}</div>`;
}

// ---------------------------------------------------------------- SOCIAL page: YOUR PARTY across the top
// (nop: pack 17's NEXT OP line, made by ops.js; '' with an older server)
// (owner 2026-12-09, the Xeneon SOCIAL: part = 'top' = the bar across the top (who, the code, COPY CODE, HAVE A CODE?);
//  'info' = the left column under it (what to tell friends, GAME PARTY, NEXT OP); '' = all of it, as before)
export function partybar(id, m, nop = '', part = '') {
  const pa = m.party;
  let who, code, say, sayT, sayB = '';
  if (pa) {
    who = `<div class="who"><span class="sub">YOUR PARTY</span><b>${pa.private ? 'PRIVATE' : 'OPEN'}${SEP}${pa.count} OF ${pa.max}</b></div>`;
    const ch = String(pa.code || '').replace(/[^A-Za-z0-9]/g, '').split('');
    code = `<div class="codebox"${tip('Your party code')}>${ch.slice(0, 3).map(c => `<i>${esc(c)}</i>`).join('')}<i class="dash">&ndash;</i>${ch.slice(3).map(c => `<i>${esc(c)}</i>`).join('')}</div>`;
    sayT = `<div class="say"><b>Friends type this to join</b><span>${pa.lead ? 'you lead' : `${esc(m.leadName || 'someone else')} leads`}${SEP}a new party gets a new code</span></div>`;
    sayB = btn('Copy code', 'soc', { act: 'copy' }, { tip: 'Copies your party code' });
  } else {
    who = `<div class="who"><span class="sub">YOUR PARTY</span><b>${m.asked ? 'ASKED TO JOIN' : 'NONE YET'}</b></div>`;
    code = '';
    sayT = m.asked ? `<div class="say"><b>Asked to join ${esc(m.asked.code || '')}</b><span>waiting for its leader</span></div>` :
      `<div class="say"><b>Make a party, or type a friend's code</b><span>a party is up to 12, in squads of any size</span></div>`;
    if (m.asked) sayB = btn('Cancel', 'soc', { act: 'unask' }, { st: 'amber' });
  }
  say = sayT + sayB;
  const why = (!m.can && m.why) ? `<div class="say"><span>${esc(m.why)}</span></div>` : '';
  const gpb = (pa && pa.gp) ? gpStrip(pa, m.leadName) : '';   // item 1
  const have = m.can ? `<div class="have"><span class="sub">HAVE A CODE?</span><div data-keep="code"></div>${btn('Join', 'soc', { act: 'join' }, { cls: 'main', tip: 'Joins the party with the code you typed' })}${btn('New party', 'soc', { act: 'new' }, { tip: pa ? 'Makes a new party (you leave this one)' : 'Makes a new party with a new code' })}</div>` : '';
  if (part === 'top') return frame(id, m, `<div class="pbar xtop">${who}${code}${sayB}${why}${have}</div>`, { noHead: true, cls: 'pbr' });
  if (part === 'info') return frame(id, { ...m, title: 'YOUR PARTY', right: '' }, `<div class="pinfo">${pa ? '' : sayT}${gpb}${nop}</div>`, { cls: 'pinf' });
  return frame(id, m, `<div class="pbar">${who}${code}${say}${why}${nop}${gpb}${have}</div>`, { noHead: true, cls: 'pbr' });
}
// item 1: GAME PARTY in YOUR PARTY's bar: how many are in the party in the game too, and what to do next
function gpStrip(pa, leadName) {
  const n = Number(pa.gpIn || 0), of = Number(pa.count || 0), you = pa.gpYou || '';
  const inIt = you === 'in' || you === 'lead';
  const count = `<em>${esc(n)}</em> OF ${esc(of)} IN`;
  let big, b, s, t;
  if (pa.lead) {
    big = count;
    if (you === 'lead') { b = 'You lead it in the game too'; s = 'COPY NAME, then <kbd>F11</kbd> Contacts: invite.'; t = 'Press COPY NAME next to someone, then in the game open F11 Contacts, find them and invite them.'; }
    else if (inIt) { b = 'You\'re in it in the game'; s = 'Its leader in the game invites.'; t = 'Someone else leads the party in the game: they send the invites. COPY NAME gives you names to pass on.'; }
    else { b = 'Start it in the game'; s = 'In game <kbd>F11</kbd> Contacts: invite someone.'; t = 'In the game open F11 Contacts and invite someone: you lead the party in the game then. COPY NAME gives you their in-game names.'; }
  } else if (inIt) {
    big = count; b = 'You\'re in it in the game too'; s = `${esc(n)} of ${esc(of)} are in.`; t = '';
  } else {
    big = '<em class="amber">NOT IN YET</em>';
    b = `${esc(String(leadName || '').trim().split(/\s+/)[0] || 'Your leader')} will invite you`;
    s = 'Invite pops up: press <kbd>[</kbd> to accept.';
    t = `${n} of ${of} are in the party in the game. When the game's invite pops up, press [ (the game's accept key) to join it.`;
  }
  return `<div class="gpb"${tip(((t ? t + ' ' : '') + 'The ticks come from the game itself.'))}><div class="big"><span>GAME PARTY</span><b>${big}</b></div><div class="how"><b>${b}</b><span>${s}</span></div></div>`;
}

// ---------------------------------------------------------------- the Xeneon SOCIAL's left column: every squad's health
// (owner 2026-12-09, second pass: "get us close to" the other companion app's strip: SQUADS down the left = each squad
//  with where it is, each member's name with a HEALTH and a FUEL / O2 bar, to read at a glance; NEXT OP under it. Look
//  only: a member's own tools are a tap away in PARTY on the right, or on the map. Our own code.)
// (to-do 72: the strip's names get the roster's "where" when it matters, kept short so the name stays: QT / SPOOL
//  after the name (where the jump goes is in the row's tip and the PARTY list); OTHER SERVER takes the place of the
//  bars, which only show old numbers for someone on another server)
function sbWhere(mb) {
  if (mb.gone || mb.other || !mb.wq) return '';
  return `<i class="wx">${/^SPOOL/.test(String(mb.wq)) ? 'SPOOL' : 'QT'}</i>`;
}
export function sqBars(id, m, nop = '') {
  const pa = m.party;
  let list = '';
  // (why it can't is said once, in the party bar and PARTY: this column only says what will show here)
  if (!m.can) list = empty('Each squad\'s health and fuel show up here.');
  else if (!m.inParty) list = empty('No party yet. Press PARTY to make one, or to join with a friend\'s code.');
  else {
    const nd = !!(pa && pa.newData);
    list = `<div class="sbc"><span></span><span class="sub">HEALTH</span><span class="sub">${nd ? `FUEL${SEP}O2` : 'FUEL'}</span></div>`;
    // (third pass: every squad at the same place = the map's heading says it once; a squad somewhere else still says where;
    //  and the squads go compact: no title line, the squad's letter in its colour down the left of its members)
    const one = new Set(arr(m.squads).map(sq => String(sq.where || '')).filter(Boolean)).size <= 1;
    for (const sq of arr(m.squads)) {
      let rows = '';
      for (const mb of arr(sq.members)) {
        const hp = Number(mb.hp ?? -1), k2 = nd ? (mb.b2k || '') : '', v2 = k2 ? Number(mb.b2 ?? -1) : Number(mb.fu ?? -1);
        const stale = !!(nd && mb.stale && !mb.gone);
        const s1 = stale ? 'grey' : pctState(hp, 30, 60), s2 = stale ? 'grey' : k2 === 'O2' ? pctState(v2, 25, 50) : pctState(v2, 15, 30);
        const st = mb.state || 'green';
        const osv = !!(mb.other && !mb.gone);
        rows += `<div class="sbr ${stc(st)}${mb.ally && st !== 'grey' ? ' cyan' : ''}${mb.gone ? ' gone' : ''}${stale ? ' stale' : ''}"${tip([mb.line, mb.wq, mb.path].filter(Boolean).join(SEP))}>`
          + `<span class="nm">${mb.lead ? '<span class="star">&#9733;</span>' : ''}<b>${esc(mb.name)}</b>${sbWhere(mb)}</span>`
          + (osv ? `<i class="wx amber osv">OTHER SERVER</i>` : `${thin(hp < 0 ? 0 : hp / 100, s1)}${thin(v2 < 0 ? 0 : v2 / 100, s2)}`) + `</div>`;
      }
      if (one) {
        const nm = String(sq.name || ''), lt = (nm.match(/^squad\s+(\S+)$/i) || [])[1] || (/^no squad$/i.test(nm) ? '&ndash;' : esc(nm.slice(0, 1)));
        list += `<div class="sbq g ${stc(sq.state)}"><span class="sl"${tip(nm)}>${lt === '&ndash;' ? lt : esc(lt)}</span><div class="rs">${rows}</div></div>`;
        continue;
      }
      const sw = sq.where ? String(sq.where).toUpperCase() : '';
      list += `<div class="sbq ${stc(sq.state)}"><div class="sbh"><span class="sub tc">${esc(sq.name)}</span>${sw ? `<span class="sub dim">${esc(sw)}</span>` : ''}</div>${rows}</div>`;
    }
  }
  return frame(id, { ...m, title: 'SQUADS', right: '' }, `<div class="list">${list}</div>${nop}`, { cls: 'sbars' });
}

// ---------------------------------------------------------------- SOCIAL page: SQUADS down the left
// (o.strip, the Xeneon SOCIAL: this is PARTY on the right: its name bar says OPEN / PRIVATE . 9 OF 12, its tools go
//  across the top, and GAME PARTY's count and what to do next sit over the list (the bars are in SQUADS on the left))
export function squads(id, m, selRef, o = {}) {
  const pa = m.party;
  let list = '';
  if (!m.can) list = empty(m.why || 'Parties show up here while Star Citizen runs.');
  else if (!m.inParty) list = empty('You are not in a party. Make one, or type a friend\'s code above.');
  else {
    // (pack 17: FUEL . O2 and labelled bars with a server that sends on foot / in a seat; else as before)
    const nd = !!(pa && pa.newData);
    const gp = !!(pa && pa.gp), gpLead = !!(pa && pa.lead);   // (item 1: the GAME PARTY column, with a server and apps that know it)
    list = (o.strip && gp ? gpStrip(pa, o.leadName) : '') + ctLines(pa) + `<div class="colh${gp ? ' g4' : ''}"><span></span><span class="sub">HEALTH</span><span class="sub">${nd ? `FUEL${SEP}O2` : 'FUEL'}</span>${gp ? '<span class="sub">GAME PARTY</span>' : ''}</div>`;
    for (const sq of arr(m.squads)) {
      let rows = '';
      for (const mb of arr(sq.members)) {
        const sel = mb.ref === selRef;
        rows += mrow(mb, { pick: true, sel, nd, gp, gpLead, drag: !!(pa && pa.lead && !mb.you) });
        if (sel && pa && pa.lead && !mb.you) {
          const ks = sqLetters(pa).concat('').map(s => `<button class="k${(mb.sq || '') === s ? ' on' : ''}"${act('sq', { tool: 'squad', ref: mb.ref, who: mb.name, sq: s })}${tip(s ? `Put ${mb.name} in squad ${s}` : `Take ${mb.name} out of their squad`)}>${s || '&ndash;'}</button>`).join('');
          // (to-do 8: MAKE SQUAD LEAD / TAKE LEAD AWAY, for someone in a squad, with a server that has squad leads)
          const sl = (pa.sqLeads && /^[A-F]$/.test(mb.sq || '')) ? btn(mb.slead ? 'Take lead away' : 'Squad lead', 'sq', { tool: 'sqlead', ref: mb.ref, who: mb.name, sq: mb.sq },
            { cls: 'sm', tip: mb.slead ? `${mb.name} stops leading squad ${mb.sq}` : `Make ${mb.name} the lead of squad ${mb.sq}: they send callouts to that squad` }) : '';
          rows += `<div class="sqtools"><span class="sub">SQUAD</span>${ks}${btn('Make lead', 'sq', { tool: 'leader', ref: mb.ref, who: mb.name }, { cls: 'sm', tip: `Make ${mb.name} the party's leader` })}${btn('Take out', 'sq', { tool: 'out', ref: mb.ref, who: mb.name }, { cls: 'sm', st: 'amber', tip: `Take ${mb.name} out of the party` })}${sl}</div>`;
        }
        if (sel && !mb.you) rows += ptools(mb, pa && pa.lead, m.report);   // (to-do 33: anyone can block)
      }
      // (to-do 8: the squad's lead by name, as the mock: SQUAD B . LEAD LILY; else where it is, as before)
      const sw = sq.lead ? `LEAD ${String(sq.lead).toUpperCase()}` : (sq.where ? String(sq.where).toUpperCase() : '');
      list += `<div class="sq ${stc(sq.state)}" data-sqdrop="${esc(sq.sq || '-')}"><span class="sub tc">${esc(sq.name)}${sw ? `<span class="dim">${SEP}${esc(sw)}</span>` : ''}</span>${rows}</div>`;
    }
  }
  let tools = '';
  if (m.can) {
    const t = [];
    if (pa) {
      t.push(btn('Invite', 'soc', { act: 'invite' }, { off: !pa.canInvite, tip: 'Invite a friend to your party' }));
      t.push(btn('Squads & lead', 'soc', { act: 'tools' }, { tip: 'Squads, the leader and who is in' }));
      if (pa.lead) t.push(btn(pa.private ? 'Make open' : 'Make private', 'soc', { act: 'private' }, { tip: pa.private ? 'Anyone with the code can join again' : 'Only people you let in can join' }));
      // (to-do 49: on the strip LEAVE asks on the page: SURE? LEAVE for 4 s, app.js)
      if ((window.__leaveSure || 0) > Date.now()) t.push(btn('Sure? Leave', 'soc', { act: 'leave' }, { st: 'amber', cls: 'main', tip: 'Press again to leave this party' }));
      else t.push(btn('Leave', 'soc', { act: 'leave' }, { st: 'amber', tip: 'Leave this party' }));
      // (to-do 70: END PARTY, the leader's, with a server that takes it: SURE? END PARTY for 4 s, app.js)
      if (pa.lead && pa.canEnd) {
        if ((window.__endSure || 0) > Date.now()) t.push(btn('Sure? End party', 'soc', { act: 'end' }, { st: 'red', cls: 'main wide', tip: 'Press again: the party ends for everyone in it' }));
        else t.push(btn('End party', 'soc', { act: 'end' }, { st: 'red', cls: 'wide', tip: 'Ends the party for everyone in it (a pop-up in their game tells them)' }));
      }
    } else {
      t.push(btn('New party', 'soc', { act: 'new' }, { cls: 'main' }));
    }
    tools = `<div class="tools2"><span class="sub">PARTY TOOLS</span><div class="g">${t.join('')}</div></div>`;
  }
  if (o.strip) return frame(id, m, `${tools}<div class="list">${list}</div>`, { cls: 'sqd', title: 'PARTY', right: pa ? `${pa.private ? 'PRIVATE' : 'OPEN'}${SEP}${pa.count} OF ${pa.max}` : '' });
  const right = pa ? `${pa.count} OF ${pa.max}` : '';
  return frame(id, m, `<div class="list">${list}</div>${tools}`, { cls: 'sqd', right });
}

// ---------------------------------------------------------------- SOCIAL page: the PARTY MAP (its 3D part lives in pages.js)
// (nop: the Xeneon SOCIAL's NEXT OP, at the right end of the heading line; the big window has it in YOUR PARTY's bar)
export function stage(id, m, ui = {}, nop = '') {
  const pl = m.place || {};
  const nd = arr(m.members).some(x => x && x.b2k);
  const parts = [];
  if (pl.sys) parts.push(pl.sys);
  // (pack 17: someone on foot or in a suit there is not a ship)
  if (nd && pl.here && pl.ships !== undefined && pl.ships !== pl.here) parts.push(`${pl.here} here${SEP}${pl.ships} ship${pl.ships === 1 ? '' : 's'}`);
  else if (pl.here) parts.push(`${pl.here} ship${pl.here === 1 ? '' : 's'} here`);
  if (pl.away) parts.push(`${pl.away} somewhere else`);
  if (pl.gone) parts.push(`${pl.gone} not in the game`);
  const hd = (m.inParty && pl.name) ? `<div class="hd"><span class="sub">YOUR PARTY IS NEAR</span><h2 class="fit">${esc(String(pl.name).toUpperCase())}</h2><p>${esc(parts.join(SEP))}</p>${nop}</div>` :
    `<div class="hd"><span class="sub">PARTY MAP</span><p>${esc(m.why || (m.inParty ? 'Waiting for where your party is.' : 'Join or make a party: its ships show up here.'))}</p>${nop}</div>`;
  const legend = `<div class="legend"><div class="k"><span class="ok">${dot('green')}OK</span><span class="amber">${dot('amber')}WATCH IT</span><span class="red">${dot('red')}HELP</span><span class="cyan">${dot('cyan')}ALLY</span><span class="grey">${dot('grey')}OFF</span></div><span class="sub dim">BARS ON EACH NAME: HEALTH${SEP}${nd ? `FUEL OR O2` : 'FUEL'}</span></div>`;
  const cr = `<div class="cr">${esc(ui.mapCredit || 'Ships: the game’s own 3D models, drawn by Toad Uplink')}</div>`;
  const dm = m.demo ? `<div class="dm">DEMO${SEP}MADE-UP PLAYERS${SEP}PRESS A SHIP OR A NAME</div>` : '';
  return frame(id, m, `<div data-holo="party" class="holo-slot"></div>${hd}${legend}${cr}${dm}`, { cls: 'map' });
}
export function mapTag(mb) {
  const st = mb.holoState || mb.state || 'green';
  const tags = `${mb.tag ? chip(mb.tag, mb.tagState || 'amber', mb.tagState === 'red') : mb.you ? chip('YOU', 'green') : ''}${mb.ally ? chip(shortOrg(mb.ally), 'cyan') : ''}`;
  const hp = Number(mb.hp ?? -1), fu = Number(mb.fu ?? -1);
  // (on the map the first word of the name, as the mock: TOADY, not TOADY MCTOADFACE; a clan tag in front is skipped:
  // [CNT] Jay -> JAY, and a name that is only a tag keeps the tag's letters)
  const nm0 = String(mb.name || '').trim(), nm1 = nm0.replace(/^(?:[\[({<][^\])}>]*[\])}>]\s*)+/, '');
  const nm = (nm1 || nm0.replace(/[^\w-]+/g, ' ').trim()).split(/\s+/)[0].toUpperCase();
  const tn = `<div class="tn">${mb.lead ? '<span class="star">&#9733;</span>' : ''}<span>${esc(nm)}</span>${tags}</div>`;
  // pack 17 (to-do 25): on foot / in a suit = the tag only (no ship), its line says so; no news for 30 s = grey + how
  // long; the bars get tiny HP / FUEL or O2 labels (only with a server that sends it: b2k)
  if (!mb.b2k) return tn + `<div class="tb">${thin(hp < 0 ? 0 : hp / 100, pctState(hp, 30, 60))}${thin(fu < 0 ? 0 : fu / 100, pctState(fu, 15, 30))}</div>`;
  const stale = !!mb.stale;
  const line = stale ? `NO NEWS${SEP}${mb.ago || ''}` : (mb.move === 'foot' || mb.move === 'eva') ? mb.mv : '';
  const v2 = Number(mb.b2 ?? -1), o2 = mb.b2k === 'O2';
  const s2 = stale ? 'grey' : o2 ? pctState(v2, 25, 50) : pctState(v2, 15, 30);
  return tn + (line ? `<div class="tm">${esc(line)}</div>` : '')
    + `<div class="tb lb"><div><i>HP</i>${thin(hp < 0 ? 0 : hp / 100, stale ? 'grey' : pctState(hp, 30, 60))}</div><div><i>${esc(mb.b2k)}</i>${thin(v2 < 0 ? 0 : v2 / 100, s2)}</div></div>`;
}

// ---------------------------------------------------------------- SOCIAL page: the right column
export function asks(id, m) {
  let body = arr(m.asks).map(askRow).join('');
  if (m.asked) body += `<div class="askrow"><div class="tx amber">Asked to join ${esc(m.asked.code || '')}: waiting for its leader</div>${btn('Cancel', 'soc', { act: 'unask' }, { cls: 'sm', st: 'amber' })}</div>`;
  return frame(id, m, body || empty('Nothing waiting for you.'), { cls: 'asks' });
}
export function friends(id, m) {
  // (to-do 73: with friends on the server the card gets tabs: ONLINE | FRIENDS | REQUESTS | + ADD)
  if (m.can && m.fr && m.fr.has) return friendsCard(id, m);
  return frame(id, m, orgBody(m), { cls: 'frs' });
}
// a double press (SURE?) is kept by the page for 4 s: the host can't redraw on time (to-do 73)
const fSure = k => { const s = window.__fSure; return !!(s && s.k === k && s.t > Date.now()); };
const F_NOTE = f => f.withYou ? 'in your party' : f.state === 'online' ? (f.party ? 'online · in a party' : 'online') : f.state === 'away' ? 'away' : 'offline';
const F_DOT = f => f.state === 'online' ? 'green' : f.state === 'away' ? 'amber' : 'grey';
// (a grey dot without the 'off' class: '.fr .off' pushes things to the right edge)
const fdot = st => st === 'grey' ? '<i class="dot grey"></i>' : dot(st);
function friendsCard(id, m) {
  const fr = m.fr, list = arr(fr.list), pend = arr(fr.pending), sent = arr(fr.sent);
  const on = list.filter(f => f.state !== 'offline').length;
  const v = m.fview || 'org';
  const tabs = ctl.mode([['org', `ONLINE ${arr(m.friends).length}`], ['friends', `FRIENDS ${on}/${list.length}`], ['reqs', `REQUESTS ${pend.length}`], ['add', '+ ADD']], v, { a: 'fview', cls: 'ftabs' + (pend.length ? ' has-req' : '') });
  let body = '';
  if (v === 'friends') {
    body = list.length ? list.map(f => {
      let r = '';
      if (m.inParty && m.canInvite && f.state !== 'offline' && !f.withYou) r = f.invites ? btn('Invite', 'finvite', { ref: f.ref, who: f.name }, { cls: 'sm', tip: `Invites ${f.name} to your party: a pop-up in their game asks them` }) : '<span class="off">INVITES OFF</span>';
      const sure = fSure('fremove:' + f.ref);
      const rm = `<button class="k rm${sure ? ' sure' : ''}"${act('fremove', { ref: f.ref, who: f.name, sure: true })}${tip(sure ? `Press again to remove ${f.name}` : `Remove ${f.name} from your friends`)}>${sure ? 'SURE?' : '&#10005;'}</button>`;
      return `<div class="fr ${f.state === 'offline' ? 'gone' : 'ok'}">${fdot(F_DOT(f))}<b>${esc(f.name)}</b><small>${esc(F_NOTE(f))}</small>${r}${rm}</div>`;
    }).join('') : empty('No friends yet. Swap friend codes: + ADD.');
  } else if (v === 'reqs') {
    if (pend.length) body += `<div class="fsec"><span class="sub">FOR YOU${SEP}${pend.length}</span>${pend.map(p => `<div class="fr ok">${dot('green')}<b>${esc(p.name)}</b><small>${esc(p.left)}</small>${btn('Accept', 'faccept', { ref: p.ref, who: p.name }, { cls: 'sm', tip: `You and ${p.name} become friends` })}${btn('Dismiss', 'fdismiss', { ref: p.ref, who: p.name }, { cls: 'sm', st: 'grey', tip: `Says no. ${p.name} is not told` })}</div>`).join('')}</div>`;
    if (sent.length) body += `<div class="fsec"><span class="sub">YOU SENT${SEP}${sent.length}</span>${sent.map(p => `<div class="fr gone">${fdot('grey')}<b>${esc(p.name)}</b><small>${esc(p.left)}</small>${btn('Take back', 'fremove', { ref: p.ref, who: p.name }, { cls: 'sm', st: 'grey', tip: `Takes back your request to ${p.name}` })}</div>`).join('')}</div>`;
    if (!body) body = empty(fr.requests ? 'No friend requests. Requests last 2 days.' : 'Friend requests are off: turn them on under + ADD.');
  } else if (v === 'add') {
    const code = m.fcode || '';
    const sureNew = fSure('fnew:');
    body = `<div class="fadd">`
      + `<div class="fc"><span class="sub">YOUR FRIEND CODE</span><div class="fcrow"><button class="fcode${code ? ' shown' : ''}"${act('fcode')}${tip(code ? 'Hide your code' : 'Shows your code: give it only to people you want as friends')}>${code ? esc(code) : 'TAP TO SHOW'}</button>`
      + btn('Copy', 'fcopy', null, { cls: 'sm', tip: 'Copies your code to paste in a chat' })
      + btn(sureNew ? 'Sure? New code' : 'New code', 'fnew', { sure: true }, { cls: 'sm', st: sureNew ? 'amber' : 'grey', tip: sureNew ? 'Press again: your old code stops working' : 'Makes a new code. The old one stops working; friends stay friends' }) + `</div></div>`
      + `<div class="fc"><span class="sub">ADD A FRIEND</span><div class="fcrow"><div data-keep="fcode"></div>${btn('Send request', 'fadd', {}, { tip: 'Sends a friend request to the code you typed' })}</div></div>`
      + `<div class="fsw">${ctl.row({ label: 'APPEAR OFFLINE', ctl: m.offline ? 'on' : 'off', state: m.offline ? 'amber' : 'green', a: 'foffline', tip: 'Nobody sees you online: org, friends, help calls' })}${ctl.row({ label: 'FRIEND REQUESTS', ctl: fr.requests ? 'on' : 'off', a: 'freqs', tip: fr.requests ? 'Turns friend requests off: nobody can send you one' : 'Lets people with your code send you a request' })}</div>`
      + `<p class="why">Friends see when you are online and can invite you, even when you are not in the same party. A request lasts 2 days.</p></div>`;
  } else body = orgBody(m);
  return frame(id, m, tabs + `<div class="fbody">${body}</div>`, { cls: 'frs f73' });
}
function orgBody(m) {
  const fr = arr(m.friends);
  let body;
  if (!m.can || !fr.length) {
    let t = m.empty || 'Nobody else from Spacetoads is in the game right now.';
    if (!m.can) t = m.whyKey === 'link' ? 'Friends online need the ASOP sign-in (SETTINGS).' : m.whyKey === 'off' ? 'Socials are switched off: SETTINGS, then SOCIALS.' : (m.why || 'Who is in the game shows up here while Star Citizen runs.');
    body = empty(t);
  } else {
    body = fr.map(f => {
      let r = '';
      if (m.inParty && m.canInvite && f.invites) r = btn('Invite', 'finvite', { ref: f.ref, who: f.name }, { cls: 'sm', tip: f.party ? `${f.name} is in another party: joining yours takes them out of it` : `Invites ${f.name} to your party: a pop-up in their game asks them` });
      else if (m.inParty && !f.invites) r = `<span class="off">INVITES OFF</span>`;
      // (to-do 33: the &#8942; key opens this player's own tools under the row; again closes them)
      const open = m.fsel === f.ref;
      const more = `<button class="k more${open ? ' on' : ''}"${act('fsel', f.ref)}${tip(open ? 'Close' : `Block ${f.name}`)}>&#8942;</button>`;
      return `<div class="fr ${f.ally ? 'cyan' : 'ok'}">${dot(f.ally ? 'cyan' : 'green')}<b>${esc(f.name)}</b>${f.ally ? chip(f.ally, 'cyan') : ''}${f.friend ? chip('FRIEND', 'green') : ''}${f.note ? `<small>${esc(f.note)}</small>` : (f.party ? '<small>in another party</small>' : '')}${r}${more}</div>${open ? ptools(f, false, m.report) : ''}`;
    }).join('');
  }
  // (to-do 33: the people YOU blocked, each with UNBLOCK; nobody is ever shown who blocked them)
  const bl = arr(m.blocked);
  if (m.can && bl.length) {
    body += `<div class="blk"><span class="sub">BLOCKED BY YOU${SEP}${bl.length}</span>${bl.map(b => `<div class="fr"><i class="dot grey"></i><b>${esc(b.name)}</b>${btn('Unblock', 'punblock', { ref: b.ref, who: b.name }, { cls: 'sm', st: 'grey', tip: `Unblock ${b.name}: you see each other again` })}</div>`).join('')}</div>`;
  }
  return body;
}
// item 61: groups made in the app. The CREW card gets tabs DISCORD (the #looking-for-crew posts, as before) / GROUPS
// (APPLY, ASKED, IN; your own with who asked: OK / NO, INVITE TO PARTY) / POST A GROUP (your one group: posting again
// changes it). A server from before has no groups: the card stays as it was.
const G_ACTS = [['bounty', 'BOUNTY'], ['mining', 'MINING'], ['salvage', 'SALVAGE'], ['cargo', 'CARGO'], ['combat', 'SHIP COMBAT'],
  ['fps', 'FPS'], ['racing', 'RACING'], ['explore', 'EXPLORE'], ['medical', 'MEDICAL'], ['any', 'ANYTHING']];
const G_ROLES = [['pilot', 'PILOT'], ['gunner', 'GUNNER'], ['medic', 'MEDIC'], ['engineer', 'ENGINEER'], ['miner', 'MINER'],
  ['salvager', 'SALVAGER'], ['hauler', 'HAULER'], ['escort', 'ESCORT'], ['marine', 'MARINE']];
const G_ROLE = Object.fromEntries(G_ROLES);
const G_MIC = { mic: 'MIC NEEDED', any: 'MIC OR NOT', nomic: 'NO MIC' };
const startWord = n => n === 0 ? 'NOW' : n < 60 ? `${n} MIN` : `${n / 60} H`;
const gSure = () => { const s = window.__fSure; return !!(s && s.k === 'gclose:' && s.t > Date.now()); };   // (CLOSE twice, app.js)
function grow(g, m) {
  const full = g.full && !g.mine && g.you !== 'in';
  const head = [g.what, g.system].filter(Boolean).join(SEP);
  const line = [g.mine ? 'YOUR GROUP' : g.by, g.when, `${g.n} OF ${g.size}`, G_MIC[g.mic] || ''].filter(Boolean).join(SEP);
  const roles = arr(g.roles).map(r => chip(G_ROLE[r] || r, 'grey')).join('');
  const tags = `${g.sees === 'friends' ? chip('FRIENDS', 'cyan') : ''}${g.discord ? chip('ON DISCORD', 'grey') : ''}`;
  let acts = '';
  if (g.mine) {
    const ins = arr(g.asks).filter(a => a.state === 'in').length;
    acts = btn('Invite to party', 'ginvite', g.id, { cls: 'main', st: ins ? 'green' : 'grey', off: !ins, tip: ins ? 'Sends everyone let into your group an invite to your party (makes one if you have none)' : 'Let someone in first (OK on their ask)' })
      + (gSure() ? btn('Sure? Close', 'gclose', { sure: true }, { st: 'red', cls: 'main', tip: 'Press again: your group closes (its Discord post is locked)' })
        : btn('Close', 'gclose', { sure: true }, { st: 'amber', tip: 'Takes your group down: asks SURE? first' }));
  } else if (g.you === 'asked') acts = chip('ASKED', 'amber', true) + btn('Take back', 'gleave', g.id, { tip: 'Takes your ask back' });
  else if (g.you === 'in') acts = chip('IN', 'green', true) + btn('Leave', 'gleave', g.id, { tip: 'Takes you off this group' });
  else if (g.you === 'no') acts = chip('NOT THIS TIME', 'grey');
  else if (full) acts = chip('FULL', 'grey');
  else if (m.gjoined >= m.gmax) acts = btn('Apply', 'gapply', { id: g.id, by: g.by }, { off: true, tip: `You're on ${m.gmax} groups already: leave one first` });
  else if (arr(g.roles).length) acts = `<span class="as">APPLY AS</span>` + arr(g.roles).map(r => btn(G_ROLE[r] || r, 'gapply', { id: g.id, role: r, by: g.by }, { cls: 'main', tip: `Asks ${g.by} to let you in as their ${(G_ROLE[r] || r).toLowerCase()}` })).join('')
    + btn('Any', 'gapply', { id: g.id, by: g.by }, { tip: `Asks ${g.by} to let you in` });
  else acts = btn('Apply', 'gapply', { id: g.id, by: g.by }, { cls: 'main', tip: `Asks ${g.by} to let you in` });
  let asks = '';
  if (g.mine) {
    asks = arr(g.asks).map(a => `<div class="gask"><b>${esc(a.name)}</b>${a.role ? `<small>${esc(a.role)}</small>` : ''}`
      + (a.state === 'in' ? chip('IN', 'green', true) : btn('OK', 'gok', { id: g.id, ref: a.ref, name: a.name }, { cls: 'main', tip: `Lets ${a.name} into your group` }) + btn('No', 'gno', { id: g.id, ref: a.ref, name: a.name }, { tip: `Not this time for ${a.name}` }))
      + '</div>').join('') || `<div class="gask none">Nobody asked yet: you get a pop-up when someone does.</div>`;
    asks = `<div class="gasks">${asks}</div>`;
  }
  return `<div class="grp${g.mine ? ' mine' : ''}${g.you === 'in' ? ' in' : ''}"><div class="tx"><b>${esc(head)}</b><small>${esc(line)}</small>`
    + (roles || tags ? `<div class="gtags">${roles}${tags}</div>` : '') + (g.note ? `<small class="gnote">&ldquo;${esc(g.note)}&rdquo;</small>` : '')
    + `</div><div class="ga">${acts}</div>${asks}</div>`;
}
function gform(m) {
  const f = m.form || {};
  const row = (l, inner, cls = '') => `<div class="gfr${cls}"><span class="l">${l}</span>${inner}</div>`;
  const pick = (k, list, cur, cls = '') => `<div class="ct-mode ok gfm ${cls}" role="group">${list.map(([v, l]) => `<button class="${v === String(cur ?? '') ? 'on' : ''}"${act('gf', { k, v })} aria-pressed="${v === String(cur ?? '')}">${esc(l)}</button>`).join('')}</div>`;
  const roles = G_ROLES.map(([k, l]) => btn(l, 'gf', { k: 'role', v: k }, { cls: arr(f.roles).includes(k) ? 'on' : '', st: arr(f.roles).includes(k) ? 'green' : 'grey', tip: 'Roles you want: press again to take it off' })).join('');
  const size = `<div class="gsz">${btn('−', 'gf', { k: 'size', v: '-' }, { tip: 'Fewer' })}<b class="num">${esc(f.size)}</b>${btn('+', 'gf', { k: 'size', v: '+' }, { tip: 'More' })}<small>PEOPLE, YOU TOO</small></div>`;
  return `<div class="gform">`
    + row('WHAT', pick('act', G_ACTS, f.act, 'acts'))
    + row('STARTS', pick('start', arr(f.starts).map(n => [String(n), startWord(n)]), f.start))
    + row('SIZE', size)
    + row('WHERE', pick('sys', [['', 'ANY'], ['Stanton', 'STANTON'], ['Pyro', 'PYRO'], ['Nyx', 'NYX']], f.sys))
    + row('MIC', pick('mic', [['mic', 'MIC NEEDED'], ['any', 'EITHER'], ['nomic', 'NO MIC']], f.mic))
    + row('ROLES', `<div class="groles">${roles}</div>`)
    + row('WHO SEES', pick('sees', [['org', 'THE ORG + DISCORD'], ['friends', 'MY FRIENDS ONLY']], f.sees))
    + row('NOTE', `<div data-keep="gnote" data-nfor="${esc(f.nfor)}" data-note="${esc(f.note || '')}"></div>`)
    + `<div class="gfgo">${btn(f.mine ? 'Save changes' : 'Post it', 'gpost', {}, { cls: 'main', off: !f.act, tip: f.act ? (f.mine ? 'Changes your group' : 'Posts your group') : 'Pick WHAT first' })}`
    + `<small>${f.mine ? 'Your group: posting changes it.' : 'One group each. It closes after a day with nothing happening.'}</small></div>`
    + `</div>`;
}
export function crew(id, m) {
  if (m.gs && m.can) {
    const gl = arr(m.groups), lf = arr(m.lfg), mine = gl.find(g => g.mine);
    const v = m.tab || 'discord';
    const tabs = ctl.mode([['discord', `DISCORD ${lf.length}`], ['groups', m.gasks ? `GROUPS ${gl.length} · ${m.gasks} ASK` : `GROUPS ${gl.length}`], ['post', mine ? 'MY GROUP' : '+ POST']], v, { a: 'ctab', cls: 'ftabs ctabs' + (m.gasks ? ' has-req' : '') });
    let inner;
    if (v === 'groups') inner = gl.length ? gl.map(g => grow(g, m)).join('') : empty('No groups right now. + POST makes one: toads apply, you let them in.');
    else if (v === 'post') inner = gform(m);
    else inner = lf.length ? crewPosts(lf) : empty(m.empty || 'No crew posts right now: new ones in the Spacetoads Discord show up here.');
    return frame(id, m, `${tabs}<div class="cbody">${inner}</div>`, { cls: 'crw g61' });
  }
  return crewOld(id, m);
}
function crewPosts(lf) {
  return lf.map(p => {
    const r = p.joined ? chip('JOINED', 'green', true) : p.mine ? chip('YOURS', 'grey') : btn('Join', 'lfg', { post: p.id, head: p.head }, { cls: 'sm', tip: 'Join: ' + p.head });
    const bits = [p.by, p.when, p.replies ? `${p.replies} repl${p.replies === 1 ? 'y' : 'ies'}` : ''].filter(Boolean).join(SEP);
    return `<div class="post"><div class="tx"><b>${esc(p.head)}</b><small>${esc(bits)}${arr(p.tags).map(t => chip(t, 'grey')).join('')}</small></div>${r}</div>`;
  }).join('');
}
function crewOld(id, m) {
  const lf = arr(m.lfg);
  let body;
  if (!m.can || !lf.length) {
    let t = m.empty || 'No crew posts right now: new ones in the Spacetoads Discord show up here.';
    if (!m.can) t = m.whyKey === 'link' ? 'The crew board needs the ASOP sign-in (SETTINGS).' : m.whyKey === 'off' ? 'Socials are switched off: SETTINGS, then SOCIALS.' : (m.why || 'The crew board shows up here while Star Citizen runs.');
    body = empty(t);
  } else {
    body = lf.map(p => {
      const r = p.joined ? chip('JOINED', 'green', true) : p.mine ? chip('YOURS', 'grey') : btn('Join', 'lfg', { post: p.id, head: p.head }, { cls: 'sm', tip: 'Join: ' + p.head });
      const bits = [p.by, p.when, p.replies ? `${p.replies} repl${p.replies === 1 ? 'y' : 'ies'}` : ''].filter(Boolean).join(SEP);
      return `<div class="post"><div class="tx"><b>${esc(p.head)}</b><small>${esc(bits)}${arr(p.tags).map(t => chip(t, 'grey')).join('')}</small></div>${r}</div>`;
    }).join('');
  }
  return frame(id, m, body, { cls: 'crw' });
}
const SAY = [['o7', 'o7', 'green', 'Says o7 to your party'], ['GG', 'gg', 'green', 'Says GG to your party'], ['Thanks', 'thanks', 'green', 'Says thanks to your party'], ['Need a hand', 'hand', 'red', 'Asks your party for a hand']];
export function say(id, m) {
  // item 74: SAY TO: the whole party, or the one picked on the map or the list (their name; a press there picks someone)
  const to = m.to;
  const one = to && to.cur && to.cur !== 'party' && to.pick ? to.pick : null;
  const keys = SAY.map(([l, k, st, t]) => btn(l, 'emote', { emote: k, label: l }, { st, tip: one ? t.replace('your party', one.name) : t })).join('');
  if (!to) return frame(id, m, keys, { cls: 'say' });
  const pick = to.pick;
  const row = pick
    ? `<div class="sayto"><span class="l">TO</span>${ctl.mode([['party', 'PARTY'], [pick.ref, String(pick.name).toUpperCase()]], one ? pick.ref : 'party', { a: 'sayto', cls: 'sto' })}</div>`
    : `<div class="sayto"><span class="hint">Press a name on the list or the map to say it to them alone.</span></div>`;
  return frame(id, m, `<div class="saykeys">${keys}</div>${row}`, { cls: 'say s74' });
}
